import uuid

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Numeric,
    String,
    Text,
    text,
)

from sqlalchemy.dialects.postgresql import UUID, JSONB

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from commerce.database import Base
from commerce.enums import OrderStatus
from commerce.models.mixins import TimestampMixin


ORDER_STATUS_ENUM = SAEnum(
    OrderStatus,
    name="order_status",
    native_enum=True,
    validate_strings=True,
)


class Order(TimestampMixin, Base):

    __tablename__ = "orders"

    __table_args__ = (
        CheckConstraint(
            "subtotal >= 0",
            name="ck_orders_subtotal_non_negative",
        ),
        CheckConstraint(
            "discount_amount >= 0 "
            "AND discount_amount <= subtotal",
            name="ck_orders_valid_discount",
        ),
        CheckConstraint(
            "shipping_charge >= 0",
            name="ck_orders_shipping_non_negative",
        ),
        CheckConstraint(
            "tax_amount >= 0",
            name="ck_orders_tax_non_negative",
        ),
        CheckConstraint(
            "total_amount >= 0",
            name="ck_orders_total_non_negative",
        ),
        CheckConstraint(
            "total_amount = subtotal - discount_amount "
            "+ shipping_charge + tax_amount",
            name="ck_orders_total_calculation",
        ),
        CheckConstraint(
            "currency = 'INR'",
            name="ck_orders_currency",
        ),
        CheckConstraint(
            "(status = 'CANCELLED' "
            "AND cancelled_at IS NOT NULL "
            "AND cancellation_reason IS NOT NULL) "
            "OR "
            "(status <> 'CANCELLED' "
            "AND cancelled_at IS NULL "
            "AND cancellation_reason IS NULL)",
            name="ck_orders_cancellation_details",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    order_number: Mapped[str] = mapped_column(
        String(30),
        unique=True,
        nullable=False,
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "customers.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    request_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    status: Mapped[OrderStatus] = mapped_column(
        ORDER_STATUS_ENUM,
        nullable=False,
        default=OrderStatus.PENDING,
        server_default=OrderStatus.PENDING.value,
        index=True,
    )

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )

    shipping_charge: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )

    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )

    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="INR",
        server_default="INR",
    )

    shipping_address: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
    )

    cancellation_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem",
        back_populates="order",
        lazy="selectin",
        order_by="OrderItem.product_code",
    )

    status_history: Mapped[list["OrderStatusHistory"]] = relationship(
        "OrderStatusHistory",
        back_populates="order",
        lazy="raise",
        order_by="OrderStatusHistory.sequence_number",
    )