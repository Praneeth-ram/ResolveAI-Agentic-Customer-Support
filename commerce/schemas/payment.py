from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from commerce.enums import (
    PaymentMethod,
    PaymentStatus,
    PaymentSimulationScenario,
)


class PaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: UUID
    payment_method: PaymentMethod


class PaymentRetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payment_method: PaymentMethod | None = None


class PaymentSimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: PaymentSimulationScenario


class PaymentCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(
        min_length=3,
        max_length=500,
    )


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_id: UUID
    transaction_id: str | None
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    amount: Decimal
    currency: str
    attempt_number: int
    failure_code: str | None
    failure_reason: str | None
    paid_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaymentStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    payment_id: UUID
    previous_status: PaymentStatus | None
    new_status: PaymentStatus
    reason: str | None
    changed_at: datetime


class PaymentListResponse(BaseModel):
    items: list[PaymentResponse]
    total: int
    page: int
    page_size: int