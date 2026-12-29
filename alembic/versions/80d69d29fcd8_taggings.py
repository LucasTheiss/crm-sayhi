"""taggings

Revision ID: 80d69d29fcd8
Revises: 54b8a680a63d
Create Date: 2026-12-29 18:50:29.207711

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "80d69d29fcd8"
down_revision: str | Sequence[str] | None = "54b8a680a63d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "taggings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.Column("lead_id", sa.Integer(), nullable=True),
        sa.Column("contact_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("(lead_id IS NULL) <> (contact_id IS NULL)", name="ck_taggings_target"),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["tags.id"], name="fk_taggings_tag_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"], ["leads.id"], name="fk_taggings_lead_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], name="fk_taggings_contact_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lead_id", "tag_id", name="uq_taggings_lead_id_tag_id"),
        sa.UniqueConstraint("contact_id", "tag_id", name="uq_taggings_contact_id_tag_id"),
    )
    op.create_index("ix_taggings_tag_id", "taggings", ["tag_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("taggings")
