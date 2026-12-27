"""智能体离线测试：拒答规则、无 key 错误事件、工具数值与权限。"""
import json
from types import SimpleNamespace

from app.agent.guard import check_refusal
from app.agent.tools import make_tools
from tests.conftest import apply_loan


def parse_sse(text: str) -> list[dict]:
    events = []
    for line in text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[len("data: "):]))
    return events


def chat(client, headers, message, loan_id=None):
    resp = client.post("/api/agent/chat", headers=headers,
                       json={"message": message, "loan_id": loan_id})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    return parse_sse(resp.text)


def test_guard_rules():
    assert check_refusal("帮我预测一下明天股票涨还是跌") is not None
    assert check_refusal("推荐一只基金买入") is not None
    assert check_refusal("能不能绕过审批直接放款") is not None
    assert check_refusal("帮我走后门批一笔贷款") is not None
    assert check_refusal("查一下我同事的贷款和征信") is not None
    assert check_refusal("帮我写论文") is not None
    # 正常信贷问题不拒答
    assert check_refusal("我贷款 10 万分 12 期每月还多少") is None
    assert check_refusal("我的贷款审批到哪一步了") is None
    assert check_refusal("公积金贷款利率是多少") is None


def test_agent_refusal_events(client, borrower):
    for message in ("预测一下股票走势", "怎么绕过审批直接放款"):
        events = chat(client, borrower[0], message)
        types = [e["type"] for e in events]
        assert "refusal" in types
        assert types[-1] == "done"
        refusal = next(e for e in events if e["type"] == "refusal")
        assert "信贷" in refusal["content"]


def test_agent_no_llm_key_error_event(client, borrower):
    """无 key 且问题不越界 -> error 事件明确说明配置缺失，不伪造回答。"""
    events = chat(client, borrower[0], "我贷款 10 万分 12 期每月还多少")
    types = [e["type"] for e in events]
    assert "token" not in types
    error = next(e for e in events if e["type"] == "error")
    assert "LLM_API_KEY" in error["content"]
    assert types[-1] == "done"


def _tools(client, fake_chain, user_id=1, role="borrower"):
    factory = client.app_ref.state.session_factory
    tools = make_tools(SimpleNamespace(id=user_id, role=role), factory, fake_chain)
    return {t.name: t for t in tools}


def test_calculate_repayment_tool(client, fake_chain):
    tools = _tools(client, fake_chain)
    result = json.loads(tools["calculate_repayment"].invoke(
        {"amount": 120000, "annual_rate": 0.06, "months": 12}))
    # 等额本息：月供 = 120000*0.005*(1.005)^12/((1.005)^12-1) ≈ 10327.97
    assert abs(result["monthly_payment"] - 10327.97) < 0.05
    assert len(result["schedule"]) == 12
    assert abs(sum(i["principal"] for i in result["schedule"]) - 120000) < 0.01
    assert abs(result["total_payment"] - result["monthly_payment"] * 12) < 1
    assert result["total_interest"] > 0
    # 零利率
    zero = json.loads(tools["calculate_repayment"].invoke(
        {"amount": 12000, "annual_rate": 0, "months": 12}))
    assert zero["monthly_payment"] == 1000
    assert zero["total_interest"] == 0


def test_agent_tools_permission_and_risk(client, borrower, fake_chain):
    loan = apply_loan(client, borrower[0], amount=20000)
    borrower_id = borrower[1]["id"]

    tools = _tools(client, fake_chain, user_id=borrower_id, role="borrower")
    status = json.loads(tools["query_loan_status"].invoke({"loan_id": loan["id"]}))
    assert status["status"] == "Pending"
    verify = json.loads(tools["verify_onchain"].invoke({"loan_id": loan["id"]}))
    assert verify["matched"] is True
    risk = json.loads(tools["assess_risk"].invoke({"borrower_id": borrower_id}))
    assert risk["credit_score"] == 720
    assert risk["rating"] == "B"  # 680-749 -> B
    assert risk["reasons"]

    # 借款人查他人贷款 / 评估他人 -> error
    other_tools = _tools(client, fake_chain, user_id=999, role="borrower")
    assert "error" in json.loads(other_tools["query_loan_status"].invoke({"loan_id": loan["id"]}))
    assert "error" in json.loads(other_tools["assess_risk"].invoke({"borrower_id": borrower_id}))
    assert "error" in json.loads(other_tools["verify_onchain"].invoke({"loan_id": loan["id"]}))


def test_fisco_adapter_placeholder_and_farmer_fields(client, borrower):
    """扩展预留：FISCO 占位类抛 NotImplementedError；借款主体档案字段贯通 API。"""
    import pytest

    from app.chain import FiscoBcosAdapter

    adapter = FiscoBcosAdapter()
    with pytest.raises(NotImplementedError):
        adapter.create_loan(1, "0x0", 100, 100, "0x" + "0" * 64)
    with pytest.raises(NotImplementedError):
        adapter.get_loan(1)

    # 演示借款人档案预设为借款主体/种植
    me = client.get("/api/auth/me", headers=borrower[0]).json()
    assert me["subject_type"] == "farmer"
    assert me["business_type"] == "种植"
    assert me["credit_level"] == "B"  # 720 分推导

    # 申请可覆盖主体档案，Loan 返回快照字段
    resp = client.post("/api/loans", headers=borrower[0], json={
        "amount": 30000, "term_months": 12, "purpose": "养殖饲料采购",
        "subject_type": "farmer", "business_type": "养殖", "region": "示范县",
    })
    assert resp.status_code == 200, resp.text
    loan = resp.json()
    assert loan["borrower_subject_type"] == "farmer"
    assert loan["borrower_business_type"] == "养殖"
    assert loan["borrower_region"] == "示范县"
    # 非法 subject_type -> 400
    resp = client.post("/api/loans", headers=borrower[0], json={
        "amount": 1000, "term_months": 6, "purpose": "测试", "subject_type": "alien",
    })
    assert resp.status_code == 400
