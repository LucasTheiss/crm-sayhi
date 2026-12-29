"""tasks result nullable and indexes

Revision ID: a98a3b6d89de
Revises: f5f5f9fde4ce
Create Date: 2026-12-29 18:04:06.891429

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a98a3b6d89de"
down_revision: str | Sequence[str] | None = "f5f5f9fde4ce"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("tasks", "result", existing_type=sa.String(length=255), nullable=True)
    op.create_index(
        "ix_tasks_company_id_due_at_id_is_completed",
        "tasks",
        ["company_id", "due_at", "id", "is_completed"],
    )
    op.create_index(
        "ix_tasks_lead_id_company_id_due_at_id",
        "tasks",
        ["lead_id", "company_id", "due_at", "id"],
        postgresql_where="lead_id IS NOT NULL",
    )
    op.create_index(
        "ix_tasks_contact_id_company_id_due_at_id",
        "tasks",
        ["contact_id", "company_id", "due_at", "id"],
        postgresql_where="contact_id IS NOT NULL",
    )
    op.create_index(
        "ix_tasks_responsible_user_id_company_id_due_at_id",
        "tasks",
        ["responsible_user_id", "company_id", "due_at", "id"],
        postgresql_where="NOT is_completed",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_tasks_responsible_user_id_company_id_due_at_id", table_name="tasks")
    op.drop_index("ix_tasks_contact_id_company_id_due_at_id", table_name="tasks")
    op.drop_index("ix_tasks_lead_id_company_id_due_at_id", table_name="tasks")
    op.drop_index("ix_tasks_company_id_due_at_id_is_completed", table_name="tasks")
    # tarefa sem resultado volta a ter texto vazio, como antes: com nulo, o NOT NULL falha
    op.execute("UPDATE tasks SET result = '' WHERE result IS NULL")
    op.alter_column("tasks", "result", existing_type=sa.String(length=255), nullable=False)
