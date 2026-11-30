import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List

import jwt
import pytest
from fastapi.testclient import TestClient

from app.database import get_settings, get_supabase_admin
from app.main import app
from app.security import hash_transactional_pin


class FakeResponse:
    def __init__(self, data: Any):
        self.data = data


class FakeTableQuery:
    def __init__(self, store: Dict[str, List[Dict[str, Any]]], table_name: str):
        self.store = store
        self.table_name = table_name
        self._filters: List[Any] = []
        self._operation: str = "select"
        self._payload: Any = None
        self._limit: int | None = None
        self._order_col: str | None = None
        self._order_desc: bool = False

    def select(self, *_args, **_kwargs):
        self._operation = "select"
        return self

    def insert(self, payload: Dict[str, Any]):
        self._operation = "insert"
        self._payload = payload
        return self

    def update(self, payload: Dict[str, Any]):
        self._operation = "update"
        self._payload = payload
        return self

    def eq(self, col: str, val: Any):
        self._filters.append(lambda row: str(row.get(col)) == str(val))
        return self

    def gte(self, col: str, val: Any):
        self._filters.append(lambda row: str(row.get(col, "")) >= str(val))
        return self

    def order(self, col: str, desc: bool = False):
        self._order_col = col
        self._order_desc = desc
        return self

    def limit(self, n: int):
        self._limit = n
        return self

    def execute(self) -> FakeResponse:
        rows = self.store.setdefault(self.table_name, [])

        if self._operation == "insert":
            record = dict(self._payload)
            record.setdefault("id", str(uuid.uuid4()))
            record.setdefault("created_at", datetime.now(timezone.utc).isoformat())
            rows.append(record)
            return FakeResponse([record])

        matched = [r for r in rows if all(f(r) for f in self._filters)]

        if self._operation == "update":
            for r in matched:
                r.update(self._payload)
            return FakeResponse(matched)

        if self._order_col:
            matched = sorted(
                matched,
                key=lambda x: str(x.get(self._order_col, "")),
                reverse=self._order_desc,
            )
        if self._limit is not None:
            matched = matched[: self._limit]
        return FakeResponse(matched)


class FakeRPCCall:
    def __init__(self, db: "InMemorySupabase", fn_name: str, params: Dict[str, Any]):
        self.db = db
        self.fn_name = fn_name
        self.params = params

    def execute(self) -> FakeResponse:
        if self.fn_name == "execute_atomic_balance_change":
            return FakeResponse(self.db._rpc_balance_change(self.params))
        if self.fn_name == "execute_atomic_transfer":
            return FakeResponse(self.db._rpc_transfer(self.params))
        raise ValueError(f"Unknown RPC: {self.fn_name}")


