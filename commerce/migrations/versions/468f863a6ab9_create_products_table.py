
"""create products table"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '468f863a6ab9'
down_revision: Union[str, Sequence[str], None] = '4435b2f78db1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:

    op.create_table(
        "products",

        sa.Column(
            "id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "product_code",
            sa.String(length=30),
            nullable=False,
        ),

        sa.Column(
            "name",
            sa.String(length=200),
            nullable=False,
        ),

        sa.Column(
            "description",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "category",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "price",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
        ),

        sa.Column(
            "currency",
            sa.String(length=3),
            server_default="INR",
            nullable=False,
        ),

        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE",
                "INACTIVE",
                "DISCONTINUED",
                name="product_status",
            ),
            server_default="ACTIVE",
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
            "price >= 0",
            name="ck_products_price_non_negative",
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint("product_code"),
    )

    op.create_index(
        op.f("ix_products_category"),
        "products",
        ["category"],
        unique=False,
    )

    op.create_index(
        op.f("ix_products_status"),
        "products",
        ["status"],
        unique=False,
    )


def downgrade() -> None:

    op.drop_index(
        op.f("ix_products_status"),
        table_name="products",
    )

    op.drop_index(
        op.f("ix_products_category"),
        table_name="products",
    )

    op.drop_table("products")

    sa.Enum(
        "ACTIVE",
        "INACTIVE",
        "DISCONTINUED",
        name="product_status",
    ).drop(
        op.get_bind(),
        checkfirst=True,
    )
