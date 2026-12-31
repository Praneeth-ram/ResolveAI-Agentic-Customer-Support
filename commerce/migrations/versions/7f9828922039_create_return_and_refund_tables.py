"""create return and refund tables

Revision ID: 7f9828922039
Revises: 62b1353df202
Create Date: 2026-12-30 18:16:00.123748

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '7f9828922039'
down_revision: Union[str, Sequence[str], None] = '62b1353df202'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    return_reason_enum = postgresql.ENUM(
        "DAMAGED_PRODUCT",
        "DEFECTIVE_PRODUCT",
        "WRONG_PRODUCT",
        "PRODUCT_NOT_AS_DESCRIBED",
        "MISSING_ITEMS",
        "CHANGE_OF_MIND",
        "OTHER",
        name="return_reason_enum",
        create_type=False,
    )

    return_status_enum = postgresql.ENUM(
        "REQUESTED",
        "APPROVED",
        "REJECTED",
        "PICKUP_SCHEDULED",
        "PICKED_UP",
        "RECEIVED",
        "INSPECTION_PASSED",
        "INSPECTION_FAILED",
        "COMPLETED",
        "CANCELLED",
        name="return_status_enum",
        create_type=False,
    )

    refund_status_enum = postgresql.ENUM(
        "PENDING",
        "PROCESSING",
        "SUCCESS",
        "FAILED",
        "CANCELLED",
        name="refund_status_enum",
        create_type=False,
    )

    refund_method_enum = postgresql.ENUM(
        "ORIGINAL_PAYMENT_METHOD",
        "BANK_TRANSFER",
        name="refund_method_enum",
        create_type=False,
    )

    for enum_type in (
        return_reason_enum,
        return_status_enum,
        refund_status_enum,
        refund_method_enum,
    ):

        enum_type.create(
            op.get_bind(),
            checkfirst=True,
        )

    op.create_table(
        "return_requests",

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
            "return_number",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "return_reason",
            return_reason_enum,
            nullable=False,
        ),

        sa.Column(
            "return_status",
            return_status_enum,
            server_default=sa.text("'REQUESTED'"),
            nullable=False,
        ),

        sa.Column(
            "description",
            sa.Text(),
            nullable=False,
        ),

        sa.Column(
            "rejection_reason",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "inspection_notes",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "remarks",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "pickup_scheduled_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "approved_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "picked_up_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "completed_at",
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

        sa.PrimaryKeyConstraint("id"),

        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="RESTRICT",
        ),

        sa.UniqueConstraint("order_id"),

        sa.UniqueConstraint("return_number"),
    )

    op.create_index(
        "ix_return_requests_return_status",
        "return_requests",
        ["return_status"],
        unique=False,
    )

    op.create_table(
        "refunds",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "return_request_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "refund_number",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "transaction_id",
            sa.String(length=100),
            nullable=True,
        ),

        sa.Column(
            "refund_method",
            refund_method_enum,
            nullable=False,
        ),

        sa.Column(
            "refund_status",
            refund_status_enum,
            server_default=sa.text("'PENDING'"),
            nullable=False,
        ),

        sa.Column(
            "amount",
            sa.Numeric(12, 2),
            nullable=False,
        ),

        sa.Column(
            "currency",
            sa.String(length=3),
            server_default=sa.text("'INR'"),
            nullable=False,
        ),

        sa.Column(
            "attempt_number",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "idempotency_key",
            sa.String(length=128),
            nullable=False,
        ),

        sa.Column(
            "failure_code",
            sa.String(length=100),
            nullable=True,
        ),

        sa.Column(
            "failure_reason",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "processed_at",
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

        sa.PrimaryKeyConstraint("id"),

        sa.ForeignKeyConstraint(
            ["return_request_id"],
            ["return_requests.id"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            ondelete="RESTRICT",
        ),

        sa.UniqueConstraint("refund_number"),

        sa.UniqueConstraint("transaction_id"),

        sa.UniqueConstraint("idempotency_key"),

        sa.UniqueConstraint(
            "return_request_id",
            "attempt_number",
            name="uq_refunds_return_attempt",
        ),

        sa.CheckConstraint(
            "amount > 0",
            name="ck_refunds_positive_amount",
        ),

        sa.CheckConstraint(
            "attempt_number > 0",
            name="ck_refunds_attempt_number",
        ),
    )

    op.create_index(
        "ix_refunds_return_request_id",
        "refunds",
        ["return_request_id"],
        unique=False,
    )

    op.create_index(
        "ix_refunds_payment_id",
        "refunds",
        ["payment_id"],
        unique=False,
    )

    op.create_index(
        "ix_refunds_refund_status",
        "refunds",
        ["refund_status"],
        unique=False,
    )

    op.create_index(
        "uq_refunds_successful_payment",
        "refunds",
        ["payment_id"],
        unique=True,
        postgresql_where=sa.text(
            "refund_status = 'SUCCESS'"
        ),
    )

    op.create_index(
        "uq_refunds_active_payment",
        "refunds",
        ["payment_id"],
        unique=True,
        postgresql_where=sa.text(
            "refund_status IN ('PENDING', 'PROCESSING')"
        ),
    )

def downgrade() -> None:

    op.drop_index(
        "uq_refunds_active_payment",
        table_name="refunds",
    )

    op.drop_index(
        "uq_refunds_successful_payment",
        table_name="refunds",
    )

    op.drop_index(
        "ix_refunds_refund_status",
        table_name="refunds",
    )

    op.drop_index(
        "ix_refunds_payment_id",
        table_name="refunds",
    )

    op.drop_index(
        "ix_refunds_return_request_id",
        table_name="refunds",
    )

    op.drop_table("refunds")

    op.drop_index(
        "ix_return_requests_return_status",
        table_name="return_requests",
    )

    op.drop_table("return_requests")

    for enum_name in (
        "refund_method_enum",
        "refund_status_enum",
        "return_status_enum",
        "return_reason_enum",
    ):

        postgresql.ENUM(
            name=enum_name
        ).drop(
            op.get_bind(),
            checkfirst=True,
        )