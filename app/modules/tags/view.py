from pydantic import BaseModel, Field

from app.core.types import Name

HEX_COLOR = r"^#[0-9a-fA-F]{6}$"


class TagCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    name: Name = Field(max_length=100)
    color: str = Field(pattern=HEX_COLOR)


class TagUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=100)
    color: str | None = Field(default=None, pattern=HEX_COLOR)


class TagView(BaseModel):
    id: int
    company_id: int
    name: str
    color: str
