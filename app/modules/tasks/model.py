from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Enum as SQLAlchemyEnum

from app.core.database import Base
from app.modules.tasks.enums import TaskType

class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), nullable=False)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"))
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id"))
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[TaskType] = mapped_column(
        SQLAlchemyEnum(
            TaskType,
            name="task_type",
            native_enum=False,
            create_constraint=True
        )
    )
    text: Mapped[str] = mapped_column(String(255))
    due_at: Mapped[datetime] = mapped_column(DateTime)
    is_completed: Mapped[bool] = mapped_column(Boolean)
    result: Mapped[str] = mapped_column(String(255))