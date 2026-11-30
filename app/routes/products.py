from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Request, status
from supabase import Client

from app.database import get_supabase_admin
from app.schemas import (
    ApplyInvestmentRequest,
    FinancialProductResponse,
    InvestmentPositionResponse,
    RedeemInvestmentRequest,
    TransactionResponse,
)
from app.security import get_current_user, limiter
from app.services.products import (
    apply_in_product,
    list_active_products,
    redeem_investment,
)

router = APIRouter(prefix="/api/v1/products", tags=["Produtos Financeiros & Investimentos"])


@router.get(
    "",
    response_model=List[FinancialProductResponse],
    summary="Lista produtos financeiros disponíveis (CDB, Caixinhas, LCI)",
)
@limiter.limit("60/minute")
def get_products_catalog(
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> List[FinancialProductResponse]:
    items = list_active_products(db)
    return [FinancialProductResponse(**item) for item in items]


@router.post(
    "/invest",
    response_model=InvestmentPositionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Aplica saldo em um produto financeiro (exige PIN transacional)",
)
@limiter.limit("15/minute")
def invest_endpoint(
    request: Request,
    payload: ApplyInvestmentRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> InvestmentPositionResponse:
    result = apply_in_product(db, current_user["user_id"], payload, request)
    return InvestmentPositionResponse(**result)


@router.post(
    "/redeem",
    response_model=TransactionResponse,
    summary="Resgata aplicação com liquidez diária e retenção automática de IR",
)
@limiter.limit("15/minute")
def redeem_endpoint(
    request: Request,
    payload: RedeemInvestmentRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> TransactionResponse:
    result = redeem_investment(db, current_user["user_id"], payload, request)
    return TransactionResponse(**result)
