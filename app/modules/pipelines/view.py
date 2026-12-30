from datetime import datetime
from decimal import Decimal
from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.core.types import Name
from app.modules.pipeline_stages.enums import StageType
from app.modules.tasks.enums import TaskType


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


class BoardFilter(BaseModel):
    responsible_user_id: int | None = None
    tag_id: int | None = None
    stage_id: int | None = None  # só essa coluna
    after_lead_id: int | None = None  # os cards que vêm depois desse na coluna

    @model_validator(mode="after")
    def after_lead_in_a_stage(self) -> Self:
        if self.after_lead_id is not None and self.stage_id is None:
            raise ValueError("Informe stage_id junto com after_lead_id")
        return self


class BoardPerson(BaseModel):
    id: int
    name: str


class BoardTag(BaseModel):
    id: int
    name: str
    color: str


class BoardTask(BaseModel):
    id: int
    type: TaskType
    text: str
    due_at: datetime


class BoardLead(BaseModel):
    id: int
    name: str
    price: Decimal | None
    contact: BoardPerson | None
    responsible_user: BoardPerson
    tags: list[BoardTag]
    next_task: BoardTask | None


class BoardStage(BaseModel):
    id: int
    name: str
    color: str
    type: StageType
    lead_count: int
    price_sum: Decimal
    leads: list[BoardLead]
