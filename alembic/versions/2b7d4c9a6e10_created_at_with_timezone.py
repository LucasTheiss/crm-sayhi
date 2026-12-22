"""created_at with timezone

Revision ID: 2b7d4c9a6e10
Revises: e09433c1cdc2
Create Date: 2026-12-22 12:10:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2b7d4c9a6e10"
down_revision: str | Sequence[str] | None = "e09433c1cdc2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # as datas antigas foram gravadas com a hora do contêiner, que é UTC
    for table in ("users", "companies"):
        op.alter_column(
            table,
            "created_at",
            existing_type=sa.DateTime(),
            type_=sa.DateTime(timezone=True),
            existing_nullable=False,
            server_default=sa.func.now(),
            postgresql_using="created_at AT TIME ZONE 'UTC'",
        )


def downgrade() -> None:
    """Downgrade schema."""
    for table in ("users", "companies"):
        op.alter_column(
            table,
            "created_at",
            existing_type=sa.DateTime(timezone=True),
            type_=sa.DateTime(),
            existing_nullable=False,
            server_default=None,
            postgresql_using="created_at AT TIME ZONE 'UTC'",
        )
