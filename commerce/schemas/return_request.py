from datetime import datetime
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from commerce.enums import ReturnReason, ReturnStatus


class ReturnRequestCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    order_id: UUID

    return_reason: ReturnReason

    description: str = Field(
        min_length=5,
        max_length=2000,
    )


class ReturnStatusUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    return_status: ReturnStatus

    remarks: str | None = Field(
        default=None,
        min_length=3,
        max_length=2000,
    )

    pickup_scheduled_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_status_update(self):

        if self.return_status in {
            ReturnStatus.REJECTED,
            ReturnStatus.INSPECTION_FAILED,
            ReturnStatus.INSPECTION_PASSED,
            ReturnStatus.CANCELLED,
        } and not self.remarks:

            raise ValueError(
                "Remarks are required for this status."
            )

        if (
            self.return_status
            == ReturnStatus.PICKUP_SCHEDULED
            and self.pickup_scheduled_at is None
        ):
            raise ValueError(
                "Pickup scheduled date is required."
            )

        if (
            self.return_status
            != ReturnStatus.PICKUP_SCHEDULED
            and self.pickup_scheduled_at is not None
        ):
            raise ValueError(
                "Pickup date is only allowed when scheduling pickup."
            )

        return self


class ReturnEligibilityResponse(BaseModel):

    order_id: UUID
    eligible: bool
    reason: str
    delivered_at: datetime | None = None
    return_deadline: datetime | None = None


class ReturnRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_id: UUID
    return_number: str
    return_reason: ReturnReason
    return_status: ReturnStatus
    description: str
    rejection_reason: str | None
    inspection_notes: str | None
    remarks: str | None
    pickup_scheduled_at: datetime | None
    approved_at: datetime | None
    picked_up_at: datetime | None
    received_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReturnRequestListResponse(BaseModel):

    items: list[ReturnRequestResponse]
    total: int
    page: int
    page_size: int