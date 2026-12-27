"""仪表盘统计：借款人只统计自己的贷款。"""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from ..deps import get_current_user, get_db
from ..models import ChainTransaction, Loan, User

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats")
def stats(user: User = Depends(get_current_user), db=Depends(get_db)):
    loan_query = select(Loan)
    if user.role == "borrower":
        loan_query = loan_query.where(Loan.borrower_id == user.id)
    loans = list(db.scalars(loan_query))

    def count(status: str) -> int:
        return sum(1 for loan in loans if loan.status == status)

    tx_query = select(ChainTransaction).order_by(ChainTransaction.id.desc())
    if user.role == "borrower":
        tx_query = tx_query.join(Loan, ChainTransaction.loan_id == Loan.id).where(
            Loan.borrower_id == user.id
        )
    txs = list(db.scalars(tx_query))
    return {
        "pending_count": count("Pending"),
        "repaying_count": count("Repaying"),
        "overdue_count": count("Overdue"),
        "settled_count": count("Settled"),
        "total_loans": len(loans),
        "total_amount": round(sum(loan.amount for loan in loans), 2),
        "chain_tx_count": len(txs),
        "recent": [
            {
                "id": tx.id, "loan_id": tx.loan_id, "action": tx.action,
                "tx_hash": tx.tx_hash,
                "created_at": tx.created_at.isoformat() if tx.created_at else None,
            }
            for tx in txs[:10]
        ],
    }
