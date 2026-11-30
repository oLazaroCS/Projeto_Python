import secrets
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, Dict, List

import jwt
from fastapi.testclient import TestClient

from main import app
from security import JWT_SECRET, get_db, hash_pin


# =============================================================================
# 1. SIMULADOR LOCAL DO SUPABASE EM MEMÓRIA (Para rodar no terminal sem nuvem)
# =============================================================================
def make_jwt(user_id: str, email: str = "demo@banco.com") -> str:
    now = int(datetime.now(timezone.utc).timestamp())
    return jwt.encode(
        {"sub": user_id, "email": email, "aud": "authenticated", "iat": now, "exp": now + 86400},
        JWT_SECRET,
        algorithm="HS256",
    )


class SimpleQuery:
    def __init__(self, rows: List[Dict[str, Any]]):
        self.rows = rows
        self.filters: List[Any] = []
        self.op = "select"
        self.payload: Any = None

    def select(self, *_args):
        return self

    def insert(self, data: Dict[str, Any]):
        self.op, self.payload = "insert", data
        return self

    def update(self, data: Dict[str, Any]):
        self.op, self.payload = "update", data
        return self

    def eq(self, col: str, val: Any):
        self.filters.append(lambda r: str(r.get(col)) == str(val))
        return self

    def execute(self):
        if self.op == "insert":
            rec = {"id": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc).isoformat(), **self.payload}
            self.rows.append(rec)
            return SimpleNamespace(data=[rec])

        matched = [r for r in self.rows if all(f(r) for f in self.filters)]
        if self.op == "update":
            for r in matched:
                r.update(self.payload)
        return SimpleNamespace(data=matched)


