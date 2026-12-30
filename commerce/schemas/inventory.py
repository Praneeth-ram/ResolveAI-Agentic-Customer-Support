from datetime import datetime
from typing import Annotated
from uuid import UUID
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from commerce.enums import InventoryStatus
from commerce.schemas.product import ProductCode

# ==========================================
# REUSABLE FIELD TYPES
# ==========================================

MAX_INVENTORY_QUANTITY = 2_147_483_647

NonNegativeQuantity = Annotated[
    int,
    Field(
        ge=0,
        le=MAX_INVENTORY_QUANTITY,
        strict=True,
    ),
]

PositiveQuantity = Annotated[
    int,
    Field(
        gt=0,
        le=MAX_INVENTORY_QUANTITY,
        strict=True,
    ),
]

AdjustmentQuantity = Annotated[
    int,
    Field(
        ge=-MAX_INVENTORY_QUANTITY,
        le=MAX_INVENTORY_QUANTITY,
        strict=True,
    ),
]

# ==========================================
# INVENTORY CREATE
# ==========================================

class InventoryCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    product_id: UUID

    stock_quantity: NonNegativeQuantity = 0

    reorder_level: NonNegativeQuantity = 5


# ==========================================
# INVENTORY UPDATE
# ==========================================

class InventoryUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    reorder_level: NonNegativeQuantity

# ==========================================
# INVENTORY RESTOCK
# ==========================================

class InventoryRestock(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    quantity: PositiveQuantity

# ==========================================
# INVENTORY ADJUSTMENT
# ==========================================

class InventoryAdjustment(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    quantity: AdjustmentQuantity

    reason: str = Field(
        min_length=3,
        max_length=500,
    )

    @model_validator(mode="after")
    def validate_adjustment(self):

        if self.quantity == 0:

            raise ValueError(
                "Adjustment quantity cannot be zero"
            )

        return self

# ==========================================
# INVENTORY RESERVATION
# ==========================================

class InventoryReserve(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    quantity: PositiveQuantity

# ==========================================
# INVENTORY RELEASE
# ==========================================

class InventoryRelease(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    quantity: PositiveQuantity

# ==========================================
# INVENTORY DEDUCTION
# ==========================================

class InventoryDeduct(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    quantity: PositiveQuantity

# ==========================================
# INVENTORY RESPONSE
# ==========================================

class InventoryResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID

    product_id: UUID

    stock_quantity: NonNegativeQuantity

    reserved_quantity: NonNegativeQuantity

    available_quantity: NonNegativeQuantity

    reorder_level: NonNegativeQuantity

    status: InventoryStatus

    created_at: datetime

    updated_at: datetime

# ==========================================
# INVENTORY FILTER
# ==========================================

class InventoryFilter(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    product_id: UUID | None = None

    product_code: ProductCode | None = None

    status: InventoryStatus | None = None

    min_available: int | None = Field(
        default=None,
        ge=0,
        le=MAX_INVENTORY_QUANTITY,
    )

    max_available: int | None = Field(
        default=None,
        ge=0,
        le=MAX_INVENTORY_QUANTITY,
    )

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
    def validate_available_range(self):

        if (
            self.min_available is not None
            and self.max_available is not None
            and self.min_available > self.max_available
        ):

            raise ValueError(
                "min_available cannot exceed "
                "max_available"
            )

        return self

# ==========================================
# INVENTORY LIST RESPONSE
# ==========================================

class InventoryListResponse(BaseModel):

    items: list[InventoryResponse]

    total: int = Field(ge=0)

    limit: int = Field(ge=1, le=100)

    offset: int = Field(ge=0)
