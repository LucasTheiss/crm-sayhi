"""leads sort

Revision ID: 88714651b7e7
Revises: 8e4bfb113cfc
Create Date: 2026-12-30 05:20:49.089566

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "88714651b7e7"
down_revision: str | Sequence[str] | None = "8e4bfb113cfc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("leads", sa.Column("sort", sa.Numeric(), nullable=True))
    # a ordem de hoje: o mais novo em cima
    op.execute("UPDATE leads SET sort = id")
    op.alter_column("leads", "sort", existing_type=sa.Numeric(), nullable=False)
    op.create_index(
        "ix_leads_stage_id_company_id_sort_id", "leads", ["stage_id", "company_id", "sort", "id"]
    )
    op.drop_index("ix_leads_stage_id_company_id_id", table_name="leads")


def downgrade() -> None:
    """Downgrade schema."""
    op.create_index("ix_leads_stage_id_company_id_id", "leads", ["stage_id", "company_id", "id"])
    op.drop_index("ix_leads_stage_id_company_id_sort_id", table_name="leads")
    op.drop_column("leads", "sort")
