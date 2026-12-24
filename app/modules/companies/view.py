from datetime import datetime

from pydantic import BaseModel, Field

from app.core.types import Name


class CompanyView(BaseModel):
    id: int
    name: str
    created_at: datetime


class CompanyCreate(BaseModel):
    name: Name = Field(max_length=255)


class CompanyUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=255)
