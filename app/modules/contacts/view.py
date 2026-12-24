from datetime import datetime

from pydantic import BaseModel, Field

from app.core.types import Email, Name


class ContactCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    responsible_user_id: int
    name: Name = Field(max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    email: Email | None = None


class ContactUpdate(BaseModel):
    responsible_user_id: int | None = None
    name: Name | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    email: Email | None = None


class ContactView(BaseModel):
    id: int
    company_id: int
    responsible_user_id: int
    name: str
    phone: str | None
    email: str | None
    created_at: datetime
