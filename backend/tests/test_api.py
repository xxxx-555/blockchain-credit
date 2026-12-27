"""API 测试：登录角色、贷款全流程、越权、链不可用、哈希校验、仪表盘。"""
import pytest
from fastapi.testclient import TestClient

from app.chain import ChainUnavailable, FakeChainAdapter
from app.main import create_app
from tests.conftest import apply_loan, login


def test_login_roles_and_me(client, borrower, banker, auditor):
    for headers, user, role in [
        (borrower[0], borrower[1], "borrower"),
        (banker[0], banker[1], "banker"),
        (auditor[0], auditor[1], "auditor"),
    ]:
        assert user["role"] == role
        resp = client.get("/api/auth/me", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["username"] == user["username"]
    assert borrower[1]["credit_score"] == 720
    # 密码错误 / 未登录
    assert client.post("/api/auth/login",
                       json={"username": "borrower", "password": "wrong"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_full_loan_lifecycle(client, borrower, banker, fake_chain):
    b_headers, _ = borrower
    k_headers, _ = banker

    loan = apply_loan(client, b_headers, amount=12000, term_months=12)
    assert loan["status"] == "Pending"
    assert loan["annual_rate"] == 0.06
    assert loan["credit_score_snapshot"] == 720
    assert loan["data_hash"].startswith("0x") and len(loan["data_hash"]) == 66
    # 假链上确实存证了
    onchain = fake_chain.get_loan(loan["id"])
    assert onchain.exists and onchain.data_hash == loan["data_hash"]
    assert onchain.principal_cents == 1200000

    resp = client.post(f"/api/loans/{loan['id']}/approve", headers=k_headers)
    assert resp.status_code == 200 and resp.json()["status"] == "Approved"
    assert resp.json()["approved_at"]

    resp = client.post(f"/api/loans/{loan['id']}/disburse", headers=k_headers)
    assert resp.status_code == 200
    disbursed = resp.json()
    assert disbursed["status"] == "Repaying"
    assert disbursed["remaining_principal"] == 12000
    assert disbursed["next_due_date"]

    schedule = client.get(f"/api/loans/{loan['id']}/schedule", headers=b_headers).json()
    assert len(schedule) == 12
    assert round(sum(i["principal"] for i in schedule), 2) == 12000
    assert schedule[0]["due_date"] < schedule[-1]["due_date"]
    # 等额本息：除最后一期外每期 total 相同
    totals = [i["total"] for i in schedule]
    assert len(set(totals[:-1])) == 1

    # 逐期还款直至结清
    for period in range(1, 13):
        resp = client.post(f"/api/loans/{loan['id']}/repay", headers=b_headers, json={})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["installment"]["period"] == period
        assert body["installment"]["paid"] is True
        assert body["tx_hash"].startswith("0x")

    final = client.get(f"/api/loans/{loan['id']}", headers=b_headers).json()
    assert final["status"] == "Settled"
    assert final["remaining_principal"] == 0
    assert final["next_due_date"] is None

    # 结清后信用分 +10，且同步到了链上
    me = client.get("/api/auth/me", headers=b_headers).json()
    assert me["credit_score"] == 730
    assert fake_chain.credit_scores[fake_chain.BORROWER] == 730

    # 已结清重复还款 -> 400
    resp = client.post(f"/api/loans/{loan['id']}/repay", headers=b_headers, json={})
    assert resp.status_code == 400


def test_reject_flow(client, borrower, banker):
    loan = apply_loan(client, borrower[0])
    resp = client.post(f"/api/loans/{loan['id']}/reject", headers=banker[0],
                       json={"reason": "收入证明不足"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "Rejected"
    assert resp.json()["reject_reason"] == "收入证明不足"
    # 状态不符再审批 -> 400
    assert client.post(f"/api/loans/{loan['id']}/approve",
                       headers=banker[0]).status_code == 400


def test_borrower_cannot_approve(client, borrower, banker):
    """演示失败场景：借款人调用审批接口 -> 403。"""
    loan = apply_loan(client, borrower[0])
    for action in ("approve", "disburse"):
        assert client.post(f"/api/loans/{loan['id']}/{action}",
                           headers=borrower[0]).status_code == 403
    assert client.post(f"/api/loans/{loan['id']}/reject", headers=borrower[0],
                       json={"reason": "x"}).status_code == 403
    # 信贷员也不能申请贷款
    assert client.post("/api/loans", headers=banker[0],
                       json={"amount": 1000, "term_months": 6,
                             "purpose": "测试"}).status_code == 403


def test_borrower_cannot_view_others_loan(client, borrower, banker, auditor):
    loan = apply_loan(client, borrower[0])
    # 直接在库里造另一个借款人并登录
    factory = client.app_ref.state.session_factory
    from app.models import User
    from app.security import hash_password

    with factory() as db:
        db.add(User(username="borrower2", password_hash=hash_password("borrower123"),
                    role="borrower", display_name="借款人小李", credit_score=650))
        db.commit()
    other = login(client, "borrower2", "borrower123")
    other_headers = {"Authorization": f"Bearer {other['token']}"}
    assert client.get(f"/api/loans/{loan['id']}", headers=other_headers).status_code == 403
    assert client.get(f"/api/loans/{loan['id']}/schedule",
                      headers=other_headers).status_code == 403
    assert client.get("/api/loans", headers=other_headers).json() == []
    # 信贷员与审计员可看全部
    assert client.get(f"/api/loans/{loan['id']}", headers=banker[0]).status_code == 200
    assert client.get(f"/api/loans/{loan['id']}", headers=auditor[0]).status_code == 200
    assert len(client.get("/api/loans", headers=auditor[0]).json()) == 1
    # 按状态过滤
    assert len(client.get("/api/loans?status=Pending", headers=banker[0]).json()) == 1
    assert client.get("/api/loans?status=Settled", headers=banker[0]).json() == []


class BrokenChainAdapter(FakeChainAdapter):
    """模拟链未启动：所有写操作抛 ChainUnavailable。"""

    def create_loan(self, *args, **kwargs):
        raise ChainUnavailable("区块链节点未连接，请先启动 Hardhat 节点并部署合约")


def test_chain_unavailable_returns_503_and_no_fake_record(tmp_path):
    app = create_app(chain_adapter=BrokenChainAdapter(),
                     database_url=f"sqlite:///{tmp_path / 'broken.db'}", llm_api_key="")
    with TestClient(app) as client:
        data = login(client, "borrower", "borrower123")
        headers = {"Authorization": f"Bearer {data['token']}"}
        resp = client.post("/api/loans", headers=headers,
                           json={"amount": 5000, "term_months": 6, "purpose": "购车"})
        assert resp.status_code == 503
        assert "区块链节点未连接" in resp.json()["detail"]
        # 不落假贷款、不落假交易
        assert client.get("/api/loans", headers=headers).json() == []
        assert client.get("/api/chain/transactions", headers=headers).json() == []


def test_verify_hash_matched_and_chain_transactions(client, borrower, banker):
    loan = apply_loan(client, borrower[0])
    client.post(f"/api/loans/{loan['id']}/approve", headers=banker[0])

    resp = client.post(f"/api/chain/verify/{loan['id']}", headers=borrower[0])
    assert resp.status_code == 200
    body = resp.json()
    assert body["matched"] is True
    assert body["onchain_hash"] == body["computed_hash"] == loan["data_hash"]
    assert body["checked_at"]

    txs = client.get("/api/chain/transactions", headers=borrower[0]).json()
    assert [t["action"] for t in txs] == ["approveLoan", "createLoan"]  # 倒序
    detail = client.get(f"/api/chain/transactions/{txs[0]['tx_hash']}",
                        headers=borrower[0]).json()
    assert detail["event_name"] == "LoanApproved"
    assert detail["loan_id"] == loan["id"]
    assert detail["block_number"] is not None
    assert client.get("/api/chain/transactions/0xdeadbeef",
                      headers=borrower[0]).status_code == 404


def test_dashboard_stats(client, borrower, banker):
    loan1 = apply_loan(client, borrower[0], amount=10000)
    apply_loan(client, borrower[0], amount=20000)
    client.post(f"/api/loans/{loan1['id']}/approve", headers=banker[0])
    client.post(f"/api/loans/{loan1['id']}/disburse", headers=banker[0])

    stats = client.get("/api/dashboard/stats", headers=borrower[0]).json()
    assert stats["pending_count"] == 1
    assert stats["repaying_count"] == 1
    assert stats["overdue_count"] == 0
    assert stats["settled_count"] == 0
    assert stats["total_loans"] == 2
    assert stats["total_amount"] == 30000
    assert stats["chain_tx_count"] == 4  # 2 次 createLoan + approve + disburse
    assert stats["recent"] and stats["recent"][0]["action"] == "disburse"


def test_mark_overdue_deducts_credit_and_still_repayable(client, borrower, banker):
    b_headers, _ = borrower
    k_headers, _ = banker
    loan = apply_loan(client, b_headers, amount=6000, term_months=2)
    client.post(f"/api/loans/{loan['id']}/approve", headers=k_headers)
    # 未放款不能标记逾期；借款人无权标记
    assert client.post(f"/api/loans/{loan['id']}/mark-overdue",
                       headers=k_headers).status_code == 400
    client.post(f"/api/loans/{loan['id']}/disburse", headers=k_headers)
    assert client.post(f"/api/loans/{loan['id']}/mark-overdue",
                       headers=b_headers).status_code == 403
    resp = client.post(f"/api/loans/{loan['id']}/mark-overdue", headers=k_headers)
    assert resp.status_code == 200 and resp.json()["status"] == "Overdue"
    me = client.get("/api/auth/me", headers=b_headers).json()
    assert me["credit_score"] == 700  # 720 - 20
    # 逾期后仍可还款结清
    for _ in range(2):
        assert client.post(f"/api/loans/{loan['id']}/repay",
                           headers=b_headers, json={}).status_code == 200
    final = client.get(f"/api/loans/{loan['id']}", headers=b_headers).json()
    assert final["status"] == "Settled"
