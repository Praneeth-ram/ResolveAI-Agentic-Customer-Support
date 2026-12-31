import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from commerce.database import Base
from commerce.enums import RefundMethod, RefundStatus
from commerce.models.mixins import TimestampMixin


refund_status_enum = ENUM(
    RefundStatus,
    name="refund_status_enum",
    create_type=False,
)

refund_method_enum = ENUM(
    RefundMethod,
    name="refund_method_enum",
    create_type=False,
)


class Refund(Base, TimestampMixin):
    __tablename__ = "refunds"

    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="ck_refunds_positive_amount",
        ),
        CheckConstraint(
            "attempt_number > 0",
            name="ck_refunds_attempt_number",
        ),
        UniqueConstraint(
            "return_request_id",
            "attempt_number",
            name="uq_refunds_return_attempt",
        ),
        Index(
            "uq_refunds_successful_payment",
            "payment_id",
            unique=True,
            postgresql_where=text(
                "refund_status = 'SUCCESS'"
            ),
        ),
        Index(
            "uq_refunds_active_payment",
            "payment_id",
            unique=True,
            postgresql_where=text(
                "refund_status IN ('PENDING', 'PROCESSING')"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    return_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "return_requests.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    refund_number: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    transaction_id: Mapped[str | None] = mapped_column(
        String(100),
        unique=True,
        nullable=True,
    )

    refund_method: Mapped[RefundMethod] = mapped_column(
        refund_method_enum,
        nullable=False,
    )

    refund_status: Mapped[RefundStatus] = mapped_column(
        refund_status_enum,
        default=RefundStatus.PENDING,
        server_default=text("'PENDING'"),
        nullable=False,
        index=True,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="INR",
        server_default=text("'INR'"),
        nullable=False,
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
    )

    failure_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    failure_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    return_request = relationship(
        "ReturnRequest",
        back_populates="refunds",
    )

    payment = relationship(
        "Payment",
        lazy="selectin",
    )