from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

from commerce.enums import OrderStatus


MAX_ORDER_AMOUNT = Decimal("9999999999.99")
MAX_ORDER_ITEMS = 50
MAX_ITEM_QUANTITY = 1000


def normalize_uppercase(value):

    if isinstance(value, str):
        return value.strip().upper()

    return value


Money = Annotated[
    Decimal,
    Field(
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]


OrderNumber = Annotated[
    str,
    BeforeValidator(normalize_uppercase),
    Field(
        min_length=5,
        max_length=30,
        pattern=r"^ORD-[A-Z0-9-]+$",
    ),
]


OrderQuantity = Annotated[
    int,
    Field(
        gt=0,
        le=MAX_ITEM_QUANTITY,
        strict=True,
    ),
]


Reason = Annotated[
    str,
    Field(
        min_length=3,
        max_length=500,
    ),
]


# ==========================================
# SHIPPING ADDRESS
# ==========================================

class ShippingAddress(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    recipient_name: str = Field(
        min_length=2,
        max_length=150,
    )

    phone: str = Field(
        pattern=r"^\+?[0-9]{10,15}$",
    )

    address_line_1: str = Field(
        min_length=3,
        max_length=250,
    )

    address_line_2: str | None = Field(
        default=None,
        max_length=250,
    )

    city: str = Field(
        min_length=2,
        max_length=100,
    )

    state: str = Field(
        min_length=2,
        max_length=100,
    )

    postal_code: str = Field(
        pattern=r"^[1-9][0-9]{5}$",
    )

    country: Literal["India"] = "India"


# ==========================================
# ORDER ITEM CREATE
# ==========================================

class OrderItemCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    product_id: UUID

    quantity: OrderQuantity


# ==========================================
# ORDER CREATE
# ==========================================

class OrderCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    customer_id: UUID

    items: list[OrderItemCreate] = Field(
        min_length=1,
        max_length=MAX_ORDER_ITEMS,
    )

    shipping_address: ShippingAddress

    @model_validator(mode="after")
    def validate_unique_products(self):

        product_ids = [
            item.product_id
            for item in self.items
        ]

        if len(product_ids) != len(set(product_ids)):

            raise ValueError(
                "Duplicate products are not allowed "
                "in the same order"
            )

        return self


# ==========================================
# ORDER CANCELLATION
# ==========================================

class OrderCancel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    reason: Reason


# ==========================================
# ORDER ITEM RESPONSE
# ==========================================

class OrderItemResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    order_id: UUID

    product_id: UUID

    product_code: str

    product_name: str

    quantity: int

    unit_price: Money

    total_price: Money

    created_at: datetime

    updated_at: datetime


# ==========================================
# ORDER SUMMARY RESPONSE
# ==========================================

class OrderSummaryResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    order_number: str

    customer_id: UUID

    status: OrderStatus

    subtotal: Money

    discount_amount: Money

    shipping_charge: Money

    tax_amount: Money

    total_amount: Money

    currency: str

    created_at: datetime

    updated_at: datetime


# ==========================================
# ORDER DETAIL RESPONSE
# ==========================================

class OrderResponse(OrderSummaryResponse):

    shipping_address: ShippingAddress

    cancellation_reason: str | None

    cancelled_at: datetime | None

    items: list[OrderItemResponse]


# ==========================================
# ORDER STATUS HISTORY RESPONSE
# ==========================================

class OrderStatusHistoryResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    order_id: UUID

    sequence_number: int

    previous_status: OrderStatus | None

    new_status: OrderStatus

    reason: str | None

    changed_at: datetime


# ==========================================
# ORDER FILTER
# ==========================================

class OrderFilter(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    customer_id: UUID | None = None

    order_number: OrderNumber | None = None

    status: OrderStatus | None = None

    min_amount: Money | None = None

    max_amount: Money | None = None

    start_date: AwareDatetime | None = None

    end_date: AwareDatetime | None = None

    limit: int = Field(
        default=10,
        ge=1,
        le=100,
    )

    offset: int = Field(
        default=0,
        ge=0,
    )

    @model_validator(mode="after")
    def validate_ranges(self):

        if (
            self.min_amount is not None
            and self.max_amount is not None
            and self.min_amount > self.max_amount
        ):

            raise ValueError(
                "min_amount cannot exceed max_amount"
            )

        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):

            raise ValueError(
                "start_date cannot exceed end_date"
            )

        return self


# ==========================================
# ORDER LIST RESPONSE
# ==========================================

class OrderListResponse(BaseModel):

    items: list[OrderSummaryResponse]

    total: int = Field(ge=0)

    limit: int = Field(ge=1, le=100)

    offset: int = Field(ge=0)