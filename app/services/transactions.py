from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict

from fastapi import HTTPException, Request, status
from supabase import Client

from app.database import get_settings
from app.schemas import DepositRequest, TransferRequest, quantize_money
from app.security import enforce_pin_verification, record_audit_log


def get_account_by_user_id(db: Client, user_id: str) -> Dict[str, Any]:
    """Busca a conta bancária vinculada ao user_id autenticado."""
    resp = db.table("accounts").select("*").eq("user_id", user_id).execute()
    if not resp.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conta bancária não encontrada para o usuário autenticado.",
        )
    account = resp.data[0]
    if account.get("status") != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"A conta está com status '{account.get('status')}' e não pode operar.",
        )
    return account


def is_nighttime_window(now_utc: datetime | None = None) -> bool:
    """
    Verifica janela noturna de segurança (20h às 06h no horário de Brasília / UTC-3).
    """
    now = now_utc or datetime.now(timezone.utc)
    brt_hour = (now.hour - 3) % 24
    return brt_hour >= 20 or brt_hour < 6


def validate_transfer_limits(
    db: Client,
    account: Dict[str, Any],
    amount: Decimal,
    now_utc: datetime | None = None,
) -> None:
    """
    Aplica regras antifraude e limites regulatórios (BACEN PIX):
    1. Limite noturno reduzido (20h-06h BRT).
    2. Limite diário acumulado por conta.
    """
    settings = get_settings()
    night_limit = quantize_money(Decimal(settings.nighttime_transfer_limit))
    account_daily_limit = quantize_money(
        Decimal(str(account.get("daily_transfer_limit", settings.daily_transfer_limit)))
    )

    if is_nighttime_window(now_utc) and amount > night_limit:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Limite noturno excedido. O limite entre 20h e 06h é de R$ {night_limit}.",
        )

    # Calcula total já transferido no dia corrente (UTC)
    now = now_utc or datetime.now(timezone.utc)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()

    tx_resp = (
        db.table("transactions")
        .select("amount")
        .eq("sender_account_id", account["id"])
        .eq("transaction_type", "TRANSFER")
        .eq("status", "COMPLETED")
        .gte("created_at", start_of_day)
        .execute()
    )

    transferred_today = sum(
        (Decimal(str(row["amount"])) for row in (tx_resp.data or [])),
        Decimal("0.00"),
    )

    if quantize_money(transferred_today + amount) > account_daily_limit:
        remaining = max(Decimal("0.00"), account_daily_limit - transferred_today)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Limite diário de transferência excedido. "
                f"Disponível hoje: R$ {quantize_money(remaining)}."
            ),
        )


def process_deposit(
    db: Client,
    user_id: str,
    payload: DepositRequest,
    request: Request | None = None,
) -> Dict[str, Any]:
    """Executa depósito atômico via RPC `execute_atomic_balance_change`."""
    account = get_account_by_user_id(db, user_id)
    amount = quantize_money(payload.amount)

    try:
        rpc_resp = db.rpc(
            "execute_atomic_balance_change",
            {
                "p_account_id": account["id"],
                "p_delta": str(amount),
                "p_transaction_type": "DEPOSIT",
                "p_idempotency_key": payload.idempotency_key,
                "p_description": payload.description,
                "p_metadata": {"channel": "API_PIX_IN"},
            },
        ).execute()
    except Exception as exc:
        raise _translate_db_exception(exc) from exc

    result = rpc_resp.data
    record_audit_log(
        db=db,
        event_type="DEPOSIT_COMPLETED",
        severity="INFO",
        user_id=user_id,
        account_id=account["id"],
        ip_address=request.client.host if (request and request.client) else None,
        details={
            "amount": str(amount),
            "idempotency_key": payload.idempotency_key,
            "transaction_id": result.get("transaction_id"),
        },
    )

    return {
        "transaction_id": result["transaction_id"],
        "idempotency_key": result["idempotency_key"],
        "transaction_type": "DEPOSIT",
        "amount": quantize_money(Decimal(str(result["amount"]))),
        "new_balance": quantize_money(Decimal(str(result["new_balance"]))),
        "status": result["status"],
        "idempotent_replay": bool(result.get("idempotent_replay", False)),
        "description": payload.description,
        "created_at": result.get("created_at") or datetime.now(timezone.utc).isoformat(),
    }


