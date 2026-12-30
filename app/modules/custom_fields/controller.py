from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_admin
from app.core.database import get_db
from app.core.shared_db import (
    Page,
    commit_or_409,
    get_company_scoped,
    list_company_scoped,
    next_sort,
    reorder,
    resolve_company_id,
)
from app.modules.custom_fields.enums import EntityType
from app.modules.custom_fields.model import CustomField
from app.modules.custom_fields.service import clear_values, new_options, set_options
from app.modules.custom_fields.view import (
    CustomFieldCreate,
    CustomFieldOrder,
    CustomFieldUpdate,
    CustomFieldView,
)
from app.modules.users.model import User

controller = APIRouter()

duplicate_detail = "Já existe um campo com esse nome"
integrity_detail = "Não foi possível salvar a mudança, recarregue a página e tente de novo"


@controller.post("", response_model=CustomFieldView, status_code=201)
def create_custom_field(
    body: CustomFieldCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> CustomField:
    company_id = resolve_company_id(db, current, body.company_id)
    field = CustomField(
        company_id=company_id,
        options=new_options(body.options),
        sort=next_sort(db, CustomField, company_id=company_id, entity_type=body.entity_type),
        **body.model_dump(exclude={"company_id", "options"}),
    )
    db.add(field)
    commit_or_409(db, duplicate_detail)
    return field


@controller.get("", response_model=list[CustomFieldView])
def list_custom_fields(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
    entity_type: EntityType | None = None,
) -> list[CustomField]:
    return list_company_scoped(
        db,
        current,
        CustomField,
        page,
        company_id,
        CustomField.entity_type,
        CustomField.sort,
        entity_type=entity_type,
    )


@controller.put("/order", status_code=204)
def reorder_custom_fields(
    body: CustomFieldOrder,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    company_id = resolve_company_id(db, current, body.company_id)
    scope = {"company_id": company_id, "entity_type": body.entity_type}
    reorder(db, CustomField, body.custom_field_ids, **scope)
    commit_or_409(db, integrity_detail)


@controller.get("/{custom_field_id}", response_model=CustomFieldView)
def get_custom_field(
    custom_field_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> CustomField:
    return get_company_scoped(db, current, CustomField, custom_field_id)


@controller.patch("/{custom_field_id}", response_model=CustomFieldView)
def update_custom_field(
    custom_field_id: int,
    body: CustomFieldUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> CustomField:
    field = get_company_scoped(db, current, CustomField, custom_field_id, lock=True)
    if body.options is not None:
        set_options(db, field, body.options)
    changes = body.model_dump(exclude_unset=True, exclude_none=True, exclude={"options"})
    for key, value in changes.items():
        setattr(field, key, value)
    commit_or_409(db, duplicate_detail)
    return field


@controller.delete("/{custom_field_id}", status_code=204)
def delete_custom_field(
    custom_field_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    field = get_company_scoped(db, current, CustomField, custom_field_id, lock=True)
    clear_values(db, field)
    db.delete(field)
    commit_or_409(db, integrity_detail)
