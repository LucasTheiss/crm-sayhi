"""users is_active

Revision ID: a3c91f5e7b24
Revises: 56e973f0d260
Create Date: 2026-12-24 03:58:24.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3c91f5e7b24"
down_revision: str | Sequence[str] | None = "56e973f0d260"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users", sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "is_active")
