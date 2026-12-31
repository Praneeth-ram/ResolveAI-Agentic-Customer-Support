import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from commerce.database import Base
from commerce.enums import ReturnReason, ReturnStatus
from commerce.models.mixins import TimestampMixin


return_reason_enum = ENUM(
    ReturnReason,
    name="return_reason_enum",
    create_type=False,
)

return_status_enum = ENUM(
    ReturnStatus,
    name="return_status_enum",
    create_type=False,
)


class ReturnRequest(Base, TimestampMixin):
    __tablename__ = "return_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )

    return_number: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    return_reason: Mapped[ReturnReason] = mapped_column(
        return_reason_enum,
        nullable=False,
    )

    return_status: Mapped[ReturnStatus] = mapped_column(
        return_status_enum,
        default=ReturnStatus.REQUESTED,
        server_default=text("'REQUESTED'"),
        nullable=False,
        index=True,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    rejection_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    inspection_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    remarks: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    pickup_scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    picked_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    order = relationship(
        "Order",
        lazy="selectin",
    )

    refunds = relationship(
        "Refund",
        back_populates="return_request",
    )