import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from slowapi import Limiter
from slowapi.util import get_remote_address
from supabase import Client, create_client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "https://placeholder.supabase.co")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "placeholder-key")
JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET", "super-secret-supabase-jwt-key-32-chars-min")
MAX_PIN_ATTEMPTS = int(os.getenv("MAX_PIN_ATTEMPTS", "3"))

limiter = Limiter(key_func=get_remote_address)
pin_hasher = PasswordHash((Argon2Hasher(),))
bearer = HTTPBearer()
_db_client: Optional[Client] = None


def get_db() -> Client:
    """Conexão com Supabase usando service_role (apenas no backend)."""
    global _db_client
    if _db_client is None:
        _db_client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
    return _db_client


def hash_pin(pin: str) -> str:
    return pin_hasher.hash(pin)


def get_current_user(cred: HTTPAuthorizationCredentials = Depends(bearer)) -> Dict[str, Any]:
    """Valida o token JWT do Supabase."""
    try:
        payload = jwt.decode(
            cred.credentials,
            JWT_SECRET,
            algorithms=["HS256"],
            audience="authenticated",
        )
        return {"user_id": str(payload["sub"]), "email": payload.get("email")}
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token JWT inválido ou expirado.") from exc


def audit(db: Any, event: str, account_id: Optional[str] = None, details: Optional[Dict[str, Any]] = None) -> None:
    """Salva evento de segurança na tabela de auditoria."""
    db.table("audit_logs").insert(
        {
            "account_id": account_id,
            "event_type": event,
            "details": details or {},
        }
    ).execute()


def verify_account_pin(db: Any, account: Dict[str, Any], raw_pin: str) -> None:
    """Valida o PIN com Argon2id e bloqueia após 3 erros seguidos (Brute-Force Lockout)."""
    now = datetime.now(timezone.utc)
    locked_until = account.get("pin_locked_until")

    if locked_until:
        lock_dt = datetime.fromisoformat(locked_until) if isinstance(locked_until, str) else locked_until
        if lock_dt > now:
            raise HTTPException(status.HTTP_423_LOCKED, "PIN bloqueado temporariamente por tentativas inválidas.")

    if not pin_hasher.verify(raw_pin, account["pin_hash"]):
        attempts = int(account.get("failed_pin_attempts", 0)) + 1
        update: Dict[str, Any] = {"failed_pin_attempts": attempts}

        if attempts >= MAX_PIN_ATTEMPTS:
            update["pin_locked_until"] = (now + timedelta(minutes=15)).isoformat()

        db.table("accounts").update(update).eq("id", account["id"]).execute()
        audit(db, "PIN_FAILED", account["id"], {"attempts": attempts})

        if attempts >= MAX_PIN_ATTEMPTS:
            raise HTTPException(status.HTTP_423_LOCKED, "PIN bloqueado por 15 minutos (3 erros seguidos).")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "PIN transacional incorreto.")

    # Se acertou, zera contador de falhas
    if account.get("failed_pin_attempts", 0) > 0:
        db.table("accounts").update({"failed_pin_attempts": 0, "pin_locked_until": None}).eq("id", account["id"]).execute()
