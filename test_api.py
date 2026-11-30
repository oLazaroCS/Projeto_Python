from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

from cli import LocalSupabase, make_jwt
from main import app
from security import get_db


@pytest.fixture()
def db() -> LocalSupabase:
    local_db = LocalSupabase()
    app.dependency_overrides[get_db] = lambda: local_db
    yield local_db
    app.dependency_overrides.clear()


@pytest.fixture()
def client(db: LocalSupabase) -> TestClient:
    return TestClient(app)


def test_reject_float_for_money(client: TestClient, db: LocalSupabase):
    headers = {"Authorization": f"Bearer {make_jwt(db.u1)}"}
    res = client.post("/api/v1/transactions/deposit", headers=headers, json={"amount": 100.50, "idempotency_key": "k1"})
    assert res.status_code == 422


def test_idempotent_deposit_and_pix_transfer(client: TestClient, db: LocalSupabase):
    headers = {"Authorization": f"Bearer {make_jwt(db.u1)}"}

    # 1. Depósito idempotente (2500 + 500 = 3000)
    r1 = client.post("/api/v1/transactions/deposit", headers=headers, json={"amount": "500.00", "idempotency_key": "dep-1"})
    r2 = client.post("/api/v1/transactions/deposit", headers=headers, json={"amount": "500.00", "idempotency_key": "dep-1"})
    assert r1.status_code == 201
    assert r2.json()["idempotent_replay"] is True
    assert Decimal(r2.json()["new_balance"]) == Decimal("3000.00")

    # 2. Transferência PIX de 300.00 para Bruno (2002-2)
    tx = client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={"receiver_account_number": "2002-2", "amount": "300.00", "pin": "4826", "idempotency_key": "pix-1"},
    )
    assert tx.status_code == 201
    assert Decimal(tx.json()["new_balance"]) == Decimal("2700.00")


def test_pin_brute_force_lockout(client: TestClient, db: LocalSupabase):
    headers = {"Authorization": f"Bearer {make_jwt(db.u1)}"}
    for i in range(2):
        r = client.post(
            "/api/v1/transactions/transfer",
            headers=headers,
            json={"receiver_account_number": "2002-2", "amount": "10.00", "pin": "0001", "idempotency_key": f"err-{i}"},
        )
        assert r.status_code == 401

    # 3ª falha bloqueia o PIN (HTTP 423 Locked)
    r3 = client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={"receiver_account_number": "2002-2", "amount": "10.00", "pin": "0001", "idempotency_key": "err-3"},
    )
    assert r3.status_code == 423


def test_invest_and_loan_flow(client: TestClient, db: LocalSupabase):
    headers = {"Authorization": f"Bearer {make_jwt(db.u1)}"}

    inv = client.post(
        "/api/v1/products/invest",
        headers=headers,
        json={"product_code": "CDB_100_CDI", "amount": "500.00", "pin": "4826", "idempotency_key": "inv-1"},
    )
    assert inv.status_code == 201

    loan = client.post(
        "/api/v1/loans/contract",
        headers=headers,
        json={"principal_amount": "1000.00", "installments_count": 10, "pin": "4826", "idempotency_key": "loan-1"},
    )
    assert loan.status_code == 201
