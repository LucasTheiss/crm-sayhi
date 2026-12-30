from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, column, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.search import fold


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (
        # id no fim: a lista já sai do índice na ordem, do mais novo para o mais antigo
        Index("ix_leads_company_id_id", "company_id", "id"),
        # company_id no meio: sem ele, o plano genérico lê o índice da empresa inteira, 10 ms
        # em vez de 0,7 ms com 100 mil leads
        Index("ix_leads_stage_id_company_id_sort_id", "stage_id", "company_id", "sort", "id"),
        Index("ix_leads_contact_id_company_id_id", "contact_id", "company_id", "id"),
        Index("ix_leads_custom_fields", "custom_fields", postgresql_using="gin"),
        Index(
            "ix_leads_search",
            fold(column("name")).label("name"),
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ).ddl_if(dialect="postgresql"),  # o SQLite dos testes não tem essas funções
    )
    # o UPDATE já devolve updated_at: reler depois do commit daria 500 se excluíssem a linha
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    pipeline_id: Mapped[int] = mapped_column(ForeignKey("pipelines.id"))
    stage_id: Mapped[int] = mapped_column(ForeignKey("pipeline_stages.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    loss_reason_id: Mapped[int | None] = mapped_column(ForeignKey("loss_reasons.id"))
    name: Mapped[str] = mapped_column(String(200))
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # ordem na etapa, maior em cima. Sem precisão: cada card solto no mesmo vão soma uma casa
    sort: Mapped[Decimal] = mapped_column(Numeric)
    custom_fields: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
