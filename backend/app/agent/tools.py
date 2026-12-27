"""智能体工具：闭包绑定当前用户、DB 会话工厂与链适配器，工具内做权限校验。

工具统一返回 JSON 字符串，方便模型阅读，也方便 SSE 层解析后发 structured 事件。
"""
import json

from langchain_core.tools import tool
from sqlalchemy import select

from ..chain import ChainUnavailable
from ..models import Loan, User
from ..schemas import loan_to_dict
from ..services import build_schedule, loan_data_hash, normalize_hash


def _json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False)


def make_tools(current_user, session_factory, chain):
    """current_user 只需有 id / role 属性。"""

    def _visible_loan(db, loan_id: int):
        loan = db.get(Loan, loan_id)
        if loan is None:
            return None, {"error": f"贷款 {loan_id} 不存在"}
        if current_user.role == "borrower" and loan.borrower_id != current_user.id:
            return None, {"error": "权限不足：借款人只能查询自己的贷款"}
        return loan, None

    @tool
    def query_loan_status(loan_id: int) -> str:
        """查询一笔贷款的状态、金额、剩余本金与下一还款日。借款人只能查自己的贷款。"""
        with session_factory() as db:
            loan, error = _visible_loan(db, loan_id)
            if error:
                return _json(error)
            return _json(loan_to_dict(loan))

    @tool
    def calculate_repayment(amount: float, annual_rate: float, months: int) -> str:
        """按等额本息测算还款计划：输入贷款金额（元）、年利率（如 0.06）、期限（月）。"""
        if amount <= 0 or months < 1 or annual_rate < 0:
            return _json({"error": "参数不合法：金额和期限必须为正，利率不能为负"})
        schedule = build_schedule(amount, annual_rate, months)
        total_payment = round(sum(item["total"] for item in schedule), 2)
        return _json(
            {
                "amount": amount,
                "annual_rate": annual_rate,
                "months": months,
                "monthly_payment": schedule[0]["total"],
                "total_payment": total_payment,
                "total_interest": round(total_payment - amount, 2),
                "schedule": [
                    {k: item[k] for k in ("period", "principal", "interest", "total")}
                    for item in schedule
                ],
            }
        )

    @tool
    def assess_risk(borrower_id: int) -> str:
        """评估借款人信用风险：综合信用分、历史贷款与当前负债给出评级与理由。借款人只能评估自己。"""
        if current_user.role == "borrower" and borrower_id != current_user.id:
            return _json({"error": "权限不足：借款人只能评估自己的信用风险"})
        with session_factory() as db:
            borrower = db.get(User, borrower_id)
            if borrower is None or borrower.role != "borrower":
                return _json({"error": f"借款人 {borrower_id} 不存在"})
            loans = list(db.scalars(select(Loan).where(Loan.borrower_id == borrower_id)))
            active = [l for l in loans if l.status in ("Repaying", "Overdue", "Approved")]
            overdue = [l for l in loans if l.status == "Overdue"]
            settled = [l for l in loans if l.status == "Settled"]
            remaining = round(sum(l.remaining_principal for l in active), 2)

            score = borrower.credit_score
            if score >= 750:
                rating, risk_level = "A", "低风险"
            elif score >= 680:
                rating, risk_level = "B", "中低风险"
            elif score >= 600:
                rating, risk_level = "C", "中风险"
            else:
                rating, risk_level = "D", "高风险"

            reasons = [f"当前信用分 {score}"]
            if settled:
                reasons.append(f"已有 {len(settled)} 笔贷款正常结清，还款记录良好")
            if overdue:
                reasons.append(f"有 {len(overdue)} 笔贷款处于逾期状态，需重点关注")
                # 有逾期时评级下调一档（D 已是最低）
                downgrade = {"A": "B", "B": "C", "C": "D", "D": "D"}
                rating = downgrade[rating]
                risk_level = {"A": "低风险", "B": "中低风险", "C": "中风险", "D": "高风险"}[rating]
            if active:
                reasons.append(f"在贷 {len(active)} 笔，剩余本金合计 {remaining:.2f} 元")
            else:
                reasons.append("当前无在贷贷款，负债压力较小")

            return _json(
                {
                    "borrower_id": borrower_id,
                    "borrower_name": borrower.display_name,
                    "credit_score": score,
                    "rating": rating,
                    "risk_level": risk_level,
                    "reasons": reasons,
                    "active_loans": len(active),
                    "total_remaining_principal": remaining,
                    "overdue_count": len(overdue),
                    "settled_count": len(settled),
                }
            )

    @tool
    def verify_onchain(loan_id: int) -> str:
        """校验贷款链下数据哈希与链上存证是否一致，判断数据是否被篡改。"""
        with session_factory() as db:
            loan, error = _visible_loan(db, loan_id)
            if error:
                return _json(error)
            computed = loan_data_hash(loan)
            try:
                onchain = chain.get_loan(loan.id)
            except ChainUnavailable as exc:
                return _json({"error": str(exc)})
            onchain_hash = normalize_hash(onchain.data_hash) if onchain.exists else None
            return _json(
                {
                    "loan_id": loan.id,
                    "onchain_hash": onchain_hash,
                    "computed_hash": computed,
                    "matched": bool(onchain.exists and onchain_hash == computed),
                }
            )

    return [query_loan_status, calculate_repayment, assess_risk, verify_onchain]
