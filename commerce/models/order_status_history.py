import uuid

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    func,
)

from sqlalchemy.dialects.postgresql import UUID

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from commerce.database import Base
from commerce.enums import OrderStatus
from commerce.models.order import ORDER_STATUS_ENUM


class OrderStatusHistory(Base):

    __tablename__ = "order_status_history"

    __table_args__ = (
        UniqueConstraint(
            "order_id",
            "sequence_number",
            name="uq_order_history_sequence",
        ),
        CheckConstraint(
            "sequence_number > 0",
            name="ck_order_history_sequence_positive",
        ),
        CheckConstraint(
            "(sequence_number = 1 "
            "AND previous_status IS NULL "
            "AND new_status = 'PENDING') "
            "OR "
            "(sequence_number > 1 "
            "AND previous_status IS NOT NULL "
            "AND previous_status <> new_status)",
            name="ck_order_history_transition",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "orders.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    sequence_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    previous_status: Mapped[OrderStatus | None] = mapped_column(
        ORDER_STATUS_ENUM,
        nullable=True,
    )

    new_status: Mapped[OrderStatus] = mapped_column(
        ORDER_STATUS_ENUM,
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="status_history",
    )