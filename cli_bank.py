import os
import secrets
import sys
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from fastapi.testclient import TestClient

from app.database import get_settings, get_supabase_admin
from app.main import app
from app.security import hash_transactional_pin
import jwt


# =============================================================================
# MOTOR EM MEMÓRIA (PERMITE TESTAR 100% DA API NO TERMINAL SEM SUPABASE CONFIGURADO)
# =============================================================================
class LocalAuthUser:
    def __init__(self, user_id: str, email: str):
        self.id = user_id
        self.email = email


class LocalAuthSession:
    def __init__(self, access_token: str):
        self.access_token = access_token


class LocalAuthProvider:
    def __init__(self, store: Dict[str, Any]):
        self.store = store
        self.users_by_email: Dict[str, Dict[str, str]] = {}

    def _generate_jwt(self, user_id: str, email: str) -> str:
        settings = get_settings()
        now = int(datetime.now(timezone.utc).timestamp())
        return jwt.encode(
            {
                "sub": user_id,
                "email": email,
                "aud": "authenticated",
                "role": "authenticated",
                "iat": now,
                "exp": now + 86400,
            },
            settings.supabase_jwt_secret,
            algorithm="HS256",
        )

    def register_seed_user(self, user_id: str, email: str, password: str) -> None:
        self.users_by_email[email.lower()] = {
            "user_id": user_id,
            "email": email.lower(),
            "password": password,
        }

    def sign_up(self, credentials: Dict[str, str]):
        email = credentials["email"].strip().lower()
        password = credentials["password"]
        if email in self.users_by_email:
            raise ValueError("E-mail já cadastrado.")
        user_id = str(uuid.uuid4())
        self.users_by_email[email] = {
            "user_id": user_id,
            "email": email,
            "password": password,
        }
        token = self._generate_jwt(user_id, email)
        return SimpleNamespace(
            user=LocalAuthUser(user_id, email),
            session=LocalAuthSession(token),
        )

    def sign_in_with_password(self, credentials: Dict[str, str]):
        email = credentials["email"].strip().lower()
        password = credentials["password"]
        record = self.users_by_email.get(email)
        if not record or record["password"] != password:
            raise ValueError("Credenciais inválidas.")
        token = self._generate_jwt(record["user_id"], email)
        return SimpleNamespace(
            user=LocalAuthUser(record["user_id"], email),
            session=LocalAuthSession(token),
        )


class LocalResponse:
    def __init__(self, data: Any):
        self.data = data


class LocalTableQuery:
    def __init__(self, store: Dict[str, List[Dict[str, Any]]], table_name: str):
        self.store = store
        self.table_name = table_name
        self._filters: List[Any] = []
        self._operation: str = "select"
        self._payload: Any = None
        self._limit: Optional[int] = None
        self._order_col: Optional[str] = None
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

    def execute(self) -> LocalResponse:
        rows = self.store.setdefault(self.table_name, [])

        if self._operation == "insert":
            record = dict(self._payload)
            record.setdefault("id", str(uuid.uuid4()))
            record.setdefault("created_at", datetime.now(timezone.utc).isoformat())
            rows.append(record)
            return LocalResponse([record])

        matched = [r for r in rows if all(f(r) for f in self._filters)]

        if self._operation == "update":
            for r in matched:
                r.update(self._payload)
            return LocalResponse(matched)

        if self._order_col:
            matched = sorted(
                matched,
                key=lambda x: str(x.get(self._order_col, "")),
                reverse=self._order_desc,
            )
        if self._limit is not None:
            matched = matched[: self._limit]
        return LocalResponse(matched)


class LocalRPCCall:
    def __init__(self, db: "InteractiveLocalSupabase", fn_name: str, params: Dict[str, Any]):
        self.db = db
        self.fn_name = fn_name
        self.params = params

    def execute(self) -> LocalResponse:
        if self.fn_name == "execute_atomic_balance_change":
            return LocalResponse(self.db.rpc_balance_change(self.params))
        if self.fn_name == "execute_atomic_transfer":
            return LocalResponse(self.db.rpc_transfer(self.params))
        raise ValueError(f"RPC desconhecida: {self.fn_name}")


