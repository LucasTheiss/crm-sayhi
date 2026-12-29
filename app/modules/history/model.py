from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.core.database import Base
from app.modules.history.enums import HistoryType
from app.modules.users.model import User


class History(Base):
    __tablename__ = "history"
    __table_args__ = (
        # sem lead nem contato é evento da empresa, e só esses tipos podem ser
        CheckConstraint(
            "(lead_id IS NULL) <> (contact_id IS NULL)"
            " OR (lead_id IS NULL AND type IN ('created', 'updated', 'deleted'))",
            name="ck_history_target",
        ),
        # um índice por lista, com o id no fim: ela já sai na ordem, da mais nova para a mais antiga
        Index(
            "ix_history_lead_id_company_id_id",
            "lead_id",
            "company_id",
            "id",
            postgresql_where="lead_id IS NOT NULL",
        ),
        Index(
            "ix_history_contact_id_company_id_id",
            "contact_id",
            "company_id",
            "id",
            postgresql_where="contact_id IS NOT NULL",
        ),
        # coalesce, e a consulta igual: com dois IS NULL o planejador erra a conta e varre a chave
        # primária, 185 ms em vez de 0,03 ms com 900 mil eventos de lead por cima
        Index(
            "ix_history_company_id_id",
            "company_id",
            "id",
            postgresql_where="coalesce(lead_id, contact_id) IS NULL",
        ),
    )

    # o SQLite dos testes só numera sozinho a chave que é Integer
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"))
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    type: Mapped[HistoryType] = mapped_column(
        Enum(
            HistoryType,
            name="history_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda e: [m.value for m in e],
        )
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # vem na mesma consulta. expire_on_flush=False: reler depois do commit daria 500 se
    # excluíssem a linha
    author_name: Mapped[str | None] = column_property(
        select(User.name).where(User.id == author_id).scalar_subquery(), expire_on_flush=False
    )
