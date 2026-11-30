from typing import Any, Dict, List
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from supabase import Client

from app.database import get_supabase_admin
from app.schemas import (
    LoanContractRequest,
    LoanPayInstallmentRequest,
    LoanResponse,
    LoanSimulationRequest,
    LoanSimulationResponse,
)
from app.security import get_current_user, limiter
from app.services.loans import (
    contract_loan,
    list_user_loans,
    pay_loan_installment,
    simulate_loan_for_user,
)

router = APIRouter(prefix="/api/v1/loans", tags=["Empréstimos & Crédito (Tabela Price)"])


@router.post(
    "/simulate",
    response_model=LoanSimulationResponse,
    summary="Simula empréstimo pessoal pela Tabela Price com cálculo de CET em Decimal",
)
@limiter.limit("30/minute")
def simulate_loan_endpoint(
    request: Request,
    payload: LoanSimulationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> LoanSimulationResponse:
    result = simulate_loan_for_user(payload)
    return LoanSimulationResponse(**result)


@router.post(
    "/contract",
    response_model=LoanResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Contrata empréstimo após análise de risco e credita valor na conta (exige PIN)",
)
@limiter.limit("5/minute")
def contract_loan_endpoint(
    request: Request,
    payload: LoanContractRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> LoanResponse:
    result = contract_loan(db, current_user["user_id"], payload, request)
    return LoanResponse(**result)


@router.post(
    "/{loan_id}/pay",
    response_model=LoanResponse,
    summary="Paga parcela de um empréstimo ativo debitando o saldo da conta (exige PIN)",
)
@limiter.limit("10/minute")
def pay_installment_endpoint(
    request: Request,
    loan_id: UUID,
    payload: LoanPayInstallmentRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> LoanResponse:
    result = pay_loan_installment(db, current_user["user_id"], loan_id, payload, request)
    return LoanResponse(**result)


@router.get(
    "",
    response_model=List[LoanResponse],
    summary="Lista todos os contratos de empréstimo da conta autenticada",
)
@limiter.limit("60/minute")
def list_loans_endpoint(
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Client = Depends(get_supabase_admin),
) -> List[LoanResponse]:
    items = list_user_loans(db, current_user["user_id"])
    return [LoanResponse(**item) for item in items]
