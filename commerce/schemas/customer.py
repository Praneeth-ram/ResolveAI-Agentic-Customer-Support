
from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from commerce.enums import CustomerStatus


class CustomerBase(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    email: EmailStr = Field(
        max_length=255,
    )

    phone: str | None = Field(
        default=None,
        max_length=20,
        pattern=r"^\+?[0-9]{7,15}$",
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:

        return value.lower()


class CustomerCreate(CustomerBase):

    pass


class CustomerUpdate(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    email: EmailStr | None = Field(
        default=None,
        max_length=255,
    )

    phone: str | None = Field(
        default=None,
        max_length=20,
        pattern=r"^\+?[0-9]{7,15}$",
    )

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: str | None,
    ) -> str | None:

        return value.lower() if value else None

    @model_validator(mode="after")
    def validate_update(self):

        if not self.model_fields_set:
            raise ValueError(
                "At least one field must be provided"
            )

        for field in ("full_name", "email"):

            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(
                    f"{field} cannot be null"
                )

        return self


class CustomerStatusUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    account_status: CustomerStatus


class CustomerResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    customer_code: str
    full_name: str
    email: EmailStr
    phone: str | None
    account_status: CustomerStatus
    created_at: datetime
    updated_at: datetime


class CustomerListResponse(BaseModel):

    items: list[CustomerResponse]
    total: int
    limit: int
    offset: int
