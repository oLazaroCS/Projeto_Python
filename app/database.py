import os
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseModel
from supabase import Client, create_client

load_dotenv()


class Settings(BaseModel):
    supabase_url: str = os.getenv("SUPABASE_URL", "https://placeholder-project.supabase.co")
    supabase_anon_key: str = os.getenv("SUPABASE_ANON_KEY", "placeholder-anon-key")
    supabase_service_role_key: str = os.getenv(
        "SUPABASE_SERVICE_ROLE_KEY", "placeholder-service-role-key"
    )
    supabase_jwt_secret: str = os.getenv(
        "SUPABASE_JWT_SECRET", "super-secret-supabase-jwt-key-32-chars-min"
    )
    app_env: str = os.getenv("APP_ENV", "development")
    daily_transfer_limit: str = os.getenv("DAILY_TRANSFER_LIMIT", "10000.00")
    nighttime_transfer_limit: str = os.getenv("NIGHTTIME_TRANSFER_LIMIT", "1000.00")
    max_pin_attempts: int = int(os.getenv("MAX_PIN_ATTEMPTS", "3"))
    pin_lockout_minutes: int = int(os.getenv("PIN_LOCKOUT_MINUTES", "15"))


@lru_cache()
def get_settings() -> Settings:
    return Settings()


_admin_client: Optional[Client] = None


def get_supabase_admin() -> Client:
    """
    Retorna instância singleton do cliente Supabase com a chave `service_role`.
    IMPORTANTE (AppSec): Nunca exponha a `service_role` ao cliente. O backend valida
    explicitamente o JWT e a titularidade da conta (`user_id`) antes de qualquer query.
    """
    global _admin_client
    if _admin_client is None:
        settings = get_settings()
        _admin_client = create_client(
            settings.supabase_url,
            settings.supabase_service_role_key,
        )
    return _admin_client
