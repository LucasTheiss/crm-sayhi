from pydantic import BaseModel, Field

from app.core.types import Name


class LossReasonCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    name: Name = Field(max_length=100)


class LossReasonUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=100)


class LossReasonView(BaseModel):
    id: int
    company_id: int
    name: str
