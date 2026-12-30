import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from commerce.database import Base
from commerce.enums import ShipmentStatus
from commerce.models.shipment import shipment_status_enum


class ShipmentStatusHistory(Base):
    __tablename__ = "shipment_status_history"

    __table_args__ = (
        UniqueConstraint(
            "shipment_id",
            "event_number",
            name="uq_shipment_history_event",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    event_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    previous_status: Mapped[ShipmentStatus | None] = mapped_column(
        shipment_status_enum,
        nullable=True,
    )

    new_status: Mapped[ShipmentStatus] = mapped_column(
        shipment_status_enum,
        nullable=False,
    )

    location: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    remarks: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    shipment = relationship(
        "Shipment",
        back_populates="status_history",
    )   