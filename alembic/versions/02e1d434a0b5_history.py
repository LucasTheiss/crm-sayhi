"""history

Revision ID: 02e1d434a0b5
Revises: 80d69d29fcd8
Create Date: 2026-12-29 19:34:07.410314

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "02e1d434a0b5"
down_revision: str | Sequence[str] | None = "80d69d29fcd8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "history",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("lead_id", sa.Integer(), nullable=True),
        sa.Column("contact_id", sa.Integer(), nullable=True),
        sa.Column("author_id", sa.Integer(), nullable=True),
        sa.Column(
            "type",
            sa.Enum(
                "comment",
                "created",
                "updated",
                "deleted",
                "stage_changed",
                "price_changed",
                "responsible_changed",
                "contact_changed",
                "task_completed",
                name="history_type",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(lead_id IS NULL) <> (contact_id IS NULL)"
            " OR (lead_id IS NULL AND type IN ('created', 'updated', 'deleted'))",
            name="ck_history_target",
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_history_company_id"),
        sa.ForeignKeyConstraint(
            ["lead_id"], ["leads.id"], name="fk_history_lead_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], name="fk_history_contact_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], name="fk_history_author_id"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_history_lead_id_company_id_id",
        "history",
        ["lead_id", "company_id", "id"],
        postgresql_where="lead_id IS NOT NULL",
    )
    op.create_index(
        "ix_history_contact_id_company_id_id",
        "history",
        ["contact_id", "company_id", "id"],
        postgresql_where="contact_id IS NOT NULL",
    )
    op.create_index(
        "ix_history_company_id_id",
        "history",
        ["company_id", "id"],
        postgresql_where="coalesce(lead_id, contact_id) IS NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("history")
