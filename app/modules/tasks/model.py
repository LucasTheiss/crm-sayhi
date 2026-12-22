from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.modules.tasks.enums import TaskType


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("(lead_id IS NULL) <> (contact_id IS NULL)", name="ck_tasks_target"),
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
    result: Mapped[str] = mapped_column(String(255))
