from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List

from fastapi import HTTPException, Request, status
from supabase import Client

from app.schemas import ApplyInvestmentRequest, RedeemInvestmentRequest, quantize_money
from app.security import enforce_pin_verification, record_audit_log
from app.services.transactions import _translate_db_exception, get_account_by_user_id

# Tabela regressiva de IR Renda Fixa Brasil (até 180 dias: 22.5%)
DEFAULT_INCOME_TAX_RATE = Decimal("0.2250")
DAYS_IN_YEAR = Decimal("365")


def calculate_investment_projection(
    principal: Decimal,
    annual_rate: Decimal,
    days_elapsed: int,
    tax_exempt: bool = False,
) -> Dict[str, Decimal]:
    """
    Calcula rendimento proporcional em Decimal estrito (juros compostos diários base 365)
    e retenção de IR na fonte (exceto LCI/LCA isentas).
    """
    effective_days = max(days_elapsed, 1)
    daily_rate = annual_rate / DAYS_IN_YEAR
    gross_yield = principal * daily_rate * Decimal(effective_days)
    gross_total = quantize_money(principal + gross_yield)

    actual_profit = max(Decimal("0.00"), gross_total - principal)
    tax_amount = (
        Decimal("0.00")
        if tax_exempt
        else quantize_money(actual_profit * DEFAULT_INCOME_TAX_RATE)
    )
    net_total = quantize_money(gross_total - tax_amount)

    return {
        "gross_value": gross_total,
        "tax_amount": tax_amount,
        "net_value": net_total,
    }


def list_active_products(db: Client) -> List[Dict[str, Any]]:
    resp = (
        db.table("financial_products")
        .select("*")
        .eq("active", True)
        .order("min_investment", desc=False)
        .execute()
    )
    products = []
    for item in resp.data or []:
        p = dict(item)
        p["annual_yield_rate"] = Decimal(str(p["annual_yield_rate"])).quantize(Decimal("0.0001"))
        p["min_investment"] = quantize_money(Decimal(str(p["min_investment"])))
        products.append(p)
    return products


def apply_in_product(
    db: Client,
    user_id: str,
    payload: ApplyInvestmentRequest,
    request: Request | None = None,
) -> Dict[str, Any]:
    """
    Aplica saldo em um produto financeiro (CDB, Caixinha, LCI):
    1. Verifica PIN transacional.
    2. Valida valor mínimo do produto.
    3. Debita saldo atomicamente via RPC `execute_atomic_balance_change`.
    4. Registra posição em `account_investments`.
    """
    account = get_account_by_user_id(db, user_id)
    enforce_pin_verification(db, account, payload.transactional_pin, request)

    prod_resp = (
        db.table("financial_products")
        .select("*")
        .eq("code", payload.product_code)
        .eq("active", True)
        .execute()
    )
    if not prod_resp.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Produto financeiro '{payload.product_code}' não encontrado ou inativo.",
        )
    product = prod_resp.data[0]
    amount = quantize_money(payload.amount)
    min_inv = quantize_money(Decimal(str(product["min_investment"])))

    if amount < min_inv:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"O aporte mínimo para '{product['name']}' é de R$ {min_inv}.",
        )

    # Debita da conta corrente atomicamente
    try:
        db.rpc(
            "execute_atomic_balance_change",
            {
                "p_account_id": account["id"],
                "p_delta": str(-amount),
                "p_transaction_type": "INVESTMENT_APPLY",
                "p_idempotency_key": payload.idempotency_key,
                "p_description": f"Aplicação em {product['name']}",
                "p_metadata": {"product_code": product["code"]},
            },
        ).execute()
    except Exception as exc:
        raise _translate_db_exception(exc) from exc

    inv_resp = (
        db.table("account_investments")
        .insert(
            {
                "account_id": account["id"],
                "product_id": product["id"],
                "principal_amount": str(amount),
                "status": "ACTIVE",
            }
        )
        .execute()
    )
    created_inv = inv_resp.data[0]
    annual_rate = Decimal(str(product["annual_yield_rate"]))
    tax_exempt = "ISENT" in product["code"].upper() or "LCI" in product["code"].upper()
    proj = calculate_investment_projection(amount, annual_rate, days_elapsed=30, tax_exempt=tax_exempt)

    record_audit_log(
        db=db,
        event_type="INVESTMENT_APPLIED",
        severity="INFO",
        user_id=user_id,
        account_id=account["id"],
        ip_address=request.client.host if (request and request.client) else None,
        details={
            "investment_id": created_inv["id"],
            "product_code": product["code"],
            "amount": str(amount),
        },
    )

    return {
        "investment_id": created_inv["id"],
        "account_id": account["id"],
        "product_code": product["code"],
        "product_name": product["name"],
        "principal_amount": amount,
        "gross_projected_value": proj["gross_value"],
        "net_projected_value": proj["net_value"],
        "status": created_inv["status"],
        "created_at": created_inv.get("created_at") or datetime.now(timezone.utc).isoformat(),
    }


