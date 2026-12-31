"""create authentication users table

Revision ID: 5f237df51748
Revises: 7f9828922039
Create Date: 2026-12-30 18:32:46.979316

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '5f237df51748'
down_revision: Union[str, Sequence[str], None] = '7f9828922039'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    user_role_enum = postgresql.ENUM(
        "ADMIN",
        "SUPPORT_AGENT",
        "AI_AGENT",
        name="user_role_enum",
        create_type=False,
    )

    user_role_enum.create(
        op.get_bind(),
        checkfirst=True,
    )

    op.create_table(
        "users",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "full_name",
            sa.String(length=150),
            nullable=False,
        ),

        sa.Column(
            "email",
            sa.String(length=255),
            nullable=False,
        ),

        sa.Column(
            "password_hash",
            sa.String(length=255),
            nullable=False,
        ),

        sa.Column(
            "role",
            user_role_enum,
            nullable=False,
        ),

        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),

        sa.Column(
            "token_version",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),

        sa.Column(
            "last_login_at",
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

        sa.UniqueConstraint(
            "email",
        ),
    )

    op.create_index(
        "ix_users_role",
        "users",
        ["role"],
        unique=False,
    )

def downgrade() -> None:

    op.drop_index(
        "ix_users_role",
        table_name="users",
    )

    op.drop_table(
        "users"
    )

    postgresql.ENUM(
        name="user_role_enum",
    ).drop(
        op.get_bind(),
        checkfirst=True,
    )