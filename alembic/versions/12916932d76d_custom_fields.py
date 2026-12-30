"""custom fields

Revision ID: 12916932d76d
Revises: 02e1d434a0b5
Create Date: 2026-12-29 20:35:05.462237

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "12916932d76d"
down_revision: str | Sequence[str] | None = "02e1d434a0b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "custom_fields",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column(
            "entity_type",
            sa.Enum(
                "lead",
                "contact",
                name="custom_field_entity_type",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "text",
                "textarea",
                "number",
                "date",
                "checkbox",
                "select",
                "multiselect",
                "url",
                name="custom_field_type",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("options", postgresql.JSONB(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name="fk_custom_fields_company_id"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_custom_fields_company_id_entity_type_name_lower",
        "custom_fields",
        ["company_id", "entity_type", sa.text("lower(name)")],
        unique=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("custom_fields")
    # sem a definição o valor não diz nada, e subir de novo daria o mesmo id a outro campo
    for table in ("leads", "contacts"):
        op.execute(f"UPDATE {table} SET custom_fields = '{{}}' WHERE custom_fields <> '{{}}'")
