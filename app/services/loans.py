from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List
from uuid import UUID

from fastapi import HTTPException, Request, status
from supabase import Client

from app.schemas import (
    LoanContractRequest,
    LoanPayInstallmentRequest,
    LoanSimulationRequest,
    quantize_money,
)
from app.security import enforce_pin_verification, record_audit_log
from app.services.transactions import _translate_db_exception, get_account_by_user_id

# Política de Crédito: Taxa base mensal de 2.49% a.m. + IOF fixo simulado no CET
BASE_MONTHLY_INTEREST_RATE = Decimal("0.0249")
MAX_CREDIT_MULTIPLIER = Decimal("5.00")
MIN_PRE_APPROVED_LIMIT = Decimal("2000.00")
ABSOLUTE_MAX_LOAN_LIMIT = Decimal("50000.00")


def simulate_price_table_loan(
    principal: Decimal,
    installments_count: int,
    monthly_rate: Decimal = BASE_MONTHLY_INTEREST_RATE,
) -> Dict[str, Any]:
    """
    Calcula amortização pelo Sistema Francês (Tabela Price) usando estritamente `Decimal`:
    PMT = PV * [ i * (1 + i)^n ] / [ (1 + i)^n - 1 ]
    """
    pv = quantize_money(principal)
    i = monthly_rate
    n = installments_count

    factor = (Decimal("1") + i) ** n
    numerator = i * factor
    denominator = factor - Decimal("1")

    raw_pmt = pv * (numerator / denominator)
    installment_amount = quantize_money(raw_pmt)
    total_payable = quantize_money(installment_amount * Decimal(n))
    total_interest = max(Decimal("0.00"), quantize_money(total_payable - pv))

    # CET anual aproximado: (1 + i)^12 - 1 + spread IOF (0.38%)
    annual_equivalent = ((Decimal("1") + i) ** 12 - Decimal("1")) + Decimal("0.0038")
    cet_annual = annual_equivalent.quantize(Decimal("0.0001"))

    return {
        "principal_amount": pv,
        "installments_count": n,
        "monthly_interest_rate": i.quantize(Decimal("0.0001")),
        "installment_amount": installment_amount,
        "total_payable": total_payable,
        "total_interest": total_interest,
        "cet_annual_rate": cet_annual,
    }


def evaluate_credit_limit(db: Client, account: Dict[str, Any], requested_principal: Decimal) -> None:
    """
    Motor de risco de crédito:
    - Limite máximo disponível = max(R$ 2.000,00, Saldo * 5), limitado ao teto de R$ 50.000,00.
    - Subtrai saldo devedor de empréstimos ativos.
    """
    balance = quantize_money(Decimal(str(account["balance"])))
    dynamic_limit = min(
        ABSOLUTE_MAX_LOAN_LIMIT,
        max(MIN_PRE_APPROVED_LIMIT, quantize_money(balance * MAX_CREDIT_MULTIPLIER)),
    )

    active_loans_resp = (
        db.table("loans")
        .select("outstanding_balance")
        .eq("account_id", account["id"])
        .eq("status", "ACTIVE")
        .execute()
    )
    current_debt = sum(
        (Decimal(str(row["outstanding_balance"])) for row in (active_loans_resp.data or [])),
        Decimal("0.00"),
    )

    available_credit = max(Decimal("0.00"), quantize_money(dynamic_limit - current_debt))
    if requested_principal > available_credit:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Crédito recusado pela política de risco. "
                f"Limite pré-aprovado disponível: R$ {available_credit}."
            ),
        )


def simulate_loan_for_user(payload: LoanSimulationRequest) -> Dict[str, Any]:
    return simulate_price_table_loan(
        principal=payload.principal_amount,
        installments_count=payload.installments_count,
    )


def contract_loan(
    db: Client,
    user_id: str,
    payload: LoanContractRequest,
    request: Request | None = None,
) -> Dict[str, Any]:
    """
    Contratação formal de empréstimo:
    1. Verifica PIN transacional.
    2. Avalia risco de crédito e endividamento ativo.
    3. Calcula contrato pela Tabela Price em Decimal.
    4. Registra o contrato e desembolsa o valor líquido na conta do cliente via RPC atômica.
    """
    account = get_account_by_user_id(db, user_id)
    enforce_pin_verification(db, account, payload.transactional_pin, request)

    principal = quantize_money(payload.principal_amount)
    evaluate_credit_limit(db, account, principal)

    simulation = simulate_price_table_loan(principal, payload.installments_count)

    # Credita o desembolso do empréstimo na conta corrente via RPC atômica
    try:
        db.rpc(
            "execute_atomic_balance_change",
            {
                "p_account_id": account["id"],
                "p_delta": str(principal),
                "p_transaction_type": "LOAN_DISBURSEMENT",
                "p_idempotency_key": payload.idempotency_key,
                "p_description": f"Desembolso de Empréstimo Pessoal ({payload.installments_count}x)",
                "p_metadata": {
                    "installments_count": payload.installments_count,
                    "installment_amount": str(simulation["installment_amount"]),
                },
            },
        ).execute()
    except Exception as exc:
        raise _translate_db_exception(exc) from exc

    loan_resp = (
        db.table("loans")
        .insert(
            {
                "account_id": account["id"],
                "principal_amount": str(simulation["principal_amount"]),
                "monthly_interest_rate": str(simulation["monthly_interest_rate"]),
                "installments_count": simulation["installments_count"],
                "installment_amount": str(simulation["installment_amount"]),
                "total_payable": str(simulation["total_payable"]),
                "outstanding_balance": str(simulation["total_payable"]),
                "paid_installments": 0,
                "status": "ACTIVE",
            }
        )
        .execute()
    )
    loan = loan_resp.data[0]

    record_audit_log(
        db=db,
        event_type="LOAN_CONTRACTED",
        severity="INFO",
        user_id=user_id,
        account_id=account["id"],
        ip_address=request.client.host if (request and request.client) else None,
        details={
            "loan_id": loan["id"],
            "principal_amount": str(principal),
            "total_payable": str(simulation["total_payable"]),
        },
    )

    return _format_loan_record(loan)