def process_transfer(
    db: Client,
    user_id: str,
    payload: TransferRequest,
    request: Request | None = None,
    now_utc: datetime | None = None,
) -> Dict[str, Any]:
    """
    Executa transferência PIX/TED entre contas:
    1. Valida conta de origem e PIN transacional (Argon2id + brute-force lockout).
    2. Valida existência e status da conta de destino.
    3. Valida limites diário e noturno.
    4. Executa transferência atômica via RPC PostgreSQL com `SELECT ... FOR UPDATE`.
    """
    sender_account = get_account_by_user_id(db, user_id)

    # 1. Validação do PIN Transacional
    enforce_pin_verification(db, sender_account, payload.transactional_pin, request)

    # 2. Busca conta de destino pelo número da conta
    receiver_resp = (
        db.table("accounts")
        .select("id, account_number, status")
        .eq("account_number", payload.receiver_account_number)
        .execute()
    )
    if not receiver_resp.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conta de destino não encontrada.",
        )
    receiver_account = receiver_resp.data[0]

    if receiver_account["id"] == sender_account["id"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não é permitido transferir para a própria conta.",
        )

    if receiver_account.get("status") != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A conta de destino não está apta a receber transferências.",
        )

    amount = quantize_money(payload.amount)

    # 3. Verificação prévia de limites regulatórios (diário e noturno)
    validate_transfer_limits(db, sender_account, amount, now_utc=now_utc)

    # 4. Execução atômica no PostgreSQL via RPC
    try:
        rpc_resp = db.rpc(
            "execute_atomic_transfer",
            {
                "p_sender_account_id": sender_account["id"],
                "p_receiver_account_id": receiver_account["id"],
                "p_amount": str(amount),
                "p_idempotency_key": payload.idempotency_key,
                "p_description": payload.description,
            },
        ).execute()
    except Exception as exc:
        raise _translate_db_exception(exc) from exc

    result = rpc_resp.data

    record_audit_log(
        db=db,
        event_type="TRANSFER_COMPLETED",
        severity="INFO",
        user_id=user_id,
        account_id=sender_account["id"],
        ip_address=request.client.host if (request and request.client) else None,
        details={
            "receiver_account_id": receiver_account["id"],
            "amount": str(amount),
            "idempotency_key": payload.idempotency_key,
            "transaction_id": result.get("transaction_id"),
            "idempotent_replay": result.get("idempotent_replay", False),
        },
    )

    return {
        "transaction_id": result["transaction_id"],
        "idempotency_key": result["idempotency_key"],
        "transaction_type": "TRANSFER",
        "amount": quantize_money(Decimal(str(result["amount"]))),
        "new_balance": quantize_money(Decimal(str(result["sender_new_balance"]))),
        "status": result["status"],
        "idempotent_replay": bool(result.get("idempotent_replay", False)),
        "description": payload.description,
        "created_at": result.get("created_at") or datetime.now(timezone.utc).isoformat(),
    }


def get_account_statement(db: Client, user_id: str, limit: int = 50) -> Dict[str, Any]:
    """Retorna saldo atual e extrato consolidado (entradas e saídas) da conta autenticada."""
    account = get_account_by_user_id(db, user_id)
    acc_id = account["id"]

    sent_resp = (
        db.table("transactions")
        .select("*")
        .eq("sender_account_id", acc_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    rec_resp = (
        db.table("transactions")
        .select("*")
        .eq("receiver_account_id", acc_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )

    merged_by_id: Dict[str, Dict[str, Any]] = {}
    for row in (sent_resp.data or []) + (rec_resp.data or []):
        row_copy = dict(row)
        row_copy["amount"] = quantize_money(Decimal(str(row_copy["amount"])))
        merged_by_id[str(row_copy["id"])] = row_copy

    sorted_txs = sorted(
        merged_by_id.values(),
        key=lambda x: str(x.get("created_at", "")),
        reverse=True,
    )[:limit]

    return {
        "account_id": acc_id,
        "current_balance": quantize_money(Decimal(str(account["balance"]))),
        "transactions": sorted_txs,
    }


def _translate_db_exception(exc: Exception) -> HTTPException:
    """Converte erros de constraints/RAISE EXCEPTION do PostgreSQL em respostas HTTP seguras."""
    msg = str(exc)
    if "INSUFFICIENT_FUNDS" in msg:
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Saldo insuficiente para concluir a operação.",
        )
    if "SELF_TRANSFER_NOT_ALLOWED" in msg:
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Transferência para a mesma conta não é permitida.",
        )
    if "NOT_FOUND" in msg:
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conta informada não foi encontrada.",
        )
    if "INACTIVE" in msg:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Uma das contas envolvidas está inativa ou bloqueada.",
        )
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Erro interno ao processar transação financeira.",
    )
