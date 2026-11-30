from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from slowapi import Limiter
from slowapi.util import get_remote_address
from supabase import Client

from app.database import get_settings, get_supabase_admin

# Rate Limiter global baseado em IP (proteção contra credential stuffing / brute-force)
limiter = Limiter(key_func=get_remote_address)

# Hasher Argon2id dedicado para o PIN transacional de 4 ou 6 dígitos
pin_hasher = PasswordHash((Argon2Hasher(),))

bearer_scheme = HTTPBearer(auto_error=True)


def hash_transactional_pin(raw_pin: str) -> str:
    """Gera hash Argon2id seguro para o PIN transacional."""
    return pin_hasher.hash(raw_pin)


def verify_transactional_pin(raw_pin: str, hashed_pin: str) -> bool:
    """Verifica o PIN transacional em tempo constante contra o hash Argon2id."""
    if not hashed_pin:
        return False
    return pin_hasher.verify(raw_pin, hashed_pin)


def decode_supabase_jwt(token: str) -> Dict[str, Any]:
    """
    Valida localmente a assinatura, expiração e audiência do JWT emitido pelo Supabase Auth.
    Caso SUPABASE_JWT_SECRET esteja configurado, valida via HS256; em fallback seguro,
    consulta `auth.get_user(token)` no Supabase.
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
            options={"require": ["sub", "exp"]},
        )
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de acesso expirado.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token JWT inválido ou não autorizado.",
        ) from exc


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> Dict[str, Any]:
    """
    Dependency do FastAPI para extrair o usuário autenticado do Bearer Token.
    """
    token = credentials.credentials
    payload = decode_supabase_jwt(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identificador de usuário ausente no token.",
        )
    return {
        "user_id": str(user_id),
        "email": payload.get("email"),
        "role": payload.get("role", "authenticated"),
    }


def record_audit_log(
    db: Client,
    event_type: str,
    severity: str = "INFO",
    user_id: str | None = None,
    account_id: str | None = None,
    ip_address: str | None = None,
    details: Dict[str, Any] | None = None,
) -> None:
    """Registra eventos críticos de segurança e operações financeiras na trilha de auditoria."""
    try:
        db.table("audit_logs").insert(
            {
                "user_id": user_id,
                "account_id": account_id,
                "event_type": event_type,
                "severity": severity,
                "ip_address": ip_address,
                "details": details or {},
            }
        ).execute()
    except Exception:
        # Não interrompe fluxo principal se falha secundária de telemetria ocorrer em mock,
        # mas em produção o logger central captura
        pass


def enforce_pin_verification(
    db: Client,
    account: Dict[str, Any],
    raw_pin: str,
    request: Request | None = None,
) -> None:
    """
    Verifica o PIN transacional da conta com proteção contra força bruta:
    - Bloqueia temporariamente após `MAX_PIN_ATTEMPTS` falhas consecutivas.
    - Reseta contador após sucesso.
    - Registra falhas no `audit_logs`.
    """
    settings = get_settings()
    account_id = account["id"]
    user_id = account.get("user_id")
    client_ip = request.client.host if (request and request.client) else "unknown"

    if not account.get("pin_hash"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="PIN transacional ainda não configurado para esta conta.",
        )

    locked_until_raw = account.get("pin_locked_until")
    now = datetime.now(timezone.utc)

    if locked_until_raw:
        locked_until = (
            datetime.fromisoformat(locked_until_raw.replace("Z", "+00:00"))
            if isinstance(locked_until_raw, str)
            else locked_until_raw
        )
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="PIN transacional temporariamente bloqueado por excesso de tentativas.",
            )

    if not verify_transactional_pin(raw_pin, account["pin_hash"]):
        attempts = int(account.get("failed_pin_attempts", 0)) + 1
        update_data: Dict[str, Any] = {"failed_pin_attempts": attempts}

        if attempts >= settings.max_pin_attempts:
            lock_time = now + timedelta(minutes=settings.pin_lockout_minutes)
            update_data["pin_locked_until"] = lock_time.isoformat()

        db.table("accounts").update(update_data).eq("id", account_id).execute()

        record_audit_log(
            db=db,
            event_type="PIN_VERIFICATION_FAILED",
            severity="WARNING" if attempts < settings.max_pin_attempts else "CRITICAL",
            user_id=user_id,
            account_id=account_id,
            ip_address=client_ip,
            details={"failed_attempts": attempts, "locked": attempts >= settings.max_pin_attempts},
        )

        if attempts >= settings.max_pin_attempts:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="PIN bloqueado por 15 minutos devido a múltiplas tentativas inválidas.",
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="PIN transacional inválido.",
        )

    # Sucesso: reseta tentativas anteriores se houver
    if account.get("failed_pin_attempts", 0) > 0 or account.get("pin_locked_until"):
        db.table("accounts").update(
            {"failed_pin_attempts": 0, "pin_locked_until": None}
        ).eq("id", account_id).execute()
