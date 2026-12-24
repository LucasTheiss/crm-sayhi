"""companies name case insensitive

Revision ID: c8d204b6f1a9
Revises: a3c91f5e7b24
Create Date: 2026-12-24 03:58:24.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c8d204b6f1a9"
down_revision: str | Sequence[str] | None = "a3c91f5e7b24"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Falha se já houver nomes que só mudam na maiúscula: junte ou renomeie antes.
    op.create_index("uq_companies_name_lower", "companies", [sa.text("lower(name)")], unique=True)
    op.drop_constraint("companies_name_key", "companies", type_="unique")


def downgrade() -> None:
    """Downgrade schema."""
    op.create_unique_constraint("companies_name_key", "companies", ["name"])
    op.drop_index("uq_companies_name_lower", table_name="companies")
