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
    resolve_company_id,
)
from app.modules.tags.model import Tag
from app.modules.tags.view import TagCreate, TagUpdate, TagView
from app.modules.users.model import User

controller = APIRouter()

duplicate_detail = "Já existe uma tag com esse nome"
integrity_detail = "Não foi possível excluir a tag, recarregue a página e tente de novo"


@controller.post("", response_model=TagView, status_code=201)
def create_tag(
    body: TagCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> Tag:
    company_id = resolve_company_id(db, current, body.company_id)
    tag = Tag(company_id=company_id, **body.model_dump(exclude={"company_id"}))
    db.add(tag)
    commit_or_409(db, duplicate_detail)
    return tag


@controller.get("", response_model=list[TagView])
def list_tags(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
) -> list[Tag]:
    return list_company_scoped(db, current, Tag, page, company_id)


@controller.get("/{tag_id}", response_model=TagView)
def get_tag(
    tag_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Tag:
    return get_company_scoped(db, current, Tag, tag_id)


@controller.patch("/{tag_id}", response_model=TagView)
def update_tag(
    tag_id: int,
    body: TagUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> Tag:
    tag = get_company_scoped(db, current, Tag, tag_id, lock=True)
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(tag, field, value)
    commit_or_409(db, duplicate_detail)
    return tag


@controller.delete("/{tag_id}", status_code=204)
def delete_tag(
    tag_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    db.delete(get_company_scoped(db, current, Tag, tag_id, lock=True))
    commit_or_409(db, integrity_detail)
