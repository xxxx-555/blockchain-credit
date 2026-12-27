"""贷款全流程：申请 -> 审批 -> 放款 -> 还款。

一致性原则：先调链、链成功后再落库提交；链失败抛 503 并回滚，
数据库里不会留下没有链上存证的贷款或假交易。
"""
import hashlib
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from ..chain import ChainUnavailable
from ..deps import get_chain, get_current_user, get_db, require_role
from ..models import ChainTransaction, Loan, RepaymentInstallment, User, utcnow
from ..schemas import (LoanCreateIn, RejectIn, RepayIn, installment_to_dict,
                       loan_to_dict)
from ..services import build_schedule, compute_data_hash, total_due_cents, yuan_to_cents

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/loans", tags=["loans"])

LOAN_STATUSES = {"Pending", "Approved", "Rejected", "Repaying", "Settled", "Overdue"}


def _record_tx(db, loan_id, action, result, data_hash=None):
    db.add(
        ChainTransaction(
            loan_id=loan_id, action=action, tx_hash=result.tx_hash,
            block_number=result.block_number, from_address=result.from_address,
            to_address=result.to_address, event_name=result.event_name,
            data_hash=data_hash,
        )
    )


def _chain_call(fn, *args, **kwargs):
    """把链不可用统一转成 503。"""
    try:
        return fn(*args, **kwargs)
    except ChainUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def get_visible_loan(db, loan_id: int, user: User) -> Loan:
    """按角色取贷款：借款人只能看自己的，看他人 403；不存在 404。"""
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise HTTPException(status_code=404, detail="贷款不存在")
    if user.role == "borrower" and loan.borrower_id != user.id:
        raise HTTPException(status_code=403, detail="权限不足：不能查看他人的贷款")
    return loan


@router.post("")
def create_loan(body: LoanCreateIn, user: User = Depends(get_current_user),
                db=Depends(get_db), chain=Depends(get_chain)):
    require_role(user, "borrower")
    subject_type = body.subject_type or getattr(user, "subject_type", "individual")
    if subject_type not in ("individual", "enterprise", "farmer"):
        raise HTTPException(status_code=400,
                            detail="subject_type 只能是 individual/enterprise/farmer")
    data_hash = compute_data_hash(
        user.id, body.amount, body.annual_rate, body.term_months,
        body.purpose, user.credit_score,
    )
    loan = Loan(
        borrower_id=user.id, amount=body.amount, annual_rate=body.annual_rate,
        term_months=body.term_months, purpose=body.purpose.strip(), status="Pending",
        credit_score_snapshot=user.credit_score, data_hash=data_hash,
        borrower_subject_type=subject_type,
        borrower_business_type=body.business_type or getattr(user, "business_type", None),
        borrower_region=body.region or getattr(user, "region", None),
        remaining_principal=body.amount,
    )
    db.add(loan)
    db.flush()  # 先拿到自增 id 作为链上 loanId，但暂不提交
    try:
        borrower_addr = _chain_call(chain.borrower_address)
        result = _chain_call(
            chain.create_loan, loan.id, borrower_addr, yuan_to_cents(body.amount),
            total_due_cents(body.amount, body.annual_rate, body.term_months), data_hash,
        )
    except HTTPException:
        db.rollback()  # 链失败：不落库、不留假记录
        raise
    _record_tx(db, loan.id, "createLoan", result, data_hash=data_hash)
    db.commit()
    db.refresh(loan)
    return loan_to_dict(loan)


@router.get("")
def list_loans(status: str | None = None, user: User = Depends(get_current_user),
               db=Depends(get_db)):
    if status is not None and status not in LOAN_STATUSES:
        raise HTTPException(status_code=400, detail=f"未知贷款状态：{status}")
    query = select(Loan).order_by(Loan.id.desc())
    if user.role == "borrower":
        query = query.where(Loan.borrower_id == user.id)
    if status:
        query = query.where(Loan.status == status)
    return [loan_to_dict(loan) for loan in db.scalars(query)]


@router.get("/{loan_id}")
def get_loan(loan_id: int, user: User = Depends(get_current_user), db=Depends(get_db)):
    return loan_to_dict(get_visible_loan(db, loan_id, user))


def _banker_transition(loan_id, user, db, chain, *, from_status, action, apply):
    """信贷员状态流转的共用骨架：校验角色与状态 -> 调链 -> 落库。"""
    require_role(user, "banker")
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise HTTPException(status_code=404, detail="贷款不存在")
    if loan.status != from_status:
        raise HTTPException(
            status_code=400,
            detail=f"当前状态为 {loan.status}，不能执行此操作（需要 {from_status}）",
        )
    result = apply(loan)  # 内部调链，失败抛 503 且尚未改库
    _record_tx(db, loan.id, action, result,
               data_hash=loan.data_hash if action == "createLoan" else None)
    db.commit()
    db.refresh(loan)
    return loan


@router.post("/{loan_id}/approve")
def approve_loan(loan_id: int, user: User = Depends(get_current_user),
                 db=Depends(get_db), chain=Depends(get_chain)):
    def apply(loan):
        result = _chain_call(chain.approve_loan, loan.id)
        loan.status = "Approved"
        loan.approved_at = utcnow()
        return result

    loan = _banker_transition(loan_id, user, db, chain, from_status="Pending",
                              action="approveLoan", apply=apply)
    return loan_to_dict(loan)


@router.post("/{loan_id}/reject")
def reject_loan(loan_id: int, body: RejectIn, user: User = Depends(get_current_user),
                db=Depends(get_db), chain=Depends(get_chain)):
    def apply(loan):
        # 拒绝原因原文只存链下，链上只存其哈希，兼顾隐私与可审计
        reason_hash = "0x" + hashlib.sha256(body.reason.encode("utf-8")).hexdigest()
        result = _chain_call(chain.reject_loan, loan.id, reason_hash)
        loan.status = "Rejected"
        loan.reject_reason = body.reason
        return result

    loan = _banker_transition(loan_id, user, db, chain, from_status="Pending",
                              action="rejectLoan", apply=apply)
    return loan_to_dict(loan)


@router.post("/{loan_id}/disburse")
def disburse_loan(loan_id: int, user: User = Depends(get_current_user),
                  db=Depends(get_db), chain=Depends(get_chain)):
    def apply(loan):
        result = _chain_call(chain.disburse, loan.id)
        # 放款后生成等额本息还款计划：每月一期，首期为下个月同日
        schedule = build_schedule(loan.amount, loan.annual_rate, loan.term_months,
                                  start=date.today())
        for item in schedule:
            db.add(RepaymentInstallment(loan_id=loan.id, **item))
        loan.status = "Repaying"
        loan.disbursed_at = utcnow()
        loan.remaining_principal = loan.amount
        loan.next_due_date = schedule[0]["due_date"]
        return result

    loan = _banker_transition(loan_id, user, db, chain, from_status="Approved",
                              action="disburse", apply=apply)
    return loan_to_dict(loan)


@router.post("/{loan_id}/mark-overdue")
def mark_overdue(loan_id: int, user: User = Depends(get_current_user),
                 db=Depends(get_db), chain=Depends(get_chain)):
    """信贷员标记逾期（演示用手动触发；生产环境应由定时任务按到期日自动判定）。

    逾期后信用分 -20 并同步上链；借款人仍可还款，还清后照常结清。
    """
    def apply(loan):
        result = _chain_call(chain.mark_overdue, loan.id)
        loan.status = "Overdue"
        borrower = db.get(User, loan.borrower_id)
        borrower.credit_score = max(0, borrower.credit_score - 20)
        try:
            score_result = chain.update_credit_score(
                chain.borrower_address(), borrower.credit_score
            )
            _record_tx(db, loan.id, "updateCreditScore", score_result)
        except ChainUnavailable as exc:
            logger.warning("逾期后同步信用分上链失败（不阻断标记）: %s", exc)
        return result

    loan = _banker_transition(loan_id, user, db, chain, from_status="Repaying",
                              action="markOverdue", apply=apply)
    return loan_to_dict(loan)


@router.get("/{loan_id}/schedule")
def get_schedule(loan_id: int, user: User = Depends(get_current_user), db=Depends(get_db)):
    loan = get_visible_loan(db, loan_id, user)
    items = db.scalars(
        select(RepaymentInstallment)
        .where(RepaymentInstallment.loan_id == loan.id)
        .order_by(RepaymentInstallment.period)
    )
    return [installment_to_dict(item) for item in items]


@router.post("/{loan_id}/repay")
def repay_loan(loan_id: int, body: RepayIn | None = None,
               user: User = Depends(get_current_user), db=Depends(get_db),
               chain=Depends(get_chain)):
    require_role(user, "borrower")
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise HTTPException(status_code=404, detail="贷款不存在")
    if loan.borrower_id != user.id:
        raise HTTPException(status_code=403, detail="权限不足：只能偿还自己的贷款")
    if loan.status == "Settled":
        raise HTTPException(status_code=400, detail="贷款已结清，无需重复还款")
    if loan.status not in ("Repaying", "Overdue"):
        raise HTTPException(status_code=400, detail=f"当前状态为 {loan.status}，尚未进入还款期")

    installment = db.scalar(
        select(RepaymentInstallment)
        .where(RepaymentInstallment.loan_id == loan.id,
               RepaymentInstallment.paid.is_(False))
        .order_by(RepaymentInstallment.period)
    )
    if installment is None:
        raise HTTPException(status_code=400, detail="没有待还款期次")

    amount = body.amount if body and body.amount is not None else installment.total
    if amount < installment.total - 0.005:
        raise HTTPException(
            status_code=400,
            detail=f"还款金额不足本期应还 {installment.total:.2f} 元",
        )

    result = _chain_call(chain.repay, loan.id, yuan_to_cents(amount))
    _record_tx(db, loan.id, "repay", result)
    installment.paid = True
    installment.status = "Paid"
    installment.tx_hash = result.tx_hash
    loan.remaining_principal = round(max(0.0, loan.remaining_principal - installment.principal), 2)

    next_item = db.scalar(
        select(RepaymentInstallment)
        .where(RepaymentInstallment.loan_id == loan.id,
               RepaymentInstallment.paid.is_(False),
               RepaymentInstallment.id != installment.id)
        .order_by(RepaymentInstallment.period)
    )
    if next_item is None:
        # 全部还清：结清 + 信用分 +10 并同步上链；上链失败不阻断结清，只记日志
        loan.status = "Settled"
        loan.remaining_principal = 0.0
        loan.next_due_date = None
        borrower = db.get(User, loan.borrower_id)
        borrower.credit_score = min(1000, borrower.credit_score + 10)
        try:
            score_result = chain.update_credit_score(
                chain.borrower_address(), borrower.credit_score
            )
            _record_tx(db, loan.id, "updateCreditScore", score_result)
        except ChainUnavailable as exc:
            logger.warning("结清后同步信用分上链失败（不阻断结清）: %s", exc)
    else:
        loan.next_due_date = next_item.due_date

    db.commit()
    db.refresh(loan)
    db.refresh(installment)
    return {
        "loan": loan_to_dict(loan),
        "installment": installment_to_dict(installment),
        "tx_hash": result.tx_hash,
    }
