from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Deal(Base):
    __tablename__ = "deals"

    id: Mapped[int] = mapped_column(primary_key=True)
