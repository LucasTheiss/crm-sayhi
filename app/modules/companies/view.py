from datetime import datetime

from pydantic import BaseModel, Field


class CompanyView(BaseModel):
    id: int
    name: str
    created_at: datetime

class CompanyCreate(BaseModel):
    name: str = Field(default=None, min_length=1, max_length=255)

class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)