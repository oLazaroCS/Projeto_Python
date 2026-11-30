import secrets
from decimal import Decimal
from typing import Any, Dict

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from schemas import (
    DepositInput,
    InvestInput,
    LoanContractInput,
    LoanPayInput,
    LoanSimulateInput,
    LoginInput,
    RedeemInput,
    RegisterInput,
    TransferInput,
    round_money,
)
from security import audit, get_current_user, get_db, hash_pin, limiter, verify_account_pin

app = FastAPI(title="Banco Digital API (Enxuta)", version="2.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"error": "VALIDATION_ERROR", "detail": exc.errors()[0].get("msg", "Dados inválidos.")},
    )


def get_my_account(db: Any, user_id: str) -> Dict[str, Any]:
    res = db.table("accounts").select("*").eq("user_id", user_id).execute()
    if not res.data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conta não encontrada.")
    return res.data[0]


# =============================================================================
# 1. AUTENTICAÇÃO E CONTA (/api/v1/auth)
# =============================================================================
@app.post("/api/v1/auth/register", status_code=201, tags=["Auth"])
@limiter.limit("10/minute")
def register(request: Request, data: RegisterInput, db: Any = Depends(get_db)):
    if db.table("accounts").select("id").eq("document_cpf", data.document_cpf).execute().data:
        raise HTTPException(409, "CPF já cadastrado.")

    try:
        auth_res = db.auth.sign_up({"email": data.email, "password": data.password})
    except Exception as exc:
        raise HTTPException(400, "Erro ao criar usuário no Auth.") from exc

    acc_num = f"{secrets.randbelow(900000) + 100000}-{secrets.randbelow(10)}"
    acc = (
        db.table("accounts")
        .insert(
            {
                "user_id": str(auth_res.user.id),
                "account_number": acc_num,
                "full_name": data.full_name,
                "document_cpf": data.document_cpf,
                "balance": "0.00",
                "daily_limit": "10000.00",
                "pin_hash": hash_pin(data.pin),
                "status": "ACTIVE",
            }
        )
        .execute()
        .data[0]
    )
    audit(db, "ACCOUNT_CREATED", acc["id"], {"account_number": acc_num})
    return {"access_token": auth_res.session.access_token, "account": acc}


@app.post("/api/v1/auth/login", tags=["Auth"])
@limiter.limit("15/minute")
def login(request: Request, data: LoginInput, db: Any = Depends(get_db)):
    try:
        auth_res = db.auth.sign_in_with_password({"email": data.email, "password": data.password})
    except Exception as exc:
        raise HTTPException(401, "E-mail ou senha inválidos.") from exc

    acc = get_my_account(db, str(auth_res.user.id))
    audit(db, "LOGIN", acc["id"])
    return {"access_token": auth_res.session.access_token, "account": acc}


