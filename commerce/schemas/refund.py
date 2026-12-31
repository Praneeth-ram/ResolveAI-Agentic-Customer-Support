from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from commerce.enums import (
    RefundMethod,
    RefundStatus,
    RefundSimulationScenario,
)


class RefundCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    return_request_id: UUID


class RefundSimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: RefundSimulationScenario


class RefundCancelRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    reason: str = Field(
        min_length=3,
        max_length=1000,
    )


class RefundResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    return_request_id: UUID
    payment_id: UUID
    refund_number: str
    transaction_id: str | None
    refund_method: RefundMethod
    refund_status: RefundStatus
    amount: Decimal
    currency: str
    attempt_number: int
    failure_code: str | None
    failure_reason: str | None
    processed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class RefundListResponse(BaseModel):

    items: list[RefundResponse]
    total: int
    page: int
    page_size: int