from datetime import date, datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from commerce.enums import CourierProvider, ShipmentStatus


class ShipmentCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    order_id: UUID

    courier_provider: CourierProvider

    estimated_delivery_date: date

    current_location: str | None = Field(
        default=None,
        min_length=2,
        max_length=255,
    )


class ShipmentStatusUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    shipment_status: ShipmentStatus

    location: str | None = Field(
        default=None,
        min_length=2,
        max_length=255,
    )

    remarks: str | None = Field(
        default=None,
        min_length=3,
        max_length=1000,
    )

    @model_validator(mode="after")
    def validate_status_update(self):

        if self.shipment_status in {
            ShipmentStatus.DELIVERY_FAILED,
            ShipmentStatus.RETURNED_TO_ORIGIN,
            ShipmentStatus.CANCELLED,
        } and not self.remarks:
            raise ValueError(
                "Remarks are required for this shipment status."
            )

        return self


class ShipmentLocationUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    location: str = Field(
        min_length=2,
        max_length=255,
    )

    remarks: str | None = Field(
        default=None,
        max_length=1000,
    )


class ShipmentDeliveryEstimateUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    estimated_delivery_date: date

    remarks: str = Field(
        min_length=3,
        max_length=1000,
    )


class ShipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_id: UUID
    tracking_number: str
    courier_provider: CourierProvider
    shipment_status: ShipmentStatus
    estimated_delivery_date: date
    current_location: str | None
    delivery_failure_reason: str | None
    shipped_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ShipmentStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    shipment_id: UUID
    event_number: int
    previous_status: ShipmentStatus | None
    new_status: ShipmentStatus
    location: str | None
    remarks: str | None
    changed_at: datetime


class ShipmentTrackingResponse(BaseModel):
    shipment: ShipmentResponse
    history: list[ShipmentStatusHistoryResponse]


class ShipmentListResponse(BaseModel):
    items: list[ShipmentResponse]
    total: int
    page: int
    page_size: int