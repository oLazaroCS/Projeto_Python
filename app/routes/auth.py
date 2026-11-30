import secrets
from decimal import Decimal
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from supabase import Client

from app.database import get_settings, get_supabase_admin
from app.schemas import (
    AccountResponse,
    AuthTokenResponse,
    LoginRequest,
    RegisterAccountRequest,
    UpdatePinRequest,
    quantize_money,
)
from app.security import (
    enforce_pin_verification,
    get_current_user,
    hash_transactional_pin,
    limiter,
    record_audit_log,
)
from app.services.transactions import get_account_by_user_id

router = APIRouter(prefix="/api/v1/auth", tags=["Autenticação & Conta"])


def _generate_account_number() -> str:
    """Gera número de conta bancária único com dígito verificador simples."""
    digits = "".join(str(secrets.randbelow(10)) for _ in range(7))
    check_digit = sum(int(d) for d in digits) % 10
    return f"{digits}-{check_digit}"


def _serialize_account(acc: Dict[str, Any]) -> AccountResponse:
    return AccountResponse(
        id=acc["id"],
        user_id=acc["user_id"],
        account_number=acc["account_number"],
        full_name=acc["full_name"],
        document_cpf=acc["document_cpf"],
        balance=quantize_money(Decimal(str(acc.get("balance", "0.00")))),
        daily_transfer_limit=quantize_money(
            Decimal(str(acc.get("daily_transfer_limit", "10000.00")))
        ),
        status=acc.get("status", "ACTIVE"),
        has_pin_configured=bool(acc.get("pin_hash")),
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Abre uma nova conta bancária e cadastra o PIN transacional Argon2id",
)
@limiter.limit("5/minute")
def register_account(
    request: Request,
    payload: RegisterAccountRequest,
    db: Client = Depends(get_supabase_admin),
) -> AuthTokenResponse:
    # 1. Verifica unicidade de CPF antes de criar usuário no Auth
    existing_cpf = (
        db.table("accounts")
        .select("id")
        .eq("document_cpf", payload.document_cpf)
        .execute()
    )
    if existing_cpf.data:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma conta cadastrada para o documento informado.",
        )

    # 2. Cria usuário no Supabase Auth e obtém sessão
    try:
        auth_resp = db.auth.sign_up(
            {"email": payload.email, "password": payload.password}
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não foi possível concluir o cadastro de credenciais.",
        ) from exc

    user_obj = getattr(auth_resp, "user", None)
    session_obj = getattr(auth_resp, "session", None)
    if not user_obj or not getattr(user_obj, "id", None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Falha ao provisionar identidade no provedor de autenticação.",
        )

    user_id = str(user_obj.id)
    settings = get_settings()
    pin_hash = hash_transactional_pin(payload.transactional_pin)

    # 3. Cria conta bancária com saldo inicial 0.00 e hash Argon2id do PIN
    acc_resp = (
        db.table("accounts")
        .insert(
            {
                "user_id": user_id,
                "account_number": _generate_account_number(),
                "full_name": payload.full_name,
                "document_cpf": payload.document_cpf,
                "balance": "0.00",
                "daily_transfer_limit": settings.daily_transfer_limit,
                "pin_hash": pin_hash,
                "status": "ACTIVE",
            }
        )
        .execute()
    )
    account = acc_resp.data[0]

    record_audit_log(
        db=db,
        event_type="ACCOUNT_REGISTERED",
        severity="INFO",
        user_id=user_id,
        account_id=account["id"],
        ip_address=request.client.host if request.client else None,
        details={"account_number": account["account_number"]},
    )

    access_token = getattr(session_obj, "access_token", "") if session_obj else ""
    return AuthTokenResponse(
        access_token=access_token,
        account=_serialize_account(account),
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    summary="Autentica no Supabase Auth e retorna JWT + dados da conta",
)
@limiter.limit("10/minute")
def login(
    request: Request,
    payload: LoginRequest,
    db: Client = Depends(get_supabase_admin),
) -> AuthTokenResponse:
    try:
        auth_resp = db.auth.sign_in_with_password(
            {"email": payload.email, "password": payload.password}
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas.",
        ) from exc

    user_obj = getattr(auth_resp, "user", None)
    session_obj = getattr(auth_resp, "session", None)
    if not user_obj or not session_obj:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas.",
        )

    user_id = str(user_obj.id)
    account = get_account_by_user_id(db, user_id)

    record_audit_log(
        db=db,
        event_type="USER_LOGIN_SUCCESS",
        severity="INFO",
        user_id=user_id,
        account_id=account["id"],
        ip_address=request.client.host if request.client else None,
    )

    return AuthTokenResponse(
        access_token=str(session_obj.access_token),
        account=_serialize_account(account),
    )


@router.get(
    "/me",
    response_model=AccountResponse,
    summary="Retorna dados e saldo da conta bancária autenticada",
)
@limiter.limit("60/minute")
def get_my_account(
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> AccountResponse:
    account = get_account_by_user_id(db, current_user["user_id"])
    return _serialize_account(account)


@router.put(
    "/pin",
    response_model=AccountResponse,
    summary="Altera ou rotaciona o PIN transacional (exige PIN atual se já configurado)",
)
@limiter.limit("5/minute")
def update_transactional_pin(
    request: Request,
    payload: UpdatePinRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> AccountResponse:
    account = get_account_by_user_id(db, current_user["user_id"])

    if account.get("pin_hash"):
        if not payload.current_pin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O PIN atual é obrigatório para alteração.",
            )
        enforce_pin_verification(db, account, payload.current_pin, request)

    new_hash = hash_transactional_pin(payload.new_pin)
    updated_resp = (
        db.table("accounts")
        .update(
            {
                "pin_hash": new_hash,
                "failed_pin_attempts": 0,
                "pin_locked_until": None,
            }
        )
        .eq("id", account["id"])
        .execute()
    )
    updated_account = updated_resp.data[0]

    record_audit_log(
        db=db,
        event_type="PIN_ROTATED",
        severity="WARNING",
        user_id=current_user["user_id"],
        account_id=account["id"],
        ip_address=request.client.host if request.client else None,
    )

    return _serialize_account(updated_account)
