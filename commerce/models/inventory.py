import uuid
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from commerce.database import Base
from commerce.enums import InventoryStatus
from commerce.models.mixins import TimestampMixin
from commerce.models.product import Product

class Inventory(TimestampMixin, Base):

    __tablename__ = "inventory"

    __table_args__ = (
        CheckConstraint(
            "stock_quantity >= 0",
            name="ck_inventory_stock_non_negative",
        ),
        CheckConstraint(
            "reserved_quantity >= 0",
            name="ck_inventory_reserved_non_negative",
        ),
        CheckConstraint(
            "reserved_quantity <= stock_quantity",
            name="ck_inventory_reserved_within_stock",
        ),
        CheckConstraint(
            "reorder_level >= 0",
            name="ck_inventory_reorder_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "products.id",
            ondelete="RESTRICT",
        ),
        unique=True,
        nullable=False,
    )

    stock_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    reserved_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    reorder_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
        server_default=text("5"),
    )

    product: Mapped[Product] = relationship(
        "Product",
        lazy="select",
    )

    @property
    def available_quantity(self) -> int:

        return (
            self.stock_quantity
            - self.reserved_quantity
        )

    @property
    def status(self) -> InventoryStatus:

        available = self.available_quantity

        if available == 0:
            return InventoryStatus.OUT_OF_STOCK

        if available <= self.reorder_level:
            return InventoryStatus.LOW_STOCK

        return InventoryStatus.IN_STOCK
