"""请求体模型与响应序列化（字段名与前端约定一致）。"""
from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str
    password: str


class LoanCreateIn(BaseModel):
    amount: float = Field(gt=0)
    term_months: int = Field(ge=1, le=360)
    purpose: str = Field(min_length=1, max_length=255)
    annual_rate: float = Field(default=0.06, ge=0, le=1)
    # 借款主体档案扩展（可选，不传则取借款人档案中的值）
    subject_type: str | None = None  # individual / enterprise / farmer
    business_type: str | None = None  # 种植 / 养殖 / 经营等
    region: str | None = None


class RejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=255)


class RepayIn(BaseModel):
    amount: float | None = Field(default=None, gt=0)


class ChatIn(BaseModel):
    message: str = Field(min_length=1)
    loan_id: int | None = None


def _iso(value):
    return value.isoformat() if value is not None else None


def _credit_level(user) -> str:
    """信用等级：档案里存了就用存的，没存按信用分推导。"""
    if getattr(user, "credit_level", None):
        return user.credit_level
    score = user.credit_score
    return "A" if score >= 750 else "B" if score >= 680 else "C" if score >= 600 else "D"


def user_to_dict(user) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "display_name": user.display_name,
        "credit_score": user.credit_score,
        # 借款主体档案扩展字段
        "subject_type": getattr(user, "subject_type", "individual"),
        "business_type": getattr(user, "business_type", None),
        "region": getattr(user, "region", None),
        "credit_level": _credit_level(user),
        "credit_profile_note": getattr(user, "credit_profile_note", None),
    }


def loan_to_dict(loan) -> dict:
    return {
        "id": loan.id,
        "borrower_id": loan.borrower_id,
        "borrower_name": loan.borrower.display_name if loan.borrower else None,
        "amount": loan.amount,
        "annual_rate": loan.annual_rate,
        "term_months": loan.term_months,
        "purpose": loan.purpose,
        "status": loan.status,
        "credit_score_snapshot": loan.credit_score_snapshot,
        "borrower_subject_type": getattr(loan, "borrower_subject_type", "individual"),
        "borrower_business_type": getattr(loan, "borrower_business_type", None),
        "borrower_region": getattr(loan, "borrower_region", None),
        "data_hash": loan.data_hash,
        "reject_reason": loan.reject_reason,
        "remaining_principal": loan.remaining_principal,
        "next_due_date": _iso(loan.next_due_date),
        "created_at": _iso(loan.created_at),
        "approved_at": _iso(loan.approved_at),
        "disbursed_at": _iso(loan.disbursed_at),
    }


def installment_to_dict(item) -> dict:
    return {
        "id": item.id,
        "period": item.period,
        "due_date": _iso(item.due_date),
        "principal": item.principal,
        "interest": item.interest,
        "total": item.total,
        "paid": item.paid,
        "status": item.status,
        "tx_hash": item.tx_hash,
    }


def chain_tx_to_dict(tx) -> dict:
    return {
        "id": tx.id,
        "loan_id": tx.loan_id,
        "action": tx.action,
        "tx_hash": tx.tx_hash,
        "block_number": tx.block_number,
        "from_address": tx.from_address,
        "to_address": tx.to_address,
        "created_at": _iso(tx.created_at),
    }
