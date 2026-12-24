"""contacts

Revision ID: e7e22eea2cb2
Revises: 4b7b32bc83c8
Create Date: 2026-12-24 04:46:26.455296

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "e7e22eea2cb2"
down_revision: str | Sequence[str] | None = "4b7b32bc83c8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Falha se a tabela já tiver linha. Nenhuma rota gravou nela, por isso NOT NULL sem default.
    op.add_column("contacts", sa.Column("company_id", sa.Integer(), nullable=False))
    op.add_column("contacts", sa.Column("responsible_user_id", sa.Integer(), nullable=False))
    op.add_column("contacts", sa.Column("name", sa.String(length=200), nullable=False))
    op.add_column("contacts", sa.Column("phone", sa.String(length=30), nullable=True))
    op.add_column("contacts", sa.Column("email", sa.String(length=320), nullable=True))
    op.add_column("contacts", sa.Column("custom_fields", postgresql.JSONB(), nullable=False))
    op.add_column(
        "contacts",
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "ix_contacts_custom_fields", "contacts", ["custom_fields"], postgresql_using="gin"
    )
    op.create_foreign_key("fk_contacts_company_id", "contacts", "companies", ["company_id"], ["id"])
    op.create_foreign_key(
        "fk_contacts_responsible_user_id", "contacts", "users", ["responsible_user_id"], ["id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_contacts_responsible_user_id", "contacts", type_="foreignkey")
    op.drop_constraint("fk_contacts_company_id", "contacts", type_="foreignkey")
    op.drop_index("ix_contacts_custom_fields", table_name="contacts")
    op.drop_column("contacts", "created_at")
    op.drop_column("contacts", "custom_fields")
    op.drop_column("contacts", "email")
    op.drop_column("contacts", "phone")
    op.drop_column("contacts", "name")
    op.drop_column("contacts", "responsible_user_id")
    op.drop_column("contacts", "company_id")
