from typing import Any, Dict

from fastapi import APIRouter, Depends, Query, Request, status
from supabase import Client

from app.database import get_supabase_admin
from app.schemas import (
    DepositRequest,
    StatementResponse,
    TransactionResponse,
    TransferRequest,
)
from app.security import get_current_user, limiter
from app.services.transactions import (
    get_account_statement,
    process_deposit,
    process_transfer,
)

router = APIRouter(prefix="/api/v1/transactions", tags=["Transações & PIX"])


@router.post(
    "/deposit",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Realiza depósito idempotente na conta autenticada",
)
@limiter.limit("20/minute")
def deposit_endpoint(
    request: Request,
    payload: DepositRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> TransactionResponse:
    result = process_deposit(db, current_user["user_id"], payload, request)
    return TransactionResponse(**result)


@router.post(
    "/transfer",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Realiza transferência PIX/TED atômica (exige PIN Argon2id e chave de idempotência)",
)
@limiter.limit("10/minute")
def transfer_endpoint(
    request: Request,
    payload: TransferRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> TransactionResponse:
    result = process_transfer(db, current_user["user_id"], payload, request)
    return TransactionResponse(**result)


@router.get(
    "/statement",
    response_model=StatementResponse,
    summary="Consulta saldo atual e extrato detalhado da conta autenticada",
)
@limiter.limit("60/minute")
def statement_endpoint(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> StatementResponse:
    result = get_account_statement(db, current_user["user_id"], limit=limit)
    return StatementResponse(**result)
