from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, column, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.search import digits, fold


class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        UniqueConstraint("company_id", "email", name="uq_contacts_company_id_email"),
        Index("ix_contacts_custom_fields", "custom_fields", postgresql_using="gin"),
        Index(
            "ix_contacts_search",
            fold(column("name")).label("name"),
            fold(column("email")).label("email"),
            digits(column("phone")).label("phone"),
            postgresql_using="gin",
            postgresql_ops=dict.fromkeys(("name", "email", "phone"), "gin_trgm_ops"),
        ).ddl_if(dialect="postgresql"),  # o SQLite dos testes não tem essas funções
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(320))
    custom_fields: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
