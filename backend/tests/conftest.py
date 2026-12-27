"""测试夹具：FakeChainAdapter + 临时 SQLite，完全离线。"""
import pytest
from fastapi.testclient import TestClient

from app.chain import FakeChainAdapter
from app.main import create_app


@pytest.fixture()
def fake_chain():
    return FakeChainAdapter()


@pytest.fixture()
def client(tmp_path, fake_chain):
    app = create_app(
        chain_adapter=fake_chain,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        llm_api_key="",  # 明确无 key，避免环境变量干扰
    )
    with TestClient(app) as test_client:
        test_client.app_ref = app
        yield test_client


def login(client, username, password):
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture()
def borrower(client):
    data = login(client, "borrower", "borrower123")
    return {"Authorization": f"Bearer {data['token']}"}, data["user"]


@pytest.fixture()
def banker(client):
    data = login(client, "banker", "banker123")
    return {"Authorization": f"Bearer {data['token']}"}, data["user"]


@pytest.fixture()
def auditor(client):
    data = login(client, "auditor", "auditor123")
    return {"Authorization": f"Bearer {data['token']}"}, data["user"]


def apply_loan(client, headers, amount=12000, term_months=12, purpose="装修贷款"):
    resp = client.post(
        "/api/loans", headers=headers,
        json={"amount": amount, "term_months": term_months, "purpose": purpose},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()
