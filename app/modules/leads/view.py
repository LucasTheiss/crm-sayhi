from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Self

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.core.types import Name, NullIfBlank
from app.modules.custom_fields.view import CustomValues

# 1500 vira 1500.00 e -0 vira 0.00, como o banco devolve: POST e PATCH respondem igual ao GET
Price = Annotated[
    Decimal,
    Field(ge=0, max_digits=12, decimal_places=2),
    AfterValidator(lambda price: abs(price).quantize(Decimal("0.01"))),
]


class LeadCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    pipeline_id: Annotated[int | None, NullIfBlank] = None
    stage_id: Annotated[int | None, NullIfBlank] = None
    contact_id: Annotated[int | None, NullIfBlank] = None
    responsible_user_id: int
    loss_reason_id: Annotated[int | None, NullIfBlank] = None
    name: Name = Field(max_length=200)
    price: Annotated[Price | None, NullIfBlank] = None
    custom_fields: CustomValues = {}

    @model_validator(mode="after")
    def stage_or_pipeline(self) -> Self:
        if (self.stage_id is None) == (self.pipeline_id is None):
            raise ValueError("Informe stage_id ou pipeline_id, só um dos dois")
        return self


class LeadUpdate(BaseModel):
    stage_id: int | None = None
    after_lead_id: int | None = None  # o card de cima; nulo é o topo, e omitido não mexe na ordem
    contact_id: Annotated[int | None, NullIfBlank] = None
    responsible_user_id: int | None = None
    loss_reason_id: Annotated[int | None, NullIfBlank] = None
    name: Name | None = Field(default=None, max_length=200)
    price: Annotated[Price | None, NullIfBlank] = None
    custom_fields: CustomValues | None = None


class LeadView(BaseModel):
    id: int
    company_id: int
    pipeline_id: int
    stage_id: int
    contact_id: int | None
    responsible_user_id: int
    loss_reason_id: int | None
    name: str
    price: Decimal | None
    custom_fields: dict[str, Any]
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LeadListView(LeadView):
    contact_name: str | None
