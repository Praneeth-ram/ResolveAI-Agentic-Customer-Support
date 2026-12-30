"""create shipment tables

Revision ID: 62b1353df202
Revises: d030d63dd327
Create Date: 2026-12-30 18:06:42.103798

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '62b1353df202'
down_revision: Union[str, Sequence[str], None] = 'd030d63dd327'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    courier_provider_enum = postgresql.ENUM(
        "DELHIVERY",
        "BLUEDART",
        "DTDC",
        "EKART",
        "INDIA_POST",
        "NOVACART_EXPRESS",
        name="courier_provider_enum",
        create_type=False,
    )

    shipment_status_enum = postgresql.ENUM(
        "PENDING",
        "PACKED",
        "SHIPPED",
        "IN_TRANSIT",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
        "DELIVERY_FAILED",
        "RETURNED_TO_ORIGIN",
        "CANCELLED",
        name="shipment_status_enum",
        create_type=False,
    )

    courier_provider_enum.create(
        op.get_bind(),
        checkfirst=True,
    )

    shipment_status_enum.create(
        op.get_bind(),
        checkfirst=True,
    )

    op.create_table(
        "shipments",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "tracking_number",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "courier_provider",
            courier_provider_enum,
            nullable=False,
        ),

        sa.Column(
            "shipment_status",
            shipment_status_enum,
            server_default=sa.text("'PENDING'"),
            nullable=False,
        ),

        sa.Column(
            "estimated_delivery_date",
            sa.Date(),
            nullable=False,
        ),

        sa.Column(
            "current_location",
            sa.String(length=255),
            nullable=True,
        ),

        sa.Column(
            "delivery_failure_reason",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "shipped_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "delivered_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint(
            "id",
        ),

        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="RESTRICT",
        ),

        sa.UniqueConstraint(
            "order_id",
        ),

        sa.UniqueConstraint(
            "tracking_number",
        ),
    )

    op.create_index(
        "ix_shipments_shipment_status",
        "shipments",
        ["shipment_status"],
        unique=False,
    )

    op.create_table(
        "shipment_status_history",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "shipment_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "event_number",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "previous_status",
            shipment_status_enum,
            nullable=True,
        ),

        sa.Column(
            "new_status",
            shipment_status_enum,
            nullable=False,
        ),

        sa.Column(
            "location",
            sa.String(length=255),
            nullable=True,
        ),

        sa.Column(
            "remarks",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint(
            "id",
        ),

        sa.ForeignKeyConstraint(
            ["shipment_id"],
            ["shipments.id"],
            ondelete="RESTRICT",
        ),

        sa.UniqueConstraint(
            "shipment_id",
            "event_number",
            name="uq_shipment_history_event",
        ),
    )

    op.create_index(
        "ix_shipment_status_history_shipment_id",
        "shipment_status_history",
        ["shipment_id"],
        unique=False,
    )


def downgrade() -> None:

    op.drop_index(
        "ix_shipment_status_history_shipment_id",
        table_name="shipment_status_history",
    )

    op.drop_table(
        "shipment_status_history",
    )

    op.drop_index(
        "ix_shipments_shipment_status",
        table_name="shipments",
    )

    op.drop_table(
        "shipments",
    )

    postgresql.ENUM(
        name="shipment_status_enum",
    ).drop(
        op.get_bind(),
        checkfirst=True,
    )

    postgresql.ENUM(
        name="courier_provider_enum",
    ).drop(
        op.get_bind(),
        checkfirst=True,
    )