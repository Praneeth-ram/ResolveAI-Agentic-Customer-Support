
from uuid import UUID, uuid4

from sqlalchemy import (
    Enum as SQLEnum,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from commerce.database import Base
from commerce.enums import CustomerStatus
from commerce.models.mixins import TimestampMixin


class Customer(TimestampMixin, Base):

    __tablename__ = "customers"

    __table_args__ = (
        UniqueConstraint(
            "customer_code",
            name="uq_customers_customer_code",
        ),
        UniqueConstraint(
            "email",
            name="uq_customers_email",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    customer_code: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    full_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    phone: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    account_status: Mapped[CustomerStatus] = mapped_column(
        SQLEnum(
            CustomerStatus,
            name="customer_status",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
            validate_strings=True,
        ),
        default=CustomerStatus.ACTIVE,
        server_default=CustomerStatus.ACTIVE.value,
        nullable=False,
    )
