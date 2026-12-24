"""contacts unique email

Revision ID: e8416daf2809
Revises: e7e22eea2cb2
Create Date: 2026-12-24 19:33:55.836761

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e8416daf2809"
down_revision: str | Sequence[str] | None = "e7e22eea2cb2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Falha se já houver e-mail repetido na mesma empresa. A API só grava em minúscula, por isso
    # não precisa de lower(). O índice também serve à lista: começa por company_id.
    op.create_unique_constraint("uq_contacts_company_id_email", "contacts", ["company_id", "email"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("uq_contacts_company_id_email", "contacts", type_="unique")