def redeem_investment(
    db: Client,
    user_id: str,
    payload: RedeemInvestmentRequest,
    request: Request | None = None,
) -> Dict[str, Any]:
    """
    Resgata um investimento ativo:
    1. Valida titularidade e PIN transacional.
    2. Verifica liquidez do produto.
    3. Calcula rendimento líquido e credita atomicamente na conta do cliente.
    """
    account = get_account_by_user_id(db, user_id)
    enforce_pin_verification(db, account, payload.transactional_pin, request)

    inv_resp = (
        db.table("account_investments")
        .select("*")
        .eq("id", str(payload.investment_id))
        .eq("account_id", account["id"])
        .execute()
    )
    if not inv_resp.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Posição de investimento não encontrada para esta conta.",
        )
    investment = inv_resp.data[0]
    if investment["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Este investimento já foi resgatado.",
        )

    prod_resp = (
        db.table("financial_products")
        .select("*")
        .eq("id", investment["product_id"])
        .execute()
    )
    product = prod_resp.data[0]

    if product.get("liquidity") != "DAILY":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Este produto possui liquidez '{product.get('liquidity')}' e não permite resgate antecipado.",
        )

    principal = quantize_money(Decimal(str(investment["principal_amount"])))
    annual_rate = Decimal(str(product["annual_yield_rate"]))

    created_raw = investment.get("created_at")
    days_elapsed = 1
    if isinstance(created_raw, str):
        created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
        days_elapsed = max(1, (datetime.now(timezone.utc) - created_dt).days)

    tax_exempt = "ISENT" in product["code"].upper() or "LCI" in product["code"].upper()
    proj = calculate_investment_projection(principal, annual_rate, days_elapsed, tax_exempt=tax_exempt)
    net_redeem = proj["net_value"]

    # Marca investimento como resgatado
    db.table("account_investments").update(
        {"status": "REDEEMED", "redeemed_at": datetime.now(timezone.utc).isoformat()}
    ).eq("id", investment["id"]).execute()

    # Credita valor líquido na conta
    try:
        rpc_resp = db.rpc(
            "execute_atomic_balance_change",
            {
                "p_account_id": account["id"],
                "p_delta": str(net_redeem),
                "p_transaction_type": "INVESTMENT_REDEEM",
                "p_idempotency_key": payload.idempotency_key,
                "p_description": f"Resgate líquido de {product['name']}",
                "p_metadata": {
                    "investment_id": investment["id"],
                    "principal": str(principal),
                    "tax_withheld": str(proj["tax_amount"]),
                },
            },
        ).execute()
    except Exception as exc:
        raise _translate_db_exception(exc) from exc

    result = rpc_resp.data

    record_audit_log(
        db=db,
        event_type="INVESTMENT_REDEEMED",
        severity="INFO",
        user_id=user_id,
        account_id=account["id"],
        ip_address=request.client.host if (request and request.client) else None,
        details={
            "investment_id": investment["id"],
            "net_redeemed": str(net_redeem),
        },
    )

    return {
        "transaction_id": result["transaction_id"],
        "idempotency_key": result["idempotency_key"],
        "transaction_type": "INVESTMENT_REDEEM",
        "amount": net_redeem,
        "new_balance": quantize_money(Decimal(str(result["new_balance"]))),
        "status": result["status"],
        "idempotent_replay": bool(result.get("idempotent_replay", False)),
        "description": f"Resgate líquido de {product['name']}",
        "created_at": result.get("created_at") or datetime.now(timezone.utc).isoformat(),
    }