class InMemorySupabase:
    """Simula em memória o comportamento transacional e RPCs do PostgreSQL/Supabase."""

    def __init__(self):
        self.user_a_id = str(uuid.uuid4())
        self.user_b_id = str(uuid.uuid4())
        self.acc_a_id = str(uuid.uuid4())
        self.acc_b_id = str(uuid.uuid4())
        self.prod_cdb_id = str(uuid.uuid4())

        self.store: Dict[str, List[Dict[str, Any]]] = {
            "accounts": [
                {
                    "id": self.acc_a_id,
                    "user_id": self.user_a_id,
                    "account_number": "1000001-8",
                    "full_name": "Alice AppSec",
                    "document_cpf": "12345678901",
                    "balance": "2000.00",
                    "daily_transfer_limit": "10000.00",
                    "pin_hash": hash_transactional_pin("4826"),
                    "failed_pin_attempts": 0,
                    "pin_locked_until": None,
                    "status": "ACTIVE",
                },
                {
                    "id": self.acc_b_id,
                    "user_id": self.user_b_id,
                    "account_number": "2000002-4",
                    "full_name": "Bruno Destino",
                    "document_cpf": "98765432100",
                    "balance": "500.00",
                    "daily_transfer_limit": "10000.00",
                    "pin_hash": hash_transactional_pin("9371"),
                    "failed_pin_attempts": 0,
                    "pin_locked_until": None,
                    "status": "ACTIVE",
                },
            ],
            "transactions": [],
            "financial_products": [
                {
                    "id": self.prod_cdb_id,
                    "code": "CDB_LIQ_DIARIA_100",
                    "name": "CDB Liquidez Diária 100% CDI",
                    "category": "FIXED_INCOME",
                    "annual_yield_rate": "0.1125",
                    "min_investment": "10.00",
                    "liquidity": "DAILY",
                    "risk_level": "LOW",
                    "active": True,
                }
            ],
            "account_investments": [],
            "loans": [],
            "audit_logs": [],
        }

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self.store, name)

    def rpc(self, fn_name: str, params: Dict[str, Any]) -> FakeRPCCall:
        return FakeRPCCall(self, fn_name, params)

    def _rpc_balance_change(self, params: Dict[str, Any]) -> Dict[str, Any]:
        acc_id = params["p_account_id"]
        delta = Decimal(str(params["p_delta"]))
        idem_key = params["p_idempotency_key"]
        tx_type = params["p_transaction_type"]

        for tx in self.store["transactions"]:
            if tx["idempotency_key"] == idem_key:
                acc = next(a for a in self.store["accounts"] if a["id"] == acc_id)
                return {
                    "transaction_id": tx["id"],
                    "idempotency_key": idem_key,
                    "account_id": acc_id,
                    "amount": tx["amount"],
                    "new_balance": acc["balance"],
                    "transaction_type": tx["transaction_type"],
                    "status": "COMPLETED",
                    "idempotent_replay": True,
                    "created_at": tx["created_at"],
                }

        acc = next((a for a in self.store["accounts"] if a["id"] == acc_id), None)
        if not acc:
            raise RuntimeError("ACCOUNT_NOT_FOUND")

        new_balance = Decimal(str(acc["balance"])) + delta
        if new_balance < Decimal("0.00"):
            raise RuntimeError("INSUFFICIENT_FUNDS")

        acc["balance"] = str(new_balance)
        tx_id = str(uuid.uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()
        self.store["transactions"].append(
            {
                "id": tx_id,
                "idempotency_key": idem_key,
                "sender_account_id": acc_id if delta < 0 else None,
                "receiver_account_id": acc_id if delta > 0 else None,
                "amount": str(abs(delta)),
                "transaction_type": tx_type,
                "description": params.get("p_description"),
                "status": "COMPLETED",
                "created_at": now_iso,
            }
        )
        return {
            "transaction_id": tx_id,
            "idempotency_key": idem_key,
            "account_id": acc_id,
            "amount": str(abs(delta)),
            "new_balance": str(new_balance),
            "transaction_type": tx_type,
            "status": "COMPLETED",
            "idempotent_replay": False,
            "created_at": now_iso,
        }

    def _rpc_transfer(self, params: Dict[str, Any]) -> Dict[str, Any]:
        sender_id = params["p_sender_account_id"]
        receiver_id = params["p_receiver_account_id"]
        amount = Decimal(str(params["p_amount"]))
        idem_key = params["p_idempotency_key"]

        for tx in self.store["transactions"]:
            if tx["idempotency_key"] == idem_key:
                sender = next(a for a in self.store["accounts"] if a["id"] == sender_id)
                return {
                    "transaction_id": tx["id"],
                    "idempotency_key": idem_key,
                    "sender_account_id": sender_id,
                    "receiver_account_id": receiver_id,
                    "amount": tx["amount"],
                    "sender_new_balance": sender["balance"],
                    "status": "COMPLETED",
                    "idempotent_replay": True,
                    "created_at": tx["created_at"],
                }

        sender = next(a for a in self.store["accounts"] if a["id"] == sender_id)
        receiver = next(a for a in self.store["accounts"] if a["id"] == receiver_id)

        sender_bal = Decimal(str(sender["balance"]))
        if sender_bal < amount:
            raise RuntimeError("INSUFFICIENT_FUNDS")

        sender["balance"] = str(sender_bal - amount)
        receiver["balance"] = str(Decimal(str(receiver["balance"])) + amount)

        tx_id = str(uuid.uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()
        self.store["transactions"].append(
            {
                "id": tx_id,
                "idempotency_key": idem_key,
                "sender_account_id": sender_id,
                "receiver_account_id": receiver_id,
                "amount": str(amount),
                "transaction_type": "TRANSFER",
                "description": params.get("p_description"),
                "status": "COMPLETED",
                "created_at": now_iso,
            }
        )
        return {
            "transaction_id": tx_id,
            "idempotency_key": idem_key,
            "sender_account_id": sender_id,
            "receiver_account_id": receiver_id,
            "amount": str(amount),
            "sender_new_balance": sender["balance"],
            "status": "COMPLETED",
            "idempotent_replay": False,
            "created_at": now_iso,
        }


@pytest.fixture()
def fake_db() -> InMemorySupabase:
    db = InMemorySupabase()
    app.dependency_overrides[get_supabase_admin] = lambda: db
    yield db
    app.dependency_overrides.clear()


@pytest.fixture()
def client(fake_db: InMemorySupabase) -> TestClient:
    return TestClient(app)


def _make_jwt(user_id: str) -> str:
    settings = get_settings()
    now = int(datetime.now(timezone.utc).timestamp())
    return jwt.encode(
        {
            "sub": user_id,
            "email": "alice@bancodigital.com.br",
            "aud": "authenticated",
            "role": "authenticated",
            "iat": now,
            "exp": now + 3600,
        },
        settings.supabase_jwt_secret,
        algorithm="HS256",
    )


def test_health_and_security_headers(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"


def test_reject_float_monetary_input(client: TestClient, fake_db: InMemorySupabase):
    token = _make_jwt(fake_db.user_a_id)
    resp = client.post(
        "/api/v1/transactions/deposit",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "amount": 150.75,  # Float bruto deve ser rejeitado
            "idempotency_key": "idem-float-test-001",
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"] == "VALIDATION_ERROR"


def test_idempotent_deposit_and_atomic_transfer(
    client: TestClient, fake_db: InMemorySupabase, monkeypatch
):
    # Força horário diurno (14h UTC = 11h BRT) para testar fluxo padrão
    monkeypatch.setattr("app.services.transactions.is_nighttime_window", lambda _now=None: False)

    token = _make_jwt(fake_db.user_a_id)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Depósito de R$ 500,00 (Saldo vai de 2000.00 para 2500.00)
    dep1 = client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"amount": "500.00", "idempotency_key": "dep-key-10001"},
    )
    assert dep1.status_code == 201
    assert Decimal(dep1.json()["new_balance"]) == Decimal("2500.00")
    assert dep1.json()["idempotent_replay"] is False

    # 2. Replay idempotente do mesmo depósito não altera o saldo novamente
    dep2 = client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"amount": "500.00", "idempotency_key": "dep-key-10001"},
    )
    assert dep2.status_code == 201
    assert Decimal(dep2.json()["new_balance"]) == Decimal("2500.00")
    assert dep2.json()["idempotent_replay"] is True

    # 3. Transferência PIX de R$ 300,00 para Bruno (2000002-4)
    tx_resp = client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "receiver_account_number": "2000002-4",
            "amount": "300.00",
            "transactional_pin": "4826",
            "idempotency_key": "pix-key-20001",
            "description": "Pagamento consultoria",
        },
    )
    assert tx_resp.status_code == 201
    assert Decimal(tx_resp.json()["new_balance"]) == Decimal("2200.00")

    # Verifica se o destinatário recebeu os R$ 300,00 (500 + 300 = 800.00)
    receiver = next(a for a in fake_db.store["accounts"] if a["id"] == fake_db.acc_b_id)
    assert Decimal(receiver["balance"]) == Decimal("800.00")


