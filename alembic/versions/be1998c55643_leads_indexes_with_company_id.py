"""leads indexes with company_id

Revision ID: be1998c55643
Revises: a98a3b6d89de
Create Date: 2026-12-29 18:36:50.850182

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "be1998c55643"
down_revision: str | Sequence[str] | None = "a98a3b6d89de"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index("ix_leads_stage_id_company_id_id", "leads", ["stage_id", "company_id", "id"])
    op.create_index(
        "ix_leads_contact_id_company_id_id", "leads", ["contact_id", "company_id", "id"]
    )
    op.drop_index("ix_leads_stage_id_id", table_name="leads")
    op.drop_index("ix_leads_contact_id_id", table_name="leads")


def downgrade() -> None:
    """Downgrade schema."""
    op.create_index("ix_leads_contact_id_id", "leads", ["contact_id", "id"])
    op.create_index("ix_leads_stage_id_id", "leads", ["stage_id", "id"])
    op.drop_index("ix_leads_contact_id_company_id_id", table_name="leads")
    op.drop_index("ix_leads_stage_id_company_id_id", table_name="leads")
