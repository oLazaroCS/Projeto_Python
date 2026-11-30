from datetime import datetime
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Annotated, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

# Tipo monetário estrito: proíbe float para evitar erros IEEE 754, 2 casas decimais
MoneyAmount = Annotated[
    Decimal,
    Field(
        gt=Decimal("0.00"),
        max_digits=15,
        decimal_places=2,
        description="Valor monetário estrito em Decimal com 2 casas decimais",
    ),
]

NonNegativeMoney = Annotated[
    Decimal,
    Field(
        ge=Decimal("0.00"),
        max_digits=15,
        decimal_places=2,
        description="Saldo ou limite monetário não-negativo em Decimal",
    ),
]


def quantize_money(value: Decimal) -> Decimal:
    """Arredondamento bancário padrão (ABNT NBR 5891 / Round Half Even)."""
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def reject_float_input(value: object) -> object:
    """Rejeita entradas float brutas para evitar imprecisão binária antes da conversão Decimal."""
    if isinstance(value, float):
        raise ValueError(
            "Valores monetários não podem ser enviados como float. Use string ou Decimal exato (ex: '150.00')."
        )
    return value


# =============================================================================
# 1. AUTH & CONTAS
# =============================================================================
class RegisterAccountRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=3, max_length=120)
    document_cpf: str = Field(..., pattern=r"^\d{11}$", description="CPF apenas números (11 dígitos)")
    transactional_pin: str = Field(
        ...,
        pattern=r"^\d{4,6}$",
        description="PIN transacional numérico de 4 a 6 dígitos",
    )

    @field_validator("transactional_pin")
    @classmethod
    def validate_non_trivial_pin(cls, v: str) -> str:
        if len(set(v)) == 1:
            raise ValueError("O PIN transacional não pode conter todos os dígitos iguais (ex: 0000, 1111).")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UpdatePinRequest(BaseModel):
    current_pin: Optional[str] = Field(None, pattern=r"^\d{4,6}$")
    new_pin: str = Field(..., pattern=r"^\d{4,6}$")

    @field_validator("new_pin")
    @classmethod
    def validate_non_trivial_new_pin(cls, v: str) -> str:
        if len(set(v)) == 1:
            raise ValueError("O novo PIN transacional não pode conter todos os dígitos iguais.")
        return v


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    account_number: str
    full_name: str
    document_cpf: str
    balance: NonNegativeMoney
    daily_transfer_limit: NonNegativeMoney
    status: str
    has_pin_configured: bool = True


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    account: AccountResponse


# =============================================================================
# 2. TRANSAÇÕES (DEPÓSITO, PIX/TRANSFERÊNCIA, EXTRATO)
# =============================================================================
class DepositRequest(BaseModel):
    amount: MoneyAmount
    idempotency_key: str = Field(..., min_length=8, max_length=64)
    description: str = Field(default="Depósito via PIX", max_length=255)

    _reject_float = field_validator("amount", mode="before")(reject_float_input)


class TransferRequest(BaseModel):
    receiver_account_number: str = Field(..., min_length=4, max_length=20)
    amount: MoneyAmount
    transactional_pin: str = Field(..., pattern=r"^\d{4,6}$")
    idempotency_key: str = Field(..., min_length=8, max_length=64)
    description: str = Field(default="Transferência PIX", max_length=255)

    _reject_float = field_validator("amount", mode="before")(reject_float_input)


class TransactionResponse(BaseModel):
    transaction_id: UUID
    idempotency_key: str
    transaction_type: str
    amount: MoneyAmount
    new_balance: NonNegativeMoney
    status: str
    idempotent_replay: bool = False
    description: Optional[str] = None
    created_at: datetime


class StatementItemResponse(BaseModel):
    id: UUID
    idempotency_key: str
    sender_account_id: Optional[UUID] = None
    receiver_account_id: Optional[UUID] = None
    amount: MoneyAmount
    transaction_type: str
    description: Optional[str] = None
    status: str
    created_at: datetime


class StatementResponse(BaseModel):
    account_id: UUID
    current_balance: NonNegativeMoney
    transactions: List[StatementItemResponse]


# =============================================================================
# 3. PRODUTOS FINANCEIROS & INVESTIMENTOS
# =============================================================================
class FinancialProductResponse(BaseModel):
    id: UUID
    code: str
    name: str
    category: str
    annual_yield_rate: Decimal = Field(..., decimal_places=4)
    min_investment: MoneyAmount
    liquidity: str
    risk_level: str


class ApplyInvestmentRequest(BaseModel):
    product_code: str = Field(..., min_length=3, max_length=30)
    amount: MoneyAmount
    transactional_pin: str = Field(..., pattern=r"^\d{4,6}$")
    idempotency_key: str = Field(..., min_length=8, max_length=64)

    _reject_float = field_validator("amount", mode="before")(reject_float_input)


class RedeemInvestmentRequest(BaseModel):
    investment_id: UUID
    transactional_pin: str = Field(..., pattern=r"^\d{4,6}$")
    idempotency_key: str = Field(..., min_length=8, max_length=64)


class InvestmentPositionResponse(BaseModel):
    investment_id: UUID
    account_id: UUID
    product_code: str
    product_name: str
    principal_amount: MoneyAmount
    gross_projected_value: MoneyAmount
    net_projected_value: MoneyAmount
    status: str
    created_at: datetime


# =============================================================================
# 4. EMPRÉSTIMOS / CRÉDITO (TABELA PRICE)
# =============================================================================
class LoanSimulationRequest(BaseModel):
    principal_amount: MoneyAmount
    installments_count: int = Field(..., ge=1, le=48)

    _reject_float = field_validator("principal_amount", mode="before")(reject_float_input)


class LoanSimulationResponse(BaseModel):
    principal_amount: MoneyAmount
    installments_count: int
    monthly_interest_rate: Decimal = Field(..., decimal_places=4)
    installment_amount: MoneyAmount
    total_payable: MoneyAmount
    total_interest: NonNegativeMoney
    cet_annual_rate: Decimal = Field(..., decimal_places=4)


class LoanContractRequest(BaseModel):
    principal_amount: MoneyAmount
    installments_count: int = Field(..., ge=1, le=48)
    transactional_pin: str = Field(..., pattern=r"^\d{4,6}$")
    idempotency_key: str = Field(..., min_length=8, max_length=64)

    _reject_float = field_validator("principal_amount", mode="before")(reject_float_input)


class LoanPayInstallmentRequest(BaseModel):
    transactional_pin: str = Field(..., pattern=r"^\d{4,6}$")
    idempotency_key: str = Field(..., min_length=8, max_length=64)


class LoanResponse(BaseModel):
    loan_id: UUID
    account_id: UUID
    principal_amount: MoneyAmount
    monthly_interest_rate: Decimal
    installments_count: int
    installment_amount: MoneyAmount
    total_payable: MoneyAmount
    outstanding_balance: NonNegativeMoney
    paid_installments: int
    status: str
    created_at: datetime
