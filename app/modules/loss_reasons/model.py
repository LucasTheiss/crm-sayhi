from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class LossReason(Base):
    __tablename__ = "loss_reasons"
    __table_args__ = (
        Index(
            "uq_loss_reasons_company_id_name_lower", "company_id", text("lower(name)"), unique=True
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(100))
