from datetime import datetime, date
from decimal import Decimal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from commerce.enums import (
    OrderStatus,
    PaymentStatus,
    PaymentMethod,
    ShipmentStatus,
    CourierProvider,
    ReturnStatus,
    RefundStatus,
    RefundMethod,
)

class BusinessOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    customer_id: UUID
    order_status: OrderStatus = Field(validation_alias="status")
    total_amount: Decimal
    created_at: datetime
    updated_at: datetime

class BusinessPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    transaction_id: str | None
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    amount: Decimal
    currency: str
    attempt_number: int
    failure_reason: str | None
    paid_at: datetime | None
    created_at: datetime

class BusinessShipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    tracking_number: str
    courier_provider: CourierProvider
    shipment_status: ShipmentStatus
    estimated_delivery_date: date
    current_location: str | None
    delivery_failure_reason: str | None
    shipped_at: datetime | None
    delivered_at: datetime | None

class BusinessReturnResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    return_number: str
    return_status: ReturnStatus
    description: str
    rejection_reason: str | None
    inspection_notes: str | None
    pickup_scheduled_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

class BusinessRefundResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    refund_number: str
    transaction_id: str | None
    refund_method: RefundMethod
    refund_status: RefundStatus
    amount: Decimal
    currency: str
    attempt_number: int
    failure_reason: str | None
    processed_at: datetime | None
    created_at: datetime

class OrderSummaryResponse(BaseModel):
    order: BusinessOrderResponse
    payments: list[BusinessPaymentResponse]
    shipment: BusinessShipmentResponse | None
    return_request: BusinessReturnResponse | None
    refunds: list[BusinessRefundResponse]

class OrderTrackingResponse(BaseModel):
    order_id: UUID
    order_status: OrderStatus
    shipment_available: bool
    shipment: BusinessShipmentResponse | None
    message: str

class PaymentVerificationResponse(BaseModel):
    order_id: UUID
    order_amount: Decimal
    paid_amount: Decimal
    refunded_amount: Decimal
    net_paid_amount: Decimal
    outstanding_amount: Decimal
    payment_verified: bool
    latest_payment_status: PaymentStatus | None
    successful_payment: BusinessPaymentResponse | None
    message: str

class RefundTrackingResponse(BaseModel):
    order_id: UUID
    return_request_id: UUID | None
    return_status: ReturnStatus | None
    refund_available: bool
    latest_refund: BusinessRefundResponse | None
    total_refunded_amount: Decimal
    refunds: list[BusinessRefundResponse]
    message: str

class CustomerOrderHistoryResponse(BaseModel):
    customer_id: UUID
    orders: list[BusinessOrderResponse]
    total: int
    page: int
    page_size: int

class CancellationEligibilityResponse(BaseModel):
    order_id: UUID
    order_status: OrderStatus
    eligible: bool
    refund_required: bool
    refund_amount: Decimal
    shipment_status: ShipmentStatus | None
    reason_code: str
    reason: str