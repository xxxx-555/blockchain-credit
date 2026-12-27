"""数据库模型（SQLAlchemy 2.0 风格）。"""
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(32))  # borrower / banker / auditor
    display_name: Mapped[str] = mapped_column(String(64))
    credit_score: Mapped[int] = mapped_column(Integer, default=600)
    wallet_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # ---- 扩展预留：信贷档案扩展（借款主体档案）----
    # subject_type: individual 个人 / enterprise 企业 / farmer 借款主体
    subject_type: Mapped[str] = mapped_column(String(32), default="individual")
    business_type: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 种植/养殖/经营等
    region: Mapped[str | None] = mapped_column(String(128), nullable=True)  # 所在地区
    credit_level: Mapped[str | None] = mapped_column(String(16), nullable=True)  # 信用等级 A/B/C/D，可空则按分数推导
    credit_profile_note: Mapped[str | None] = mapped_column(String(512), nullable=True)  # 信用档案备注


class Loan(Base):
    __tablename__ = "loans"

    id: Mapped[int] = mapped_column(primary_key=True)
    borrower_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    amount: Mapped[float] = mapped_column(Float)  # 本金，单位：元
    annual_rate: Mapped[float] = mapped_column(Float, default=0.06)  # 如 0.06 表示 6%
    term_months: Mapped[int] = mapped_column(Integer)
    purpose: Mapped[str] = mapped_column(String(255))
    # Pending / Approved / Rejected / Repaying / Settled / Overdue
    status: Mapped[str] = mapped_column(String(32), default="Pending", index=True)
    credit_score_snapshot: Mapped[int] = mapped_column(Integer)
    # 申请时借款主体档案快照（借款主体档案扩展），API 返回同名字段
    borrower_subject_type: Mapped[str] = mapped_column(String(32), default="individual")
    borrower_business_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    borrower_region: Mapped[str | None] = mapped_column(String(128), nullable=True)
    data_hash: Mapped[str] = mapped_column(String(66))  # 0x + sha256 十六进制
    reject_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    remaining_principal: Mapped[float] = mapped_column(Float, default=0.0)
    next_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    disbursed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    borrower: Mapped[User] = relationship()
    installments: Mapped[list["RepaymentInstallment"]] = relationship(
        back_populates="loan", order_by="RepaymentInstallment.period"
    )


class RepaymentInstallment(Base):
    __tablename__ = "repayment_installments"

    id: Mapped[int] = mapped_column(primary_key=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id"), index=True)
    period: Mapped[int] = mapped_column(Integer)  # 第几期，从 1 开始
    due_date: Mapped[date] = mapped_column(Date)
    principal: Mapped[float] = mapped_column(Float)
    interest: Mapped[float] = mapped_column(Float)
    total: Mapped[float] = mapped_column(Float)
    paid: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default="Pending")  # Pending/Paid/Overdue
    tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)

    loan: Mapped[Loan] = relationship(back_populates="installments")


class ChainTransaction(Base):
    """每次链上写操作都记一条，方便前端展示交易流水与审计。"""

    __tablename__ = "chain_transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    loan_id: Mapped[int | None] = mapped_column(ForeignKey("loans.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64))  # createLoan/approveLoan/...
    tx_hash: Mapped[str] = mapped_column(String(66), unique=True, index=True)
    block_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    from_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
