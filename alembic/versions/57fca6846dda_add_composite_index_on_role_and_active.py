"""add composite index on role and active

Revision ID: 57fca6846dda
Revises: 559192898d7c
Create Date: 2026-05-08 07:01:19.993877

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '57fca6846dda'
down_revision: Union[str, Sequence[str], None] = '559192898d7c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "ix_users_role_active",
        "users",
        ["role", "active"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_users_role_active", table_name="users")
