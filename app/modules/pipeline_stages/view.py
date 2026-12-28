from pydantic import BaseModel, Field

from app.core.types import HEX_COLOR, Name
from app.modules.pipeline_stages.enums import StageType


class PipelineStageCreate(BaseModel):
    pipeline_id: int
    name: Name = Field(max_length=100)
    color: str = Field(pattern=HEX_COLOR)


class PipelineStageUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=100)
    color: str | None = Field(default=None, pattern=HEX_COLOR)


class PipelineStageOrder(BaseModel):
    pipeline_id: int
    stage_ids: list[int]


class PipelineStageView(BaseModel):
    id: int
    pipeline_id: int
    name: str
    color: str
    sort: int
    type: StageType