class InteractiveLocalSupabase:
    """Banco transacional em memória com 2 contas pré-cadastradas para testes imediatos."""

    def __init__(self):
        self.alice_user_id = str(uuid.uuid4())
        self.bruno_user_id = str(uuid.uuid4())
        self.alice_acc_id = str(uuid.uuid4())
        self.bruno_acc_id = str(uuid.uuid4())

        self.store: Dict[str, List[Dict[str, Any]]] = {
            "accounts": [
                {
                    "id": self.alice_acc_id,
                    "user_id": self.alice_user_id,
                    "account_number": "1000001-8",
                    "full_name": "Alice Silva (Conta Demo 1)",
                    "document_cpf": "11122233344",
                    "balance": "2500.00",
                    "daily_transfer_limit": "10000.00",
                    "pin_hash": hash_transactional_pin("4826"),
                    "failed_pin_attempts": 0,
                    "pin_locked_until": None,
                    "status": "ACTIVE",
                },
                {
                    "id": self.bruno_acc_id,
                    "user_id": self.bruno_user_id,
                    "account_number": "2000002-4",
                    "full_name": "Bruno Costa (Conta Demo 2)",
                    "document_cpf": "99988877766",
                    "balance": "800.00",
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
                    "id": str(uuid.uuid4()),
                    "code": "CDB_LIQ_DIARIA_100",
                    "name": "CDB Liquidez Diária 100% CDI",
                    "category": "FIXED_INCOME",
                    "annual_yield_rate": "0.1125",
                    "min_investment": "10.00",
                    "liquidity": "DAILY",
                    "risk_level": "LOW",
                    "active": True,
                },
                {
                    "id": str(uuid.uuid4()),
                    "code": "CAIXINHA_RESERVA",
                    "name": "Caixinha Reserva de Emergência",
                    "category": "SAVINGS_BOX",
                    "annual_yield_rate": "0.1075",
                    "min_investment": "1.00",
                    "liquidity": "DAILY",
                    "risk_level": "LOW",
                    "active": True,
                },
                {
                    "id": str(uuid.uuid4()),
                    "code": "LCI_90D_ISENTA",
                    "name": "LCI Imobiliário 90 Dias (Isento IR)",
                    "category": "FIXED_INCOME",
                    "annual_yield_rate": "0.1050",
                    "min_investment": "500.00",
                    "liquidity": "MATURITY_90D",
                    "risk_level": "LOW",
                    "active": True,
                },
            ],
            "account_investments": [],
            "loans": [],
            "audit_logs": [],
        }

        self.auth = LocalAuthProvider(self.store)
        self.auth.register_seed_user(self.alice_user_id, "alice@banco.com", "Senha@123")
        self.auth.register_seed_user(self.bruno_user_id, "bruno@banco.com", "Senha@123")

    def table(self, name: str) -> LocalTableQuery:
        return LocalTableQuery(self.store, name)

    def rpc(self, fn_name: str, params: Dict[str, Any]) -> LocalRPCCall:
        return LocalRPCCall(self, fn_name, params)

    def rpc_balance_change(self, params: Dict[str, Any]) -> Dict[str, Any]:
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

    def rpc_transfer(self, params: Dict[str, Any]) -> Dict[str, Any]:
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


# =============================================================================
# CLIENTE INTERATIVO DE TERMINAL (CONSOLE CLI)
# =============================================================================
class BankTerminalCLI:
    def __init__(self, use_local_simulator: bool = True):
        self.use_local_simulator = use_local_simulator
        self.local_db: Optional[InteractiveLocalSupabase] = None
        if use_local_simulator:
            self.local_db = InteractiveLocalSupabase()
            app.dependency_overrides[get_supabase_admin] = lambda: self.local_db
            # Permite testar transferências a qualquer hora do dia no terminal
            import app.services.transactions as tx_service
            tx_service.is_nighttime_window = lambda _now=None: False

        self.client = TestClient(app)
        self.access_token: Optional[str] = None
        self.current_account: Optional[Dict[str, Any]] = None

    def _headers(self) -> Dict[str, str]:
        if not self.access_token:
            return {}
        return {"Authorization": f"Bearer {self.access_token}"}

    def _print_header(self):
        print("\n" + "=" * 72)
        print("   BANCO DIGITAL CORE API - TERMINAL INTERATIVO (FastAPI + AppSec)")
        mode_str = (
            "SIMULADOR LOCAL EM MEMÓRIA (Pronto para uso)"
            if self.use_local_simulator
            else "SUPABASE REAL (.env)"
        )
        print(f"   Modo: {mode_str}")
        if self.current_account:
            print(
                f"   Logado como: {self.current_account['full_name']} | "
                f"Conta: {self.current_account['account_number']} | "
                f"Saldo: R$ {self.current_account['balance']}"
            )
        else:
            print("   Status: Não autenticado")
        print("=" * 72)

    def _refresh_profile(self):
        if not self.access_token:
            return
        resp = self.client.get("/api/v1/auth/me", headers=self._headers())
        if resp.status_code == 200:
            self.current_account = resp.json()

    def _handle_response(self, resp) -> Optional[Any]:
        try:
            data = resp.json()
        except Exception:
            print(f"\n[HTTP {resp.status_code}] Resposta bruta: {resp.text}")
            return None

        if 200 <= resp.status_code < 300:
            return data

        print(f"\n[ERRO HTTP {resp.status_code}]")
        if isinstance(data, dict):
            if "detail" in data:
                print(f"Motivo: {data['detail']}")
            if "fields" in data:
                for f in data["fields"]:
                    print(f"  - Campo '{f['field']}': {f['message']}")
        else:
            print(data)
        return None

    # -------------------------------------------------------------------------
    # AÇÕES DO MENU DE AUTENTICAÇÃO
    # -------------------------------------------------------------------------
    def quick_demo_login(self, which: int):
        email = "alice@banco.com" if which == 1 else "bruno@banco.com"
        pin_tip = "4826" if which == 1 else "9371"
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "Senha@123"},
        )
        data = self._handle_response(resp)
        if data:
            self.access_token = data["access_token"]
            self.current_account = data["account"]
            print(f"\n[OK] Login realizado com sucesso em '{self.current_account['full_name']}'!")
            print(f"     DICA: O PIN transacional desta conta demo é: {pin_tip}")

    def manual_login(self):
        print("\n--- LOGIN ---")
        email = input("E-mail: ").strip()
        password = input("Senha (mín 8 caracteres): ").strip()
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        data = self._handle_response(resp)
        if data:
            self.access_token = data["access_token"]
            self.current_account = data["account"]
            print(f"\n[OK] Bem-vindo(a), {self.current_account['full_name']}!")

    def register_new_account(self):
        print("\n--- ABRIR NOVA CONTA BANCÁRIA ---")
        full_name = input("Nome completo: ").strip()
        email = input("E-mail: ").strip()
        password = input("Senha (mínimo 8 caracteres): ").strip()
        cpf = input("CPF (apenas 11 números, ex: 12345678901): ").strip()
        pin = input("Crie seu PIN Transacional (4 a 6 dígitos, não use dígitos iguais): ").strip()

        resp = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": full_name,
                "email": email,
                "password": password,
                "document_cpf": cpf,
                "transactional_pin": pin,
            },
        )
        data = self._handle_response(resp)
        if data:
            self.access_token = data["access_token"]
            self.current_account = data["account"]
            print("\n[OK] Conta criada e autenticada com sucesso!")
            print(f"     Número da sua nova conta: {self.current_account['account_number']}")

    # -------------------------------------------------------------------------
    # AÇÕES DO MENU LOGADO
    # -------------------------------------------------------------------------
    def deposit_menu(self):
        print("\n--- DEPÓSITO VIA PIX ---")
        amount = input("Valor do depósito (ex: 500.00): ").strip()
        description = input("Descrição [Depósito via PIX]: ").strip() or "Depósito via PIX"
        idem_default = f"dep-{secrets.token_hex(6)}"
        idem_key = (
            input(f"Chave de Idempotência (Enter para gerar '{idem_default}'): ").strip()
            or idem_default
        )

        resp = self.client.post(
            "/api/v1/transactions/deposit",
            headers=self._headers(),
            json={
                "amount": amount,
                "description": description,
                "idempotency_key": idem_key,
            },
        )
        data = self._handle_response(resp)
        if data:
            self._refresh_profile()
            replay_tag = " (REPLAY IDEMPOTENTE - NÃO DUPLICOU)" if data["idempotent_replay"] else ""
            print(f"\n[OK] Depósito processado!{replay_tag}")
            print(f"     ID Transação : {data['transaction_id']}")
            print(f"     Valor        : R$ {data['amount']}")
            print(f"     Novo Saldo   : R$ {data['new_balance']}")

    def transfer_menu(self):
        print("\n--- TRANSFERÊNCIA PIX / TED ATÔMICA ---")
        if self.use_local_simulator and self.local_db:
            print("Contas disponíveis no simulador:")
            for acc in self.local_db.store["accounts"]:
                marker = " (VOCÊ)" if self.current_account and acc["id"] == self.current_account["id"] else ""
                print(f"  • Conta: {acc['account_number']} | Titular: {acc['full_name']}{marker}")

        dest_acc = input("\nNúmero da conta de destino (ex: 2000002-4): ").strip()
        amount = input("Valor da transferência (ex: 150.00): ").strip()
        pin = input("Seu PIN Transacional (4 a 6 dígitos): ").strip()
        description = input("Descrição [Transferência PIX]: ").strip() or "Transferência PIX"
        idem_default = f"pix-{secrets.token_hex(6)}"
        idem_key = (
            input(f"Chave de Idempotência (Enter para '{idem_default}'): ").strip()
            or idem_default
        )

        resp = self.client.post(
            "/api/v1/transactions/transfer",
            headers=self._headers(),
            json={
                "receiver_account_number": dest_acc,
                "amount": amount,
                "transactional_pin": pin,
                "description": description,
                "idempotency_key": idem_key,
            },
        )
        data = self._handle_response(resp)
        if data:
            self._refresh_profile()
            print("\n[OK] Transferência PIX concluída com sucesso!")
            print(f"     ID Transação : {data['transaction_id']}")
            print(f"     Valor Enviado: R$ {data['amount']}")
            print(f"     Novo Saldo   : R$ {data['new_balance']}")

    def statement_menu(self):
        print("\n--- EXTRATO E SALDO DA CONTA ---")
        resp = self.client.get("/api/v1/transactions/statement", headers=self._headers())
        data = self._handle_response(resp)
        if not data:
            return
        self._refresh_profile()
        print(f"Saldo Atual: R$ {data['current_balance']}")
        txs = data.get("transactions", [])
        if not txs:
            print("Nenhuma movimentação registrada ainda.")
            return

        print("-" * 72)
        for tx in txs:
            direction = (
                "SAÍDA (-)"
                if str(tx.get("sender_account_id")) == str(data["account_id"])
                else "ENTRADA (+)"
            )
            print(
                f"[{tx['created_at'][:19]}] {direction:11} | "
                f"{tx['transaction_type']:18} | R$ {tx['amount']:>10} | {tx.get('description') or ''}"
            )
        print("-" * 72)

    def investments_menu(self):
        print("\n--- PRODUTOS FINANCEIROS & INVESTIMENTOS ---")
        resp = self.client.get("/api/v1/products", headers=self._headers())
        products = self._handle_response(resp)
        if not products:
            return

        print("\nCatálogo Disponível:")
        for idx, p in enumerate(products, start=1):
            rate_pct = (Decimal(str(p["annual_yield_rate"])) * Decimal("100")).quantize(Decimal("0.01"))
            print(
                f"  [{idx}] Código: {p['code']:20} | {p['name']}\n"
                f"      Taxa: {rate_pct}% a.a. | Mínimo: R$ {p['min_investment']} | Liquidez: {p['liquidity']}"
            )

        print("\nO que deseja fazer?")
        print("  1 - Aplicar em um produto")
        print("  2 - Resgatar um investimento ativo")
        print("  0 - Voltar")
        sub = input("Opção: ").strip()

        if sub == "1":
            code = input("Digite o código do produto (ex: CDB_LIQ_DIARIA_100): ").strip()
            amount = input("Valor a investir (ex: 500.00): ").strip()
            pin = input("Seu PIN Transacional: ").strip()
            resp_inv = self.client.post(
                "/api/v1/products/invest",
                headers=self._headers(),
                json={
                    "product_code": code,
                    "amount": amount,
                    "transactional_pin": pin,
                    "idempotency_key": f"inv-{secrets.token_hex(6)}",
                },
            )
            res = self._handle_response(resp_inv)
            if res:
                self._refresh_profile()
                print("\n[OK] Aplicação realizada com sucesso!")
                print(f"     ID do Investimento       : {res['investment_id']}")
                print(f"     Produto                  : {res['product_name']}")
                print(f"     Valor Aplicado           : R$ {res['principal_amount']}")
                print(f"     Projeção Líquida (30 dias): R$ {res['net_projected_value']}")

        elif sub == "2":
            if self.use_local_simulator and self.local_db and self.current_account:
                active_invs = [
                    i
                    for i in self.local_db.store["account_investments"]
                    if i["account_id"] == self.current_account["id"] and i["status"] == "ACTIVE"
                ]
                if active_invs:
                    print("\nSeus investimentos ativos:")
                    for inv in active_invs:
                        print(f"  • ID: {inv['id']} | Principal: R$ {inv['principal_amount']}")
                else:
                    print("\nVocê não possui investimentos ativos para resgatar.")
                    return

            inv_id = input("Digite o ID do investimento para resgatar: ").strip()
            pin = input("Seu PIN Transacional: ").strip()
            resp_red = self.client.post(
                "/api/v1/products/redeem",
                headers=self._headers(),
                json={
                    "investment_id": inv_id,
                    "transactional_pin": pin,
                    "idempotency_key": f"red-{secrets.token_hex(6)}",
                },
            )
            res = self._handle_response(resp_red)
            if res:
                self._refresh_profile()
                print("\n[OK] Resgate concluído!")
                print(f"     Valor Líquido Creditado: R$ {res['amount']}")
                print(f"     Novo Saldo em Conta    : R$ {res['new_balance']}")

    def loans_menu(self):
        print("\n--- EMPRÉSTIMOS E CRÉDITO (TABELA PRICE) ---")
        print("  1 - Simular Empréstimo (Tabela Price + CET)")
        print("  2 - Contratar Empréstimo (Desembolso imediato na conta)")
        print("  3 - Listar Meus Contratos e Pagar Parcela")
        print("  0 - Voltar")
        sub = input("Opção: ").strip()

        if sub == "1":
            principal = input("Valor desejado (ex: 3000.00): ").strip()
            installments = int(input("Número de parcelas (1 a 48): ").strip() or "12")
            resp = self.client.post(
                "/api/v1/loans/simulate",
                headers=self._headers(),
                json={"principal_amount": principal, "installments_count": installments},
            )
            sim = self._handle_response(resp)
            if sim:
                print("\n--- RESULTADO DA SIMULAÇÃO (TABELA PRICE) ---")
                print(f"  Valor Solicitado : R$ {sim['principal_amount']}")
                print(f"  Parcelas         : {sim['installments_count']}x de R$ {sim['installment_amount']}")
                print(f"  Taxa de Juros    : {Decimal(str(sim['monthly_interest_rate'])) * 100:.2f}% a.m.")
                print(f"  Total de Juros   : R$ {sim['total_interest']}")
                print(f"  Total a Pagar    : R$ {sim['total_payable']}")
                print(f"  CET Anual        : {Decimal(str(sim['cet_annual_rate'])) * 100:.2f}% a.a.")

        elif sub == "2":
            principal = input("Valor a contratar (ex: 3000.00): ").strip()
            installments = int(input("Número de parcelas (1 a 48): ").strip() or "12")
            pin = input("Seu PIN Transacional: ").strip()
            resp = self.client.post(
                "/api/v1/loans/contract",
                headers=self._headers(),
                json={
                    "principal_amount": principal,
                    "installments_count": installments,
                    "transactional_pin": pin,
                    "idempotency_key": f"loan-{secrets.token_hex(6)}",
                },
            )
            loan = self._handle_response(resp)
            if loan:
                self._refresh_profile()
                print("\n[OK] Empréstimo contratado e creditado na sua conta!")
                print(f"     ID do Contrato : {loan['loan_id']}")
                print(f"     Valor Liberado : R$ {loan['principal_amount']}")
                print(f"     Parcelas       : {loan['installments_count']}x de R$ {loan['installment_amount']}")
                print(f"     Novo Saldo     : R$ {self.current_account['balance']}")

        elif sub == "3":
            resp = self.client.get("/api/v1/loans", headers=self._headers())
            loans = self._handle_response(resp)
            if not loans:
                print("\nNenhum contrato de empréstimo encontrado.")
                return

            print("\nSeus Contratos de Empréstimo:")
            for l in loans:
                print(
                    f"  • ID: {l['loan_id']} | Status: {l['status']} | "
                    f"Parcelas Pagas: {l['paid_installments']}/{l['installments_count']} | "
                    f"Valor Parcela: R$ {l['installment_amount']} | "
                    f"Saldo Devedor: R$ {l['outstanding_balance']}"
                )

            pay_choice = input("\nDeseja pagar 1 parcela agora? Digite o ID do contrato (ou Enter para voltar): ").strip()
            if pay_choice:
                pin = input("Seu PIN Transacional: ").strip()
                pay_resp = self.client.post(
                    f"/api/v1/loans/{pay_choice}/pay",
                    headers=self._headers(),
                    json={
                        "transactional_pin": pin,
                        "idempotency_key": f"pay-{secrets.token_hex(6)}",
                    },
                )
                updated = self._handle_response(pay_resp)
                if updated:
                    self._refresh_profile()
                    print("\n[OK] Parcela paga com sucesso!")
                    print(
                        f"     Parcelas Pagas : {updated['paid_installments']}/{updated['installments_count']}"
                    )
                    print(f"     Saldo Devedor  : R$ {updated['outstanding_balance']}")
                    print(f"     Status Contrato: {updated['status']}")

    def rotate_pin_menu(self):
        print("\n--- ALTERAR PIN TRANSACIONAL (ARGON2ID) ---")
        current_pin = input("PIN Atual: ").strip()
        new_pin = input("Novo PIN (4 a 6 dígitos, não use números repetidos): ").strip()
        resp = self.client.put(
            "/api/v1/auth/pin",
            headers=self._headers(),
            json={"current_pin": current_pin, "new_pin": new_pin},
        )
        data = self._handle_response(resp)
        if data:
            print("\n[OK] PIN Transacional atualizado e re-hasheado com Argon2id!")

    def show_audit_logs(self):
        print("\n--- TRILHA DE AUDITORIA APPSEC (audit_logs) ---")
        if not self.use_local_simulator or not self.local_db:
            print("No modo Supabase real, consulte a tabela 'public.audit_logs' via SQL Editor.")
            return
        logs = self.local_db.store.get("audit_logs", [])
        if not logs:
            print("Nenhum evento registrado ainda.")
            return
        for entry in reversed(logs[-15:]):
            print(
                f"[{entry['created_at'][:19]}] [{entry['severity']:8}] "
                f"{entry['event_type']:26} | Detalhes: {entry.get('details')}"
            )

    def run(self):
        while True:
            self._print_header()
            if not self.access_token:
                print("Escolha uma opção:")
                if self.use_local_simulator:
                    print("  1 - Login Rápido Conta Demo 1 (Alice | Saldo R$ 2.500,00 | PIN: 4826)")
                    print("  2 - Login Rápido Conta Demo 2 (Bruno | Saldo R$ 800,00   | PIN: 9371)")
                print("  3 - Abrir Nova Conta Bancária (/api/v1/auth/register)")
                print("  4 - Login Manual com E-mail e Senha (/api/v1/auth/login)")
                print("  0 - Sair")
                choice = input("\nDigite a opção desejada: ").strip()

                if choice == "1" and self.use_local_simulator:
                    self.quick_demo_login(1)
                elif choice == "2" and self.use_local_simulator:
                    self.quick_demo_login(2)
                elif choice == "3":
                    self.register_new_account()
                elif choice == "4":
                    self.manual_login()
                elif choice == "0":
                    print("\nEncerrando terminal do Banco Digital. Até logo!")
                    break
                else:
                    print("\n[!] Opção inválida.")
            else:
                print("Menu da Conta:")
                print("  1 - Depositar via PIX (/api/v1/transactions/deposit)")
                print("  2 - Transferir PIX para outra conta (/api/v1/transactions/transfer)")
                print("  3 - Consultar Extrato e Saldo (/api/v1/transactions/statement)")
                print("  4 - Investimentos: CDB, Caixinha, LCI (/api/v1/products)")
                print("  5 - Empréstimos: Simular, Contratar e Pagar (/api/v1/loans)")
                print("  6 - Alterar PIN Transacional Argon2id (/api/v1/auth/pin)")
                print("  7 - Ver Logs de Auditoria AppSec (audit_logs)")
                print("  8 - Trocar de Conta (Logout)")
                print("  0 - Sair")
                choice = input("\nDigite a opção desejada: ").strip()

                if choice == "1":
                    self.deposit_menu()
                elif choice == "2":
                    self.transfer_menu()
                elif choice == "3":
                    self.statement_menu()
                elif choice == "4":
                    self.investments_menu()
                elif choice == "5":
                    self.loans_menu()
                elif choice == "6":
                    self.rotate_pin_menu()
                elif choice == "7":
                    self.show_audit_logs()
                elif choice == "8":
                    self.access_token = None
                    self.current_account = None
                    print("\n[OK] Sessão encerrada.")
                elif choice == "0":
                    print("\nEncerrando terminal do Banco Digital. Até logo!")
                    break
                else:
                    print("\n[!] Opção inválida.")


if __name__ == "__main__":
    use_real_supabase = "--supabase" in sys.argv
    try:
        cli = BankTerminalCLI(use_local_simulator=not use_real_supabase)
        cli.run()
    except KeyboardInterrupt:
        print("\n\nOperação cancelada pelo usuário. Até logo!")
