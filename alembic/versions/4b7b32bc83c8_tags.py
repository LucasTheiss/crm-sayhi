"""tags

Revision ID: 4b7b32bc83c8
Revises: 9d1e4a7c2b35
Create Date: 2026-12-24 04:33:52.373309

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4b7b32bc83c8"
down_revision: str | Sequence[str] | None = "9d1e4a7c2b35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_tags_company_id"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "name", name="uq_tags_company_id_name"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("tags")
