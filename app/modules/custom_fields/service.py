from collections.abc import Sequence
from datetime import date
from random import sample
from sys import float_info
from typing import Annotated, Any

from fastapi import HTTPException
from pydantic import AfterValidator, Field, HttpUrl, StrictBool, StrictFloat, StrictInt, TypeAdapter
from sqlalchemy import Text, case, cast, func, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH
from sqlalchemy.orm import Session

from app.core.shared_db import get_company_scoped, get_or_404
from app.core.types import Name
from app.modules.companies.model import Company
from app.modules.contacts.model import Contact
from app.modules.custom_fields.enums import WITH_OPTIONS, CustomFieldType, EntityType
from app.modules.custom_fields.model import CustomField
from app.modules.custom_fields.view import OptionUpdate
from app.modules.leads.model import Lead
from app.modules.users.model import User


def _date(value: str) -> str:
    # sem o `date` do Pydantic, que lê "0" como 1970-01-01. fromisoformat aceita também 20261231
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError
    return value


# o que cada tipo aceita, e o que dizer quando o valor não serve
FORMATS: dict[CustomFieldType, tuple[TypeAdapter[Any], str]] = {
    CustomFieldType.TEXT: (
        TypeAdapter(Annotated[Name, Field(max_length=255)]),
        "informe um texto de até 255 caracteres",
    ),
    CustomFieldType.TEXTAREA: (
        TypeAdapter(Annotated[Name, Field(max_length=5000)]),
        "informe um texto de até 5000 caracteres",
    ),
    CustomFieldType.NUMBER: (
        # os limites também recusam NaN, Infinity e inteiro que o JavaScript leria como Infinity
        TypeAdapter(
            Annotated[StrictInt | StrictFloat, Field(ge=-float_info.max, le=float_info.max)]
        ),
        "informe um número",
    ),
    CustomFieldType.DATE: (
        TypeAdapter(Annotated[str, AfterValidator(_date)]),
        "informe uma data, como em 2026-12-31",
    ),
    CustomFieldType.CHECKBOX: (TypeAdapter(StrictBool), "informe true ou false"),
    CustomFieldType.SELECT: (TypeAdapter(StrictInt), "escolha uma das opções atuais dele"),
    CustomFieldType.MULTISELECT: (
        TypeAdapter(list[StrictInt]),
        "escolha entre as opções atuais dele, sem repetir",
    ),
    CustomFieldType.URL: (
        # grava o endereço já interpretado, que é o que o navegador vai abrir
        TypeAdapter(Annotated[Name, AfterValidator(lambda value: str(HttpUrl(value)))]),
        "informe um endereço http:// ou https:// de até 2083 caracteres",
    ),
}


def _parse(field: CustomField, value: Any) -> Any:
    adapter, hint = FORMATS[field.type]
    try:
        value = adapter.validate_python(value)
        if field.type in WITH_OPTIONS:
            left = [option["id"] for option in field.options]
            for chosen in value if isinstance(value, list) else [value]:
                left.remove(chosen)  # ValueError se não é opção do campo, ou se repetiu
    except ValueError:  # o erro do Pydantic também é um
        raise HTTPException(status_code=422, detail=f'Campo "{field.name}": {hint}') from None
    return value


# Trava as definições até o commit: enquanto isso o admin não exclui o campo nem tira a opção, e
# nenhum valor entra depois da limpeza. Precisa ser FOR SHARE: FOR KEY SHARE não barra a edição.
def _lock_fields(
    db: Session,
    model: type[Lead | Contact],
    company_id: int,
    values: dict[str, Any],
    creating: bool = False,
) -> Sequence[CustomField]:
    # compara como texto: "012" não é o campo 12. Sem o filtro, chave que não vira UTF-8 daria 500
    sent = cast(CustomField.id, Text).in_([key for key in values if key.isdecimal()])
    query = select(CustomField).where(
        CustomField.company_id == company_id,
        CustomField.entity_type == (EntityType.LEAD if model is Lead else EntityType.CONTACT),
        or_(sent, CustomField.required) if creating else sent,
    )
    # na ordem do id, como `reorder`: em ordens diferentes, um esperaria pelo outro
    return db.scalars(query.order_by(CustomField.id).with_for_update(read=True)).all()


