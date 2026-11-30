import logging
import uuid
from typing import Any, Dict

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.routes import auth, loans, products, transactions
from app.security import limiter

logger = logging.getLogger("banco_digital.appsec")

app = FastAPI(
    title="Banco Digital Core API",
    description=(
        "Backend financeiro seguro com FastAPI, Supabase (PostgreSQL + RLS + RPC Atômica), "
        "precisão Decimal estrita e PIN transacional Argon2id."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configuração de Rate Limiting (SlowAPI)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# CORS restritivo por padrão
app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type", "X-Idempotency-Key"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Adiciona cabeçalhos de hardening HTTP (OWASP API Security) e Correlation-ID."""
    correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Sanitiza erros de validação Pydantic sem expor detalhes internos da stack."""
    sanitized_errors = []
    for err in exc.errors():
        sanitized_errors.append(
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "message": err.get("msg"),
                "type": err.get("type"),
            }
        )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": "VALIDATION_ERROR",
            "detail": "Os dados enviados contêm erros de validação.",
            "fields": sanitized_errors,
        },
    )


@app.exception_handler(Exception)
async def global_unhandled_exception_handler(request: Request, exc: Exception):
    """
    Tratamento global de falhas (OWASP API8 - Security Misconfiguration):
    Nunca vaza stacktraces, nomes de tabelas ou segredos para o cliente externo.
    """
    logger.exception("Unhandled error processing request %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "INTERNAL_SERVER_ERROR",
            "detail": "Ocorreu um erro interno inesperado. Tente novamente mais tarde.",
        },
    )


@app.get("/health", tags=["Observabilidade"])
def health_check() -> Dict[str, Any]:
    return {"status": "healthy", "service": "banco-digital-api", "version": "1.0.0"}


# Registro das rotas /api/v1/...
app.include_router(auth.router)
app.include_router(transactions.router)
app.include_router(products.router)
app.include_router(loans.router)
