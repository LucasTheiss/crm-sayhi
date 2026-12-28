from pydantic import BaseModel, Field

from app.core.types import Name


class PipelineCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    name: Name = Field(max_length=100)
    is_pinned: bool = False


class PipelineUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=100)
    is_pinned: bool | None = None


class PipelineOrder(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    pipeline_ids: list[int]


class PipelineView(BaseModel):
    id: int
    company_id: int
    name: str
    sort: int
    is_pinned: bool