# `before` é o que o registro já tem, ou nulo se ele está sendo criado
def _merge(
    fields: Sequence[CustomField], values: dict[str, Any], before: dict[str, Any] | None
) -> dict[str, Any]:
    merged = {**(before or {})}
    for field in fields:
        key = str(field.id)
        value = values.get(key)
        if value is not None:
            value = _parse(field, value)
        if value not in (None, []):
            merged[key] = value
        elif field.required and (before is None or key in before):
            raise HTTPException(
                status_code=400, detail=f'O campo "{field.name}" é obrigatório, informe um valor'
            )
        else:
            merged.pop(key, None)
    return merged


# os valores de um lead ou contato novo
def new_values(
    db: Session, model: type[Lead | Contact], company_id: int, values: dict[str, Any]
) -> dict[str, Any]:
    return _merge(_lock_fields(db, model, company_id, values, creating=True), values, None)


# O lead ou contato travado para editar, já com os valores que vieram. Os campos são travados antes
# dele, na ordem de `clear_values`: ao contrário, editar e excluir o campo juntos dá deadlock.
def get_with_new_values[T: (Lead, Contact)](
    db: Session, current: User, model: type[T], target: int, values: dict[str, Any] | None
) -> T:
    if not values:
        return get_company_scoped(db, current, model, target, lock=True)
    company_id = get_company_scoped(db, current, model, target).company_id
    fields = _lock_fields(db, model, company_id, values)
    record = get_company_scoped(db, current, model, target, lock=True)
    record.custom_fields = _merge(fields, values, record.custom_fields)
    return record


# ids sorteados, e não contados: o de uma opção excluída não volta em outra, e a integração que o
# guardou leva erro em vez de gravar errado
def new_options(names: list[str]) -> list[dict[str, Any]]:
    ids = sample(range(1, 2**31), len(names))
    return [{"id": id, "name": name} for id, name in zip(ids, names, strict=True)]


def set_options(db: Session, field: CustomField, options: list[OptionUpdate]) -> None:
    if field.type not in WITH_OPTIONS:
        raise HTTPException(status_code=400, detail="Só select e multiselect têm opções")
    new = iter(new_options([option.name for option in options if option.id is None]))
    changed = [next(new) if option.id is None else option.model_dump() for option in options]
    before = {option["id"] for option in field.options}
    after = {option["id"] for option in changed}
    kept = {option.id for option in options if option.id is not None}
    if not kept <= before or len(after) < len(changed):  # id de fora, ou repetido
        raise HTTPException(
            status_code=400, detail="As opções mudaram, recarregue a página e edite de novo"
        )
    field.options = changed
    if gone := before - after:
        clear_values(db, field, gone)


# Apaga em todos os leads ou contatos da empresa o valor de um campo já travado, ou só o das opções
# em `gone`. Passa por fora do histórico: o evento é o da mudança no campo.
def clear_values(db: Session, field: CustomField, gone: set[int] | None = None) -> None:
    # uma limpeza por vez na empresa: duas podem ler os leads em ordens diferentes, e dá deadlock
    get_or_404(db, Company, field.company_id, lock=True)
    model = Lead if field.entity_type == EntityType.LEAD else Contact
    values, key = model.custom_fields, str(field.id)
    affected, cleared = values.has_key(key), values.delete_path([key])
    if gone is not None:
        # [*] serve também ao select: valor sozinho conta como lista de um
        is_gone = " || ".join(f"@ == {option}" for option in gone)
        affected = values.path_exists(f'$."{key}"[*] ? ({is_gone})')
        path = cast(f'$."{key}"[*] ? (!({is_gone}))', JSONPATH)
        left = func.jsonb_path_query_array(values, path, type_=JSONB)
        cleared = case((left == [], cleared), else_=func.jsonb_set(values, [key], left))
    # o onupdate vale também aqui, e ninguém editou esses registros
    unedited = {column.name: column for column in model.__table__.columns if column.onupdate}
    db.execute(
        update(model)
        .where(model.company_id == field.company_id, affected)
        .values(custom_fields=cleared, **unedited)
        .execution_options(synchronize_session=False)
    )
