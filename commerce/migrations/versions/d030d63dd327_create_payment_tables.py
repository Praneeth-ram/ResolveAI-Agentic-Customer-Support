"""create payment tables

Revision ID: d030d63dd327
Revises: a2145547f370
Create Date: 2026-12-30 17:57:01.710906

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'd030d63dd327'
down_revision: Union[str, Sequence[str], None] = 'a2145547f370'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    payment_method_enum = postgresql.ENUM(
        "UPI",
        "CREDIT_CARD",
        "DEBIT_CARD",
        "NET_BANKING",
        "WALLET",
        "CASH_ON_DELIVERY",
        name="payment_method_enum",
        create_type=False,
    )

    payment_status_enum = postgresql.ENUM(
        "PENDING",
        "PROCESSING",
        "SUCCESS",
        "FAILED",
        "CANCELLED",
        name="payment_status_enum",
        create_type=False,
    )

    payment_method_enum.create(
        op.get_bind(),
        checkfirst=True,
    )

    payment_status_enum.create(
        op.get_bind(),
        checkfirst=True,
    )

    op.create_table(
        "payments",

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
            "transaction_id",
            sa.String(length=100),
            nullable=True,
        ),

        sa.Column(
            "payment_method",
            payment_method_enum,
            nullable=False,
        ),

        sa.Column(
            "payment_status",
            payment_status_enum,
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
            "paid_at",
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

        sa.UniqueConstraint("transaction_id"),

        sa.UniqueConstraint("idempotency_key"),

        sa.UniqueConstraint(
            "order_id",
            "attempt_number",
            name="uq_payments_order_attempt",
        ),

        sa.CheckConstraint(
            "amount > 0",
            name="ck_payments_positive_amount",
        ),

        sa.CheckConstraint(
            "attempt_number > 0",
            name="ck_payments_attempt_number",
        ),
    )

    op.create_index(
        "ix_payments_order_id",
        "payments",
        ["order_id"],
    )

    op.create_index(
        "ix_payments_payment_status",
        "payments",
        ["payment_status"],
    )

    op.create_index(
        "uq_payments_successful_order",
        "payments",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text(
            "payment_status = 'SUCCESS'"
        ),
    )

    op.create_index(
        "uq_payments_active_order",
        "payments",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text(
            "payment_status IN ('PENDING', 'PROCESSING')"
        ),
    )

    op.create_table(
        "payment_status_history",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "previous_status",
            payment_status_enum,
            nullable=True,
        ),

        sa.Column(
            "new_status",
            payment_status_enum,
            nullable=False,
        ),

        sa.Column(
            "reason",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            ondelete="RESTRICT",
        ),
    )

    op.create_index(
        "ix_payment_status_history_payment_id",
        "payment_status_history",
        ["payment_id"],
    )


def downgrade() -> None:

    op.drop_index(
        "ix_payment_status_history_payment_id",
        table_name="payment_status_history",
    )

    op.drop_table(
        "payment_status_history"
    )

    op.drop_index(
        "uq_payments_active_order",
        table_name="payments",
    )

    op.drop_index(
        "uq_payments_successful_order",
        table_name="payments",
    )

    op.drop_index(
        "ix_payments_payment_status",
        table_name="payments",
    )

    op.drop_index(
        "ix_payments_order_id",
        table_name="payments",
    )

    op.drop_table("payments")

    postgresql.ENUM(
        name="payment_status_enum"
    ).drop(
        op.get_bind(),
        checkfirst=True,
    )

    postgresql.ENUM(
        name="payment_method_enum"
    ).drop(
        op.get_bind(),
        checkfirst=True,
    )