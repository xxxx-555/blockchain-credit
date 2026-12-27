"""业务计算：等额本息还款计划、贷款数据哈希、金额换算、日期递增。"""
import calendar
import hashlib
from datetime import date


def yuan_to_cents(amount: float) -> int:
    """元 -> 分（链上用整数，避免浮点误差）。"""
    return int(round(amount * 100))


def add_months(d: date, months: int) -> date:
    """日期加 N 个月，月末自动收敛（如 1 月 31 日 +1 月 -> 2 月 28/29 日）。"""
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def build_schedule(amount: float, annual_rate: float, term_months: int,
                   start: date | None = None) -> list[dict]:
    """等额本息：每月还款额相同，本金占比逐月上升。

    返回 [{period, due_date(date|None), principal, interest, total}]，金额保留 2 位小数，
    最后一期用剩余本金兜底，保证本金之和恰好等于贷款金额。
    """
    monthly_rate = annual_rate / 12
    if monthly_rate == 0:
        monthly_payment = amount / term_months
    else:
        factor = (1 + monthly_rate) ** term_months
        monthly_payment = amount * monthly_rate * factor / (factor - 1)

    schedule = []
    remaining = amount
    for period in range(1, term_months + 1):
        interest = round(remaining * monthly_rate, 2)
        if period == term_months:
            principal = round(remaining, 2)
        else:
            principal = round(monthly_payment - interest, 2)
        total = round(principal + interest, 2)
        remaining = round(remaining - principal, 2)
        schedule.append(
            {
                "period": period,
                "due_date": add_months(start, period) if start else None,
                "principal": principal,
                "interest": interest,
                "total": total,
            }
        )
    return schedule


def total_due_cents(amount: float, annual_rate: float, term_months: int) -> int:
    """等额本息总还款额（分），上链 createLoan 的 totalDueCents。"""
    schedule = build_schedule(amount, annual_rate, term_months)
    return yuan_to_cents(sum(item["total"] for item in schedule))


def compute_data_hash(borrower_id: int, amount: float, annual_rate: float,
                      term_months: int, purpose: str, credit_score_snapshot: int) -> str:
    """贷款关键字段规范化后 sha256，作为链上存证指纹（0x 前缀）。

    字段格式固定（金额 2 位小数、利率 6 位小数），保证事后重算结果一致，
    /api/chain/verify 就是靠这个重算与链上 dataHash 比对。
    """
    canonical = "|".join(
        [
            str(borrower_id),
            f"{amount:.2f}",
            f"{annual_rate:.6f}",
            str(term_months),
            purpose.strip(),
            str(credit_score_snapshot),
        ]
    )
    return "0x" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def loan_data_hash(loan) -> str:
    """用贷款落库字段重算哈希。"""
    return compute_data_hash(
        loan.borrower_id, loan.amount, loan.annual_rate,
        loan.term_months, loan.purpose, loan.credit_score_snapshot,
    )


def normalize_hash(value: str | None) -> str | None:
    """统一哈希格式：小写、带 0x 前缀，便于比对。"""
    if not value:
        return None
    v = value.strip().lower()
    return v if v.startswith("0x") else "0x" + v
