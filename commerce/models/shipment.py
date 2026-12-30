import uuid
from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from commerce.database import Base
from commerce.enums import CourierProvider, ShipmentStatus
from commerce.models.mixins import TimestampMixin


shipment_status_enum = ENUM(
    ShipmentStatus,
    name="shipment_status_enum",
    create_type=False,
)

courier_provider_enum = ENUM(
    CourierProvider,
    name="courier_provider_enum",
    create_type=False,
)


class Shipment(Base, TimestampMixin):
    __tablename__ = "shipments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    tracking_number: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
    )

    courier_provider: Mapped[CourierProvider] = mapped_column(
        courier_provider_enum,
        nullable=False,
    )

    shipment_status: Mapped[ShipmentStatus] = mapped_column(
        shipment_status_enum,
        default=ShipmentStatus.PENDING,
        server_default=text("'PENDING'"),
        nullable=False,
        index=True,
    )

    estimated_delivery_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    current_location: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    delivery_failure_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    shipped_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    order = relationship(
        "Order",
        lazy="selectin",
    )

    status_history = relationship(
        "ShipmentStatusHistory",
        back_populates="shipment",
        order_by="ShipmentStatusHistory.event_number",
    )