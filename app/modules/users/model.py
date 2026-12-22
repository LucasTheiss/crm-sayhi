import secrets
from datetime import datetime

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_hasher = PasswordHasher()

# Senha que ninguém sabe: login com e-mail inexistente gasta o mesmo tempo que um real.
UNKNOWN_USER_HASH = _hasher.hash(secrets.token_urlsafe())


class User(Base):
    __tablename__ = "users"

    def __init__(self, *, password: str | None = None, **kwargs):
        super().__init__(**kwargs)
        if password is not None:
            self.set_password(password)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(5), default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
    password_hash: Mapped[str] = mapped_column(String(255))

    def set_password(self, password: str) -> None:
        self.password_hash = _hasher.hash(password)

    def verify_password(self, password: str) -> bool:
        try:
            _hasher.verify(self.password_hash, password)
        except (VerifyMismatchError, InvalidHashError):
            return False
        return True