class LocalSupabase:
    def __init__(self):
        self.u1, self.u2 = str(uuid.uuid4()), str(uuid.uuid4())
        self.a1, self.a2 = str(uuid.uuid4()), str(uuid.uuid4())
        self.users = {
            "alice@banco.com": {"id": self.u1, "password": "12345678"},
            "bruno@banco.com": {"id": self.u2, "password": "12345678"},
        }
        self.store: Dict[str, List[Dict[str, Any]]] = {
            "accounts": [
                {
                    "id": self.a1,
                    "user_id": self.u1,
                    "account_number": "1001-1",
                    "full_name": "Alice Silva",
                    "document_cpf": "11122233344",
                    "balance": "2500.00",
                    "daily_limit": "10000.00",
                    "pin_hash": hash_pin("4826"),
                    "failed_pin_attempts": 0,
                    "pin_locked_until": None,
                    "status": "ACTIVE",
                },
                {
                    "id": self.a2,
                    "user_id": self.u2,
                    "account_number": "2002-2",
                    "full_name": "Bruno Costa",
                    "document_cpf": "99988877766",
                    "balance": "800.00",
                    "daily_limit": "10000.00",
                    "pin_hash": hash_pin("9371"),
                    "failed_pin_attempts": 0,
                    "pin_locked_until": None,
                    "status": "ACTIVE",
                },
            ],
            "transactions": [],
            "financial_products": [
                {"id": "1", "code": "CDB_100_CDI", "name": "CDB Liquidez Diária 100% CDI", "annual_yield_rate": "0.1125", "min_investment": "10.00", "active": True},
                {"id": "2", "code": "CAIXINHA", "name": "Caixinha Reserva Imediata", "annual_yield_rate": "0.1075", "min_investment": "1.00", "active": True},
            ],
            "account_investments": [],
            "loans": [],
            "audit_logs": [],
        }
        self.auth = SimpleNamespace(sign_up=self._sign_up, sign_in_with_password=self._sign_in)

    def _sign_up(self, cred: Dict[str, str]):
        email = cred["email"].lower()
        uid = str(uuid.uuid4())
        self.users[email] = {"id": uid, "password": cred["password"]}
        return SimpleNamespace(user=SimpleNamespace(id=uid), session=SimpleNamespace(access_token=make_jwt(uid, email)))

    def _sign_in(self, cred: Dict[str, str]):
        email = cred["email"].lower()
        u = self.users.get(email)
        if not u or u["password"] != cred["password"]:
            raise ValueError("Credenciais inválidas")
        return SimpleNamespace(user=SimpleNamespace(id=u["id"]), session=SimpleNamespace(access_token=make_jwt(u["id"], email)))

    def table(self, name: str) -> SimpleQuery:
        return SimpleQuery(self.store.setdefault(name, []))

    def rpc(self, fn: str, params: Dict[str, Any]):
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=self._run_rpc(fn, params)))

    def _run_rpc(self, fn: str, p: Dict[str, Any]) -> Dict[str, Any]:
        # Verifica Idempotência
        for tx in self.store["transactions"]:
            if tx["idempotency_key"] == p["p_idempotency_key"]:
                acc_id = p.get("p_account_id") or p.get("p_sender_id")
                acc = next(a for a in self.store["accounts"] if a["id"] == acc_id)
                return {"transaction_id": tx["id"], "amount": tx["amount"], "new_balance": acc["balance"], "idempotent_replay": True}

        if fn == "execute_atomic_balance_change":
            acc = next(a for a in self.store["accounts"] if a["id"] == p["p_account_id"])
            delta = Decimal(str(p["p_delta"]))
            new_bal = Decimal(str(acc["balance"])) + delta
            if new_bal < Decimal("0.00"):
                raise RuntimeError("INSUFFICIENT_FUNDS")
            acc["balance"] = str(new_bal)
            tx_id = str(uuid.uuid4())
            self.store["transactions"].append({
                "id": tx_id,
                "idempotency_key": p["p_idempotency_key"],
                "sender_account_id": acc["id"] if delta < 0 else None,
                "receiver_account_id": acc["id"] if delta > 0 else None,
                "amount": str(abs(delta)),
                "transaction_type": p["p_tx_type"],
                "description": p["p_description"],
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            return {"transaction_id": tx_id, "amount": str(abs(delta)), "new_balance": str(new_bal), "idempotent_replay": False}

        if fn == "execute_atomic_transfer":
            sender = next(a for a in self.store["accounts"] if a["id"] == p["p_sender_id"])
            receiver = next(a for a in self.store["accounts"] if a["id"] == p["p_receiver_id"])
            amt = Decimal(str(p["p_amount"]))
            if Decimal(str(sender["balance"])) < amt:
                raise RuntimeError("INSUFFICIENT_FUNDS")
            sender["balance"] = str(Decimal(str(sender["balance"])) - amt)
            receiver["balance"] = str(Decimal(str(receiver["balance"])) + amt)
            tx_id = str(uuid.uuid4())
            self.store["transactions"].append({
                "id": tx_id,
                "idempotency_key": p["p_idempotency_key"],
                "sender_account_id": sender["id"],
                "receiver_account_id": receiver["id"],
                "amount": str(amt),
                "transaction_type": "TRANSFER",
                "description": p["p_description"],
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            return {"transaction_id": tx_id, "amount": str(amt), "new_balance": sender["balance"], "idempotent_replay": False}
        raise ValueError(fn)


# =============================================================================
# 2. MENU INTERATIVO NO TERMINAL COM INPUT()
# =============================================================================
def run_terminal():
    db = LocalSupabase()
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    token = None
    acc = None

    while True:
        print("\n" + "=" * 62)
        print("   BANCO DIGITAL - TERMINAL INTERATIVO (FastAPI + AppSec)")
        if acc:
            acc = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
            print(f"   Cliente: {acc['full_name']} | Conta: {acc['account_number']} | Saldo: R$ {acc['balance']}")
        print("=" * 62)

        if not token:
            print("  1 - Entrar na Conta Demo 1 (Alice | Conta: 1001-1 | Saldo R$ 2500.00 | PIN: 4826)")
            print("  2 - Entrar na Conta Demo 2 (Bruno | Conta: 2002-2 | Saldo R$ 800.00  | PIN: 9371)")
            print("  3 - Criar Nova Conta")
            print("  0 - Sair")
            op = input("\nOpção: ").strip()

            if op in ("1", "2"):
                email = "alice@banco.com" if op == "1" else "bruno@banco.com"
                pin_dica = "4826" if op == "1" else "9371"
                res = client.post("/api/v1/auth/login", json={"email": email, "password": "12345678"}).json()
                token, acc = res["access_token"], res["account"]
                print(f"\n[OK] Logado como {acc['full_name']}! (Use o PIN {pin_dica} nas operações)")
            elif op == "3":
                res = client.post("/api/v1/auth/register", json={
                    "full_name": input("Nome completo: ").strip(),
                    "email": input("E-mail: ").strip(),
                    "password": input("Senha (mín 8 dígitos): ").strip(),
                    "document_cpf": input("CPF (11 números): ").strip(),
                    "pin": input("PIN de 4 dígitos (ex: 2580): ").strip(),
                })
                if res.status_code == 201:
                    data = res.json()
                    token, acc = data["access_token"], data["account"]
                    print(f"\n[OK] Conta criada! Número: {acc['account_number']}")
                else:
                    print(f"\n[ERRO] {res.json().get('detail')}")
            elif op == "0":
                break
        else:
            headers = {"Authorization": f"Bearer {token}"}
            print("  1 - Depositar via PIX")
            print("  2 - Transferir PIX para outra conta")
            print("  3 - Ver Extrato")
            print("  4 - Investir / Resgatar (CDB e Caixinha)")
            print("  5 - Empréstimo Tabela Price (Simular / Contratar / Pagar)")
            print("  6 - Trocar de Conta (Logout)")
            print("  0 - Sair")
            op = input("\nOpção: ").strip()

            if op == "1":
                val = input("Valor do depósito (ex: 300.00): ").strip()
                res = client.post("/api/v1/transactions/deposit", headers=headers, json={
                    "amount": val,
                    "idempotency_key": f"dep-{secrets.token_hex(4)}",
                })
                print(f"\n-> {res.json()}")

            elif op == "2":
                print("Contas existentes:", [f"{a['account_number']} ({a['full_name']})" for a in db.store["accounts"]])
                res = client.post("/api/v1/transactions/transfer", headers=headers, json={
                    "receiver_account_number": input("Conta destino (ex: 2002-2): ").strip(),
                    "amount": input("Valor (ex: 100.00): ").strip(),
                    "pin": input("Seu PIN: ").strip(),
                    "idempotency_key": f"pix-{secrets.token_hex(4)}",
                })
                print(f"\n-> {res.json()}")

            elif op == "3":
                st = client.get("/api/v1/transactions/statement", headers=headers).json()
                print(f"\nSaldo: R$ {st['current_balance']}")
                for tx in st["transactions"]:
                    print(f"  • {tx['transaction_type']:16} | R$ {tx['amount']:>8} | {tx['description']}")

            elif op == "4":
                prods = client.get("/api/v1/products").json()
                for p in prods:
                    print(f"  • {p['code']} ({p['name']}) - Mín: R$ {p['min_investment']}")
                acao = input("\n[1] Aplicar  [2] Resgatar: ").strip()
                if acao == "1":
                    res = client.post("/api/v1/products/invest", headers=headers, json={
                        "product_code": input("Código (ex: CDB_100_CDI): ").strip(),
                        "amount": input("Valor: ").strip(),
                        "pin": input("Seu PIN: ").strip(),
                        "idempotency_key": f"inv-{secrets.token_hex(4)}",
                    })
                    print(f"\n-> {res.json()}")
                elif acao == "2":
                    invs = [i for i in db.store["account_investments"] if i["account_id"] == acc["id"] and i["status"] == "ACTIVE"]
                    print("Investimentos ativos:", invs)
                    res = client.post("/api/v1/products/redeem", headers=headers, json={
                        "investment_id": input("ID do investimento: ").strip(),
                        "pin": input("Seu PIN: ").strip(),
                        "idempotency_key": f"red-{secrets.token_hex(4)}",
                    })
                    print(f"\n-> {res.json()}")

            elif op == "5":
                acao = input("[1] Simular  [2] Contratar  [3] Pagar Parcela: ").strip()
                if acao in ("1", "2"):
                    val = input("Valor (ex: 2000.00): ").strip()
                    parc = int(input("Parcelas (ex: 12): ").strip() or "12")
                    if acao == "1":
                        print("\n->", client.post("/api/v1/loans/simulate", json={"principal_amount": val, "installments_count": parc}).json())
                    else:
                        res = client.post("/api/v1/loans/contract", headers=headers, json={
                            "principal_amount": val,
                            "installments_count": parc,
                            "pin": input("Seu PIN: ").strip(),
                            "idempotency_key": f"loan-{secrets.token_hex(4)}",
                        })
                        print(f"\n-> {res.json()}")
                elif acao == "3":
                    loans = client.get("/api/v1/loans", headers=headers).json()
                    print("Seus empréstimos:", loans)
                    lid = input("ID do empréstimo: ").strip()
                    res = client.post(f"/api/v1/loans/{lid}/pay", headers=headers, json={
                        "pin": input("Seu PIN: ").strip(),
                        "idempotency_key": f"pay-{secrets.token_hex(4)}",
                    })
                    print(f"\n-> {res.json()}")

            elif op == "6":
                token, acc = None, None
            elif op == "0":
                break


if __name__ == "__main__":
    run_terminal()