def pay_loan_installment(
    db: Client,
    user_id: str,
    loan_id: UUID,
    payload: LoanPayInstallmentRequest,
    request: Request | None = None,
) -> Dict[str, Any]:
    """
    Amortiza 1 parcela do empréstimo ativo:
    1. Valida titularidade e PIN transacional.
    2. Debita o valor da parcela via RPC atômica.
    3. Atualiza saldo devedor (`outstanding_balance`) e liquida o contrato na última parcela.
    """
    account = get_account_by_user_id(db, user_id)
    enforce_pin_verification(db, account, payload.transactional_pin, request)

    loan_resp = (
        db.table("loans")
        .select("*")
        .eq("id", str(loan_id))
        .eq("account_id", account["id"])
        .execute()
    )
    if not loan_resp.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contrato de empréstimo não encontrado para esta conta.",
        )
    loan = loan_resp.data[0]

    if loan["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Este contrato de empréstimo já está quitado ou encerrado.",
        )

    outstanding = quantize_money(Decimal(str(loan["outstanding_balance"])))
    installment_amt = min(outstanding, quantize_money(Decimal(str(loan["installment_amount"]))))

    # Debita valor da parcela atomicamente
    try:
        db.rpc(
            "execute_atomic_balance_change",
            {
                "p_account_id": account["id"],
                "p_delta": str(-installment_amt),
                "p_transaction_type": "LOAN_PAYMENT",
                "p_idempotency_key": payload.idempotency_key,
                "p_description": f"Pagamento de parcela de empréstimo ({loan['paid_installments'] + 1}/{loan['installments_count']})",
                "p_metadata": {"loan_id": str(loan_id)},
            },
        ).execute()
    except Exception as exc:
        raise _translate_db_exception(exc) from exc

    new_paid = int(loan["paid_installments"]) + 1
    new_outstanding = max(Decimal("0.00"), quantize_money(outstanding - installment_amt))
    new_status = (
        "PAID_OFF"
        if (new_outstanding == Decimal("0.00") or new_paid >= int(loan["installments_count"]))
        else "ACTIVE"
    )
    if new_status == "PAID_OFF":
        new_outstanding = Decimal("0.00")

    updated_resp = (
        db.table("loans")
        .update(
            {
                "paid_installments": new_paid,
                "outstanding_balance": str(new_outstanding),
                "status": new_status,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        .eq("id", str(loan_id))
        .execute()
    )
    updated_loan = updated_resp.data[0]

    record_audit_log(
        db=db,
        event_type="LOAN_INSTALLMENT_PAID",
        severity="INFO",
        user_id=user_id,
        account_id=account["id"],
        ip_address=request.client.host if (request and request.client) else None,
        details={
            "loan_id": str(loan_id),
            "paid_amount": str(installment_amt),
            "remaining_balance": str(new_outstanding),
            "status": new_status,
        },
    )

    return _format_loan_record(updated_loan)


def list_user_loans(db: Client, user_id: str) -> List[Dict[str, Any]]:
    account = get_account_by_user_id(db, user_id)
    resp = (
        db.table("loans")
        .select("*")
        .eq("account_id", account["id"])
        .order("created_at", desc=True)
        .execute()
    )
    return [_format_loan_record(row) for row in (resp.data or [])]


def _format_loan_record(loan: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "loan_id": loan["id"],
        "account_id": loan["account_id"],
        "principal_amount": quantize_money(Decimal(str(loan["principal_amount"]))),
        "monthly_interest_rate": Decimal(str(loan["monthly_interest_rate"])).quantize(Decimal("0.0001")),
        "installments_count": int(loan["installments_count"]),
        "installment_amount": quantize_money(Decimal(str(loan["installment_amount"]))),
        "total_payable": quantize_money(Decimal(str(loan["total_payable"]))),
        "outstanding_balance": quantize_money(Decimal(str(loan["outstanding_balance"]))),
        "paid_installments": int(loan["paid_installments"]),
        "status": loan["status"],
        "created_at": loan.get("created_at") or datetime.now(timezone.utc).isoformat(),
    }