def test_pin_brute_force_lockout(client: TestClient, fake_db: InMemorySupabase):
    token = _make_jwt(fake_db.user_a_id)
    headers = {"Authorization": f"Bearer {token}"}

    # 1ª e 2ª tentativas erradas -> 401 Unauthorized
    for i in range(2):
        r = client.post(
            "/api/v1/transactions/transfer",
            headers=headers,
            json={
                "receiver_account_number": "2000002-4",
                "amount": "50.00",
                "transactional_pin": "9990",
                "idempotency_key": f"brute-key-{i}",
            },
        )
        assert r.status_code == 401

    # 3ª tentativa errada -> Aciona lockout (423 Locked)
    r3 = client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "receiver_account_number": "2000002-4",
            "amount": "50.00",
            "transactional_pin": "9990",
            "idempotency_key": "brute-key-3",
        },
    )
    assert r3.status_code == 423

    # Mesmo informando o PIN correto em seguida, continua bloqueado durante a janela de lockout
    r4 = client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "receiver_account_number": "2000002-4",
            "amount": "50.00",
            "transactional_pin": "4826",
            "idempotency_key": "brute-key-4",
        },
    )
    assert r4.status_code == 423


def test_investment_apply_and_redeem(client: TestClient, fake_db: InMemorySupabase):
    token = _make_jwt(fake_db.user_a_id)
    headers = {"Authorization": f"Bearer {token}"}

    inv_resp = client.post(
        "/api/v1/products/invest",
        headers=headers,
        json={
            "product_code": "CDB_LIQ_DIARIA_100",
            "amount": "1000.00",
            "transactional_pin": "4826",
            "idempotency_key": "inv-apply-001",
        },
    )
    assert inv_resp.status_code == 201
    inv_id = inv_resp.json()["investment_id"]

    redeem_resp = client.post(
        "/api/v1/products/redeem",
        headers=headers,
        json={
            "investment_id": inv_id,
            "transactional_pin": "4826",
            "idempotency_key": "inv-redeem-001",
        },
    )
    assert redeem_resp.status_code == 200
    assert Decimal(redeem_resp.json()["new_balance"]) >= Decimal("2000.00")


def test_loan_simulation_contract_and_payment(client: TestClient, fake_db: InMemorySupabase):
    token = _make_jwt(fake_db.user_a_id)
    headers = {"Authorization": f"Bearer {token}"}

    sim_resp = client.post(
        "/api/v1/loans/simulate",
        headers=headers,
        json={"principal_amount": "3000.00", "installments_count": 12},
    )
    assert sim_resp.status_code == 200
    sim_data = sim_resp.json()
    assert Decimal(sim_data["total_payable"]) > Decimal("3000.00")

    contract_resp = client.post(
        "/api/v1/loans/contract",
        headers=headers,
        json={
            "principal_amount": "3000.00",
            "installments_count": 12,
            "transactional_pin": "4826",
            "idempotency_key": "loan-contract-001",
        },
    )
    assert contract_resp.status_code == 201
    loan_id = contract_resp.json()["loan_id"]

    pay_resp = client.post(
        f"/api/v1/loans/{loan_id}/pay",
        headers=headers,
        json={
            "transactional_pin": "4826",
            "idempotency_key": "loan-pay-001",
        },
    )
    assert pay_resp.status_code == 200
    assert pay_resp.json()["paid_installments"] == 1
