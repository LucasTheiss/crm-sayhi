"""unique names case insensitive

Revision ID: 54b8a680a63d
Revises: be1998c55643
Create Date: 2026-12-29 18:46:05.342107

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "54b8a680a63d"
down_revision: str | Sequence[str] | None = "be1998c55643"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Falha se a empresa já tiver nomes que só mudam na maiúscula: junte ou renomeie antes.
    op.create_index(
        "uq_tags_company_id_name_lower",
        "tags",
        ["company_id", sa.text("lower(name)")],
        unique=True,
    )
    op.drop_constraint("uq_tags_company_id_name", "tags", type_="unique")
    op.create_index(
        "uq_loss_reasons_company_id_name_lower",
        "loss_reasons",
        ["company_id", sa.text("lower(name)")],
        unique=True,
    )
    op.drop_constraint("uq_loss_reasons_company_id_name", "loss_reasons", type_="unique")


def downgrade() -> None:
    """Downgrade schema."""
    op.create_unique_constraint(
        "uq_loss_reasons_company_id_name", "loss_reasons", ["company_id", "name"]
    )
    op.drop_index("uq_loss_reasons_company_id_name_lower", table_name="loss_reasons")
    op.create_unique_constraint("uq_tags_company_id_name", "tags", ["company_id", "name"])
    op.drop_index("uq_tags_company_id_name_lower", table_name="tags")
