from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class LossReason(Base):
    __tablename__ = "loss_reasons"
    __table_args__ = (
        UniqueConstraint("company_id", "name", name="uq_loss_reasons_company_id_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(100))