@app.get("/api/v1/auth/me", tags=["Auth"])
def me(user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    acc = get_my_account(db, user["user_id"])
    return {k: v for k, v in acc.items() if k != "pin_hash"}


# =============================================================================
# 2. TRANSAÇÕES: DEPÓSITO, PIX E EXTRATO (/api/v1/transactions)
# =============================================================================
@app.post("/api/v1/transactions/deposit", status_code=201, tags=["Transações"])
def deposit(data: DepositInput, user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    acc = get_my_account(db, user["user_id"])
    amount = round_money(data.amount)

    res = db.rpc(
        "execute_atomic_balance_change",
        {
            "p_account_id": acc["id"],
            "p_delta": str(amount),
            "p_tx_type": "DEPOSIT",
            "p_idempotency_key": data.idempotency_key,
            "p_description": data.description,
        },
    ).execute().data

    audit(db, "DEPOSIT", acc["id"], {"amount": str(amount)})
    return res


@app.post("/api/v1/transactions/transfer", status_code=201, tags=["Transações"])
@limiter.limit("15/minute")
def transfer(
    request: Request,
    data: TransferInput,
    user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
):
    sender = get_my_account(db, user["user_id"])
    verify_account_pin(db, sender, data.pin)

    rec_res = db.table("accounts").select("*").eq("account_number", data.receiver_account_number).execute()
    if not rec_res.data:
        raise HTTPException(404, "Conta de destino não encontrada.")
    receiver = rec_res.data[0]

    if receiver["id"] == sender["id"]:
        raise HTTPException(400, "Não é possível transferir para a própria conta.")

    amount = round_money(data.amount)
    if amount > Decimal(str(sender.get("daily_limit", "10000.00"))):
        raise HTTPException(422, "Valor acima do limite diário da conta.")

    try:
        res = db.rpc(
            "execute_atomic_transfer",
            {
                "p_sender_id": sender["id"],
                "p_receiver_id": receiver["id"],
                "p_amount": str(amount),
                "p_idempotency_key": data.idempotency_key,
                "p_description": data.description,
            },
        ).execute().data
    except Exception as exc:
        if "INSUFFICIENT_FUNDS" in str(exc):
            raise HTTPException(422, "Saldo insuficiente.") from exc
        raise HTTPException(400, "Falha na transferência.") from exc

    audit(db, "PIX_TRANSFER", sender["id"], {"to": receiver["account_number"], "amount": str(amount)})
    return res


@app.get("/api/v1/transactions/statement", tags=["Transações"])
def statement(user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    acc = get_my_account(db, user["user_id"])
    sent = db.table("transactions").select("*").eq("sender_account_id", acc["id"]).execute().data or []
    rec = db.table("transactions").select("*").eq("receiver_account_id", acc["id"]).execute().data or []
    all_tx = sorted({tx["id"]: tx for tx in (sent + rec)}.values(), key=lambda x: x["created_at"], reverse=True)
    return {"account_id": acc["id"], "current_balance": acc["balance"], "transactions": all_tx}


# =============================================================================
# 3. INVESTIMENTOS (/api/v1/products)
# =============================================================================
@app.get("/api/v1/products", tags=["Investimentos"])
def list_products(db: Any = Depends(get_db)):
    return db.table("financial_products").select("*").eq("active", True).execute().data


@app.post("/api/v1/products/invest", status_code=201, tags=["Investimentos"])
def invest(data: InvestInput, user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    acc = get_my_account(db, user["user_id"])
    verify_account_pin(db, acc, data.pin)

    prod_res = db.table("financial_products").select("*").eq("code", data.product_code).execute()
    if not prod_res.data:
        raise HTTPException(404, "Produto não encontrado.")
    prod = prod_res.data[0]
    amount = round_money(data.amount)

    if amount < Decimal(str(prod["min_investment"])):
        raise HTTPException(422, f"Aporte mínimo é R$ {prod['min_investment']}.")

    try:
        db.rpc(
            "execute_atomic_balance_change",
            {
                "p_account_id": acc["id"],
                "p_delta": str(-amount),
                "p_tx_type": "INVESTMENT_APPLY",
                "p_idempotency_key": data.idempotency_key,
                "p_description": f"Aplicação em {prod['name']}",
            },
        ).execute()
    except Exception as exc:
        raise HTTPException(422, "Saldo insuficiente para investir.") from exc

    inv = (
        db.table("account_investments")
        .insert({"account_id": acc["id"], "product_code": prod["code"], "principal_amount": str(amount), "status": "ACTIVE"})
        .execute()
        .data[0]
    )
    audit(db, "INVEST_APPLY", acc["id"], {"product": prod["code"], "amount": str(amount)})
    return inv


@app.post("/api/v1/products/redeem", tags=["Investimentos"])
def redeem(data: RedeemInput, user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    acc = get_my_account(db, user["user_id"])
    verify_account_pin(db, acc, data.pin)

    inv_res = db.table("account_investments").select("*").eq("id", data.investment_id).eq("account_id", acc["id"]).execute()
    if not inv_res.data or inv_res.data[0]["status"] != "ACTIVE":
        raise HTTPException(404, "Investimento ativo não encontrado.")
    inv = inv_res.data[0]

    # Simula rendimento líquido de 0.8% no resgate usando Decimal estrito
    principal = Decimal(str(inv["principal_amount"]))
    net_amount = round_money(principal * Decimal("1.008"))

    db.table("account_investments").update({"status": "REDEEMED"}).eq("id", inv["id"]).execute()
    res = db.rpc(
        "execute_atomic_balance_change",
        {
            "p_account_id": acc["id"],
            "p_delta": str(net_amount),
            "p_tx_type": "INVESTMENT_REDEEM",
            "p_idempotency_key": data.idempotency_key,
            "p_description": f"Resgate {inv['product_code']}",
        },
    ).execute().data
    return res


# =============================================================================
# 4. EMPRÉSTIMOS TABELA PRICE (/api/v1/loans)
# =============================================================================
def calc_price_table(principal: Decimal, installments: int) -> Dict[str, Any]:
    """Fórmula da Tabela Price com Decimal: PMT = PV * [i*(1+i)^n] / [(1+i)^n - 1]"""
    rate = Decimal("0.025")  # 2.5% a.m.
    factor = (Decimal("1") + rate) ** installments
    pmt = round_money(principal * (rate * factor) / (factor - Decimal("1")))
    total = round_money(pmt * Decimal(installments))
    return {
        "principal_amount": str(round_money(principal)),
        "installments_count": installments,
        "monthly_interest_rate": "0.0250",
        "installment_amount": str(pmt),
        "total_payable": str(total),
    }


@app.post("/api/v1/loans/simulate", tags=["Empréstimos"])
def simulate_loan(data: LoanSimulateInput):
    return calc_price_table(data.principal_amount, data.installments_count)


@app.post("/api/v1/loans/contract", status_code=201, tags=["Empréstimos"])
def contract_loan(data: LoanContractInput, user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    acc = get_my_account(db, user["user_id"])
    verify_account_pin(db, acc, data.pin)

    if data.principal_amount > Decimal("25000.00"):
        raise HTTPException(422, "Limite máximo pré-aprovado é de R$ 25.000,00.")

    sim = calc_price_table(data.principal_amount, data.installments_count)
    db.rpc(
        "execute_atomic_balance_change",
        {
            "p_account_id": acc["id"],
            "p_delta": sim["principal_amount"],
            "p_tx_type": "LOAN_DISBURSEMENT",
            "p_idempotency_key": data.idempotency_key,
            "p_description": f"Empréstimo {data.installments_count}x",
        },
    ).execute()

    loan = (
        db.table("loans")
        .insert(
            {
                "account_id": acc["id"],
                "principal_amount": sim["principal_amount"],
                "installments_count": sim["installments_count"],
                "installment_amount": sim["installment_amount"],
                "total_payable": sim["total_payable"],
                "outstanding_balance": sim["total_payable"],
                "paid_installments": 0,
                "status": "ACTIVE",
            }
        )
        .execute()
        .data[0]
    )
    audit(db, "LOAN_CONTRACTED", acc["id"], {"loan_id": loan["id"], "amount": sim["principal_amount"]})
    return loan


@app.post("/api/v1/loans/{loan_id}/pay", tags=["Empréstimos"])
def pay_loan(loan_id: str, data: LoanPayInput, user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    acc = get_my_account(db, user["user_id"])
    verify_account_pin(db, acc, data.pin)

    res = db.table("loans").select("*").eq("id", loan_id).eq("account_id", acc["id"]).execute()
    if not res.data or res.data[0]["status"] != "ACTIVE":
        raise HTTPException(404, "Empréstimo ativo não encontrado.")
    loan = res.data[0]

    amt = min(Decimal(str(loan["outstanding_balance"])), Decimal(str(loan["installment_amount"])))
    try:
        db.rpc(
            "execute_atomic_balance_change",
            {
                "p_account_id": acc["id"],
                "p_delta": str(-amt),
                "p_tx_type": "LOAN_PAYMENT",
                "p_idempotency_key": data.idempotency_key,
                "p_description": f"Parcela Empréstimo {loan_id[:8]}",
            },
        ).execute()
    except Exception as exc:
        raise HTTPException(422, "Saldo insuficiente para pagar a parcela.") from exc

    new_bal = round_money(Decimal(str(loan["outstanding_balance"])) - amt)
    new_paid = int(loan["paid_installments"]) + 1
    new_status = "PAID_OFF" if new_bal <= Decimal("0.00") else "ACTIVE"

    return (
        db.table("loans")
        .update({"outstanding_balance": str(new_bal), "paid_installments": new_paid, "status": new_status})
        .eq("id", loan_id)
        .execute()
        .data[0]
    )


@app.get("/api/v1/loans", tags=["Empréstimos"])
def list_loans(user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    acc = get_my_account(db, user["user_id"])
    return db.table("loans").select("*").eq("account_id", acc["id"]).execute().data


@app.get("/health")
def health():
    return {"status": "healthy"}
