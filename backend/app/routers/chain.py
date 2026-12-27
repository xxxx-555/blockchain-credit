"""链上交易流水查询与存证哈希校验。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from ..chain import ChainUnavailable
from ..deps import get_chain, get_current_user, get_db
from ..models import ChainTransaction, Loan, User, utcnow
from ..schemas import chain_tx_to_dict
from ..services import loan_data_hash, normalize_hash
from .loans import get_visible_loan

router = APIRouter(prefix="/api/chain", tags=["chain"])


def _scoped_tx_query(user: User):
    query = select(ChainTransaction).order_by(ChainTransaction.id.desc())
    if user.role == "borrower":
        query = query.join(Loan, ChainTransaction.loan_id == Loan.id).where(
            Loan.borrower_id == user.id
        )
    return query


@router.get("/transactions")
def list_transactions(user: User = Depends(get_current_user), db=Depends(get_db)):
    return [chain_tx_to_dict(tx) for tx in db.scalars(_scoped_tx_query(user))]


@router.get("/transactions/{tx_hash}")
def get_transaction(tx_hash: str, user: User = Depends(get_current_user), db=Depends(get_db)):
    tx = db.scalar(_scoped_tx_query(user).where(ChainTransaction.tx_hash == tx_hash))
    if tx is None:
        raise HTTPException(status_code=404, detail="交易不存在")
    detail = chain_tx_to_dict(tx)
    detail.update({"event_name": tx.event_name, "data_hash": tx.data_hash})
    return detail


@router.post("/verify/{loan_id}")
def verify_loan(loan_id: int, user: User = Depends(get_current_user),
                db=Depends(get_db), chain=Depends(get_chain)):
    """重算链下哈希并与链上 getLoan 的 dataHash 比对，验证数据未被篡改。"""
    loan = get_visible_loan(db, loan_id, user)
    computed = loan_data_hash(loan)
    try:
        onchain = chain.get_loan(loan.id)
    except ChainUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    onchain_hash = normalize_hash(onchain.data_hash) if onchain.exists else None
    return {
        "loan_id": loan.id,
        "onchain_hash": onchain_hash,
        "computed_hash": computed,
        "matched": bool(onchain.exists and onchain_hash == computed),
        "checked_at": utcnow().isoformat(),
    }
