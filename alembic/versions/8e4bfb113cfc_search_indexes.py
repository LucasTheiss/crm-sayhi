"""search indexes

Revision ID: 8e4bfb113cfc
Revises: 49a6e544ec7b
Create Date: 2026-12-30 01:16:14.334179

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8e4bfb113cfc"
down_revision: str | Sequence[str] | None = "49a6e544ec7b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FOLD = r"lower(regexp_replace(normalize({}, NFD), '[\u0300-\u036f]', '', 'g')) gin_trgm_ops"


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_index(
        "ix_contacts_search",
        "contacts",
        [
            sa.text(FOLD.format("name")),
            sa.text(FOLD.format("email")),
            sa.text("regexp_replace(phone, '[^0-9]', '', 'g') gin_trgm_ops"),
        ],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_leads_search", "leads", [sa.text(FOLD.format("name"))], postgresql_using="gin"
    )


def downgrade() -> None:
    """Downgrade schema."""
    # a extensão fica: outra coisa neste banco pode ter criado ou estar usando
    op.drop_index("ix_leads_search", table_name="leads")
    op.drop_index("ix_contacts_search", table_name="contacts")
