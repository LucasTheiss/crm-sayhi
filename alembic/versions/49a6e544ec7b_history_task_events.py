"""history task events

Revision ID: 49a6e544ec7b
Revises: 12916932d76d
Create Date: 2026-12-29 23:16:07.302085

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "49a6e544ec7b"
down_revision: str | Sequence[str] | None = "12916932d76d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = (
    "'comment', 'created', 'updated', 'deleted', 'stage_changed', 'price_changed',"
    " 'responsible_changed', 'contact_changed', 'task_completed'"
)
# O nome que o CHECK antigo aceita. Na linha do tempo de um lead ou contato ninguém mais usa os
# dois, então descer não perde evento e subir de novo desfaz a troca
RENAMED = {"task_changed": "updated", "task_deleted": "deleted"}


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint("history_type", "history", type_="check")
    for new, old in RENAMED.items():
        op.execute(
            f"UPDATE history SET type = '{new}'"
            f" WHERE type = '{old}' AND coalesce(lead_id, contact_id) IS NOT NULL"
        )
    op.create_check_constraint(
        "history_type", "history", f"type IN ({BEFORE}, 'task_changed', 'task_deleted')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("history_type", "history", type_="check")
    for new, old in RENAMED.items():
        op.execute(f"UPDATE history SET type = '{old}' WHERE type = '{new}'")
    op.create_check_constraint("history_type", "history", f"type IN ({BEFORE})")
