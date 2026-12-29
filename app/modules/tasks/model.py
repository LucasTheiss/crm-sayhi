from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.modules.tasks.enums import TaskType


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("(lead_id IS NULL) <> (contact_id IS NULL)", name="ck_tasks_target"),
        # due_at e id: a lista já sai do índice na ordem. is_completed no fim: listar as abertas
        # pula no próprio índice as concluídas, que são as mais antigas e vêm antes
        Index(
            "ix_tasks_company_id_due_at_id_is_completed",
            "company_id",
            "due_at",
            "id",
            "is_completed",
        ),
        # company_id no meio: sem ele, o plano genérico cruza com o índice da empresa inteira, 5 ms
        # em vez de 0,6 ms com 100 mil tarefas
        Index(
            "ix_tasks_lead_id_company_id_due_at_id",
            "lead_id",
            "company_id",
            "due_at",
            "id",
            postgresql_where="lead_id IS NOT NULL",
        ),
        Index(
            "ix_tasks_contact_id_company_id_due_at_id",
            "contact_id",
            "company_id",
            "due_at",
            "id",
            postgresql_where="contact_id IS NOT NULL",
        ),
        Index(
            "ix_tasks_responsible_user_id_company_id_due_at_id",
            "responsible_user_id",
            "company_id",
            "due_at",
            "id",
            postgresql_where="NOT is_completed",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), nullable=False)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"))
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[TaskType] = mapped_column(
        SQLAlchemyEnum(
            TaskType,
            name="task_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda e: [m.value for m in e],
        )
    )
    text: Mapped[str] = mapped_column(String(255))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_completed: Mapped[bool] = mapped_column(Boolean)
    result: Mapped[str | None] = mapped_column(String(255))
