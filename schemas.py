from decimal import Decimal, ROUND_HALF_EVEN
from typing import Annotated, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


def round_money(val: Decimal) -> Decimal:
    """Arredondamento bancário para 2 casas decimais."""
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def check_no_float(v: object) -> object:
    """Proíbe float para evitar erros de ponto flutuante (IEEE 754)."""
    if isinstance(v, float):
        raise ValueError("Proibido usar float para dinheiro. Envie como string ou Decimal (ex: '100.00').")
    return v


Money = Annotated[Decimal, Field(gt=Decimal("0.00"), max_digits=15, decimal_places=2)]
PinStr = Annotated[str, Field(pattern=r"^\d{4,6}$", description="PIN numérico de 4 a 6 dígitos")]


class RegisterInput(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8)
    document_cpf: str = Field(pattern=r"^\d{11}$")
    pin: PinStr

    @field_validator("pin")
    @classmethod
    def reject_trivial_pin(cls, v: str) -> str:
        if len(set(v)) == 1:
            raise ValueError("O PIN não pode ter todos os números iguais (ex: 1111).")
        return v


class LoginInput(BaseModel):
    email: EmailStr
    password: str


class DepositInput(BaseModel):
    amount: Money
    idempotency_key: str = Field(min_length=4, max_length=64)
    description: str = "Depósito via PIX"

    _no_float = field_validator("amount", mode="before")(check_no_float)


class TransferInput(BaseModel):
    receiver_account_number: str
    amount: Money
    pin: PinStr
    idempotency_key: str = Field(min_length=4, max_length=64)
    description: str = "Transferência PIX"

    _no_float = field_validator("amount", mode="before")(check_no_float)


class InvestInput(BaseModel):
    product_code: str
    amount: Money
    pin: PinStr
    idempotency_key: str = Field(min_length=4, max_length=64)

    _no_float = field_validator("amount", mode="before")(check_no_float)


class RedeemInput(BaseModel):
    investment_id: str
    pin: PinStr
    idempotency_key: str = Field(min_length=4, max_length=64)


class LoanSimulateInput(BaseModel):
    principal_amount: Money
    installments_count: int = Field(ge=1, le=48)

    _no_float = field_validator("principal_amount", mode="before")(check_no_float)


class LoanContractInput(LoanSimulateInput):
    pin: PinStr
    idempotency_key: str = Field(min_length=4, max_length=64)


class LoanPayInput(BaseModel):
    pin: PinStr
    idempotency_key: str = Field(min_length=4, max_length=64)
