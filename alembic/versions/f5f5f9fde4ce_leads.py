"""leads

Revision ID: f5f5f9fde4ce
Revises: a4f253b37e79
Create Date: 2026-12-28 18:25:44.129032

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "f5f5f9fde4ce"
down_revision: str | Sequence[str] | None = "a4f253b37e79"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Falha se a tabela já tiver linha. Nenhuma rota gravou nela, por isso NOT NULL sem default.
    op.add_column("leads", sa.Column("company_id", sa.Integer(), nullable=False))
    op.add_column("leads", sa.Column("pipeline_id", sa.Integer(), nullable=False))
    op.add_column("leads", sa.Column("stage_id", sa.Integer(), nullable=False))
    op.add_column("leads", sa.Column("contact_id", sa.Integer(), nullable=True))
    op.add_column("leads", sa.Column("responsible_user_id", sa.Integer(), nullable=False))
    op.add_column("leads", sa.Column("loss_reason_id", sa.Integer(), nullable=True))
    op.add_column("leads", sa.Column("name", sa.String(length=200), nullable=False))
    op.add_column("leads", sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=True))
    op.add_column("leads", sa.Column("custom_fields", postgresql.JSONB(), nullable=False))
    op.add_column("leads", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "leads",
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.add_column(
        "leads",
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_leads_company_id_id", "leads", ["company_id", "id"])
    op.create_index("ix_leads_stage_id_id", "leads", ["stage_id", "id"])
    op.create_index("ix_leads_contact_id_id", "leads", ["contact_id", "id"])
    op.create_index("ix_leads_custom_fields", "leads", ["custom_fields"], postgresql_using="gin")
    op.create_foreign_key("fk_leads_company_id", "leads", "companies", ["company_id"], ["id"])
    # Funil antes de etapa: o Postgres confere e trava as FKs na ordem em que foram criadas, e
    # excluir um funil trava o funil e depois as etapas. Ao contrário, criar lead enquanto o
    # funil é excluído dá deadlock.
    op.create_foreign_key("fk_leads_pipeline_id", "leads", "pipelines", ["pipeline_id"], ["id"])
    op.create_foreign_key("fk_leads_stage_id", "leads", "pipeline_stages", ["stage_id"], ["id"])
    op.create_foreign_key("fk_leads_contact_id", "leads", "contacts", ["contact_id"], ["id"])
    op.create_foreign_key(
        "fk_leads_responsible_user_id", "leads", "users", ["responsible_user_id"], ["id"]
    )
    op.create_foreign_key(
        "fk_leads_loss_reason_id", "leads", "loss_reasons", ["loss_reason_id"], ["id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_leads_loss_reason_id", "leads", type_="foreignkey")
    op.drop_constraint("fk_leads_responsible_user_id", "leads", type_="foreignkey")
    op.drop_constraint("fk_leads_contact_id", "leads", type_="foreignkey")
    op.drop_constraint("fk_leads_stage_id", "leads", type_="foreignkey")
    op.drop_constraint("fk_leads_pipeline_id", "leads", type_="foreignkey")
    op.drop_constraint("fk_leads_company_id", "leads", type_="foreignkey")
    op.drop_index("ix_leads_custom_fields", table_name="leads")
    op.drop_index("ix_leads_contact_id_id", table_name="leads")
    op.drop_index("ix_leads_stage_id_id", table_name="leads")
    op.drop_index("ix_leads_company_id_id", table_name="leads")
    op.drop_column("leads", "updated_at")
    op.drop_column("leads", "created_at")
    op.drop_column("leads", "closed_at")
    op.drop_column("leads", "custom_fields")
    op.drop_column("leads", "price")
    op.drop_column("leads", "name")
    op.drop_column("leads", "loss_reason_id")
    op.drop_column("leads", "responsible_user_id")
    op.drop_column("leads", "contact_id")
    op.drop_column("leads", "stage_id")
    op.drop_column("leads", "pipeline_id")
    op.drop_column("leads", "company_id")
