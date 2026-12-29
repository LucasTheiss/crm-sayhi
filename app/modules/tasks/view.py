from datetime import UTC, datetime
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    Field,
    model_validator,
)

from app.core.types import Name
from app.modules.tasks.enums import TaskType


def _refuse_number(value: object) -> object:
    # o Pydantic lê número como segundos desde 1970: "20261231" viraria 23/08/1970
    if ":" not in str(value):
        raise ValueError("Informe data, hora e fuso, como em 2026-12-31T15:00:00-03:00")
    return value


def _to_utc(value: datetime) -> datetime:
    try:
        return value.astimezone(UTC)
    except OverflowError:  # em UTC cai no ano 10000: gravada, a lista inteira passaria a dar erro
        raise ValueError("Data fora do limite") from None


# em UTC, como o banco devolve: POST e PATCH respondem igual ao GET
DueAt = Annotated[AwareDatetime, BeforeValidator(_refuse_number), AfterValidator(_to_utc)]


class TaskCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    lead_id: int | None = None
    contact_id: int | None = None
    responsible_user_id: int
    type: TaskType
    text: Name = Field(max_length=255)
    due_at: DueAt

    @model_validator(mode="after")
    def lead_or_contact(self) -> Self:
        if (self.lead_id is None) == (self.contact_id is None):
            raise ValueError("Informe lead_id ou contact_id, só um dos dois")
        return self


class TaskUpdate(BaseModel):
    lead_id: int | None = None
    contact_id: int | None = None
    responsible_user_id: int | None = None
    type: TaskType | None = None
    text: Name | None = Field(default=None, max_length=255)
    due_at: DueAt | None = None
    is_completed: bool | None = None
    result: Name | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def lead_or_contact(self) -> Self:
        if self.lead_id is not None and self.contact_id is not None:
            raise ValueError("Informe lead_id ou contact_id, só um dos dois")
        return self


class TaskView(BaseModel):
    id: int
    company_id: int
    lead_id: int | None
    contact_id: int | None
    responsible_user_id: int
    type: TaskType
    text: str
    due_at: datetime
    is_completed: bool
    result: str | None
