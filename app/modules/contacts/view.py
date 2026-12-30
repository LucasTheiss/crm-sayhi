from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field

from app.core.types import Email, Name, NullIfBlank
from app.modules.custom_fields.view import CustomValues


class ContactCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    responsible_user_id: int
    name: Name = Field(max_length=200)
    phone: Annotated[str | None, NullIfBlank] = Field(default=None, max_length=30)
    email: Annotated[Email | None, NullIfBlank] = None
    custom_fields: CustomValues = {}


class ContactUpdate(BaseModel):
    responsible_user_id: int | None = None
    name: Name | None = Field(default=None, max_length=200)
    phone: Annotated[str | None, NullIfBlank] = Field(default=None, max_length=30)
    email: Annotated[Email | None, NullIfBlank] = None
    custom_fields: CustomValues | None = None


class ContactView(BaseModel):
    id: int
    company_id: int
    responsible_user_id: int
    name: str
    phone: str | None
    email: str | None
    custom_fields: dict[str, Any]
    created_at: datetime
