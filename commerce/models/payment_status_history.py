import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID, ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from commerce.database import Base
from commerce.enums import PaymentStatus


payment_status_enum = ENUM(
    PaymentStatus,
    name="payment_status_enum",
    create_type=False,
)


class PaymentStatusHistory(Base):
    __tablename__ = "payment_status_history"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "payments.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    previous_status: Mapped[PaymentStatus | None] = mapped_column(
        payment_status_enum,
        nullable=True,
    )

    new_status: Mapped[PaymentStatus] = mapped_column(
        payment_status_enum,
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    payment = relationship(
        "Payment",
        back_populates="status_history",
    )