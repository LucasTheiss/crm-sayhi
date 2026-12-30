from typing import Annotated, Any, Self

from pydantic import BaseModel, Field, model_validator

from app.core.types import Name, NullIfBlank
from app.modules.custom_fields.enums import WITH_OPTIONS, CustomFieldType, EntityType

MAX_OPTIONS = 100

OptionName = Annotated[Name, Field(max_length=100)]
# Os valores no body de lead e de contato, pelo id do campo: {"12": "Google"}. O teto é porque cada
# chave vira um parâmetro da consulta, e com 65536 o Postgres recusa e daria 500.
CustomValues = Annotated[dict[str, Annotated[Any, NullIfBlank]], Field(max_length=1000)]


# a integração acha a opção pelo nome: com duas iguais, não saberia qual gravar
def _refuse_repeated(names: list[str]) -> None:
    if len({name.lower() for name in names}) < len(names):
        raise ValueError("Há duas opções com o mesmo nome")


class CustomFieldCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    entity_type: EntityType
    name: Name = Field(max_length=100)
    type: CustomFieldType
    options: list[OptionName] = Field(default=[], max_length=MAX_OPTIONS)
    required: bool = False

    @model_validator(mode="after")
    def check_options(self) -> Self:
        if bool(self.options) != (self.type in WITH_OPTIONS):
            raise ValueError("Informe options em select e multiselect, e só neles")
        _refuse_repeated(self.options)
        return self


class OptionUpdate(BaseModel):
    id: int | None = None  # sem id é opção nova
    name: OptionName


class CustomFieldUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=100)
    # a lista inteira, na ordem nova: a opção que faltar sai do campo
    options: list[OptionUpdate] | None = Field(default=None, min_length=1, max_length=MAX_OPTIONS)
    required: bool | None = None

    @model_validator(mode="after")
    def check_options(self) -> Self:
        _refuse_repeated([option.name for option in self.options or []])
        return self


class CustomFieldOrder(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    entity_type: EntityType
    custom_field_ids: list[int]


class OptionView(BaseModel):
    id: int
    name: str


class CustomFieldView(BaseModel):
    id: int
    company_id: int
    entity_type: EntityType
    name: str
    type: CustomFieldType
    options: list[OptionView]
    required: bool
    sort: int
