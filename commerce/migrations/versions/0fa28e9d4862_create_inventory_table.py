from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0fa28e9d4862'
down_revision: Union[str, Sequence[str], None] = '468f863a6ab9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_table(
        "inventory",

        sa.Column(
            "id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "product_id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "stock_quantity",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),

        sa.Column(
            "reserved_quantity",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),

        sa.Column(
            "reorder_level",
            sa.Integer(),
            server_default=sa.text("5"),
            nullable=False,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.CheckConstraint(
            "stock_quantity >= 0",
            name="ck_inventory_stock_non_negative",
        ),

        sa.CheckConstraint(
            "reserved_quantity >= 0",
            name="ck_inventory_reserved_non_negative",
        ),

        sa.CheckConstraint(
            "reserved_quantity <= stock_quantity",
            name="ck_inventory_reserved_within_stock",
        ),

        sa.CheckConstraint(
            "reorder_level >= 0",
            name="ck_inventory_reorder_non_negative",
        ),

        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="RESTRICT",
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint("product_id"),
    )


def downgrade() -> None:

    op.drop_table("inventory")