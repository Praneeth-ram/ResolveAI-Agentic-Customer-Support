
from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

from commerce.enums import ProductStatus


# --------------------------------------------------
# Normalization functions
# --------------------------------------------------

def normalize_text(value):
    if isinstance(value, str):
        return value.strip()
    return value


def normalize_uppercase(value):
    if isinstance(value, str):
        return value.strip().upper()
    return value


def validate_currency(value: str) -> str:
    if value != "INR":
        raise ValueError(
            "NovaCart currently supports INR pricing only"
        )
    return value


# --------------------------------------------------
# Reusable field types
# --------------------------------------------------

ProductCode = Annotated[
    str,
    BeforeValidator(normalize_uppercase),
    Field(
        min_length=3,
        max_length=30,
        pattern=r"^[A-Z0-9-]+$",
    ),
]

ProductName = Annotated[
    str,
    BeforeValidator(normalize_text),
    Field(min_length=2, max_length=200),
]

ProductDescription = Annotated[
    str,
    BeforeValidator(normalize_text),
    Field(max_length=5000),
]

ProductCategory = Annotated[
    str,
    BeforeValidator(normalize_text),
    Field(min_length=2, max_length=100),
]

ProductPrice = Annotated[
    Decimal,
    Field(
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]

CurrencyCode = Annotated[
    str,
    BeforeValidator(normalize_uppercase),
    Field(
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    ),
    AfterValidator(validate_currency),
]


# --------------------------------------------------
# Base schema
# --------------------------------------------------

class ProductBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_code: ProductCode
    name: ProductName
    description: ProductDescription | None = None
    category: ProductCategory
    price: ProductPrice
    currency: CurrencyCode = "INR"


# --------------------------------------------------
# Create schema
# --------------------------------------------------

class ProductCreate(ProductBase):
    pass


# --------------------------------------------------
# Partial update schema
# --------------------------------------------------

class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ProductName | None = None
    description: ProductDescription | None = None
    category: ProductCategory | None = None
    price: ProductPrice | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def validate_update(self):
        provided_fields = self.model_fields_set

        if not provided_fields:
            raise ValueError(
                "At least one field must be provided"
            )

        non_nullable_fields = {
            "name",
            "category",
            "price",
            "currency",
        }

        for field_name in (
            provided_fields & non_nullable_fields
        ):
            if getattr(self, field_name) is None:
                raise ValueError(
                    f"{field_name} cannot be null"
                )

        return self


# --------------------------------------------------
# Status update schema
# --------------------------------------------------

class ProductStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ProductStatus


# --------------------------------------------------
# Response schema
# --------------------------------------------------

class ProductResponse(ProductBase):
    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
    )

    id: UUID
    status: ProductStatus
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------
# Product filter schema
# --------------------------------------------------

class ProductFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: Annotated[
        str,
        BeforeValidator(normalize_text),
        Field(min_length=1, max_length=200),
    ] | None = None

    category: ProductCategory | None = None

    status: ProductStatus | None = None

    min_price: ProductPrice | None = None
    max_price: ProductPrice | None = None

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
    def validate_price_range(self):
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError(
                "min_price cannot exceed max_price"
            )

        return self


# --------------------------------------------------
# Paginated response schema
# --------------------------------------------------

class ProductListResponse(BaseModel):
    items: list[ProductResponse]

    total: int = Field(ge=0)

    limit: int = Field(ge=1, le=100)

    offset: int = Field(ge=0)
