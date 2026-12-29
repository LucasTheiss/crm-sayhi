from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.core.shared_db import (
    Page,
    assert_same_company,
    commit_or_409,
    get_company_scoped,
    get_or_404,
)
from app.core.types import LeadOrContact
from app.modules.contacts.model import Contact
from app.modules.leads.model import Lead
from app.modules.taggings.model import Tagging
from app.modules.taggings.view import TaggingCreate, TaggingView
from app.modules.tags.model import Tag
from app.modules.users.model import User

controller = APIRouter()

duplicate_detail = "Esse negócio ou contato já tem essa tag"
integrity_detail = "Não foi possível pôr ou tirar a tag, recarregue a página e tente de novo"


def _get_target(db: Session, current: User, target: LeadOrContact) -> Lead | Contact:
    if target.lead_id is not None:
        return get_company_scoped(db, current, Lead, target.lead_id)
    assert target.contact_id is not None  # LeadOrContact exige um dos dois
    return get_company_scoped(db, current, Contact, target.contact_id)


@controller.post("", response_model=TaggingView, status_code=201)
def create_tagging(
    body: TaggingCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Tagging:
    target = _get_target(db, current, body)
    assert_same_company(db, Tag, body.tag_id, target.company_id)
    # quem impede repetir é o unique; a consulta separa essa mensagem da de tag ou alvo excluído
    if db.scalar(select(Tagging.id).filter_by(**body.model_dump())) is not None:
        raise HTTPException(status_code=409, detail=duplicate_detail)
    tagging = Tagging(**body.model_dump())
    db.add(tagging)
    commit_or_409(db, integrity_detail)
    return tagging


@controller.get("", response_model=list[TaggingView])
def list_taggings(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    target: Annotated[LeadOrContact, Query()],
) -> list[Tagging]:
    _get_target(db, current, target)
    query = select(Tagging).filter_by(**target.model_dump()).order_by(Tagging.id)
    return list(db.scalars(query.limit(page.limit).offset(page.offset)))


@controller.delete("/{tagging_id}", status_code=204)
def delete_tagging(
    tagging_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> None:
    tagging = get_or_404(db, Tagging, tagging_id)
    get_company_scoped(db, current, Tag, tagging.tag_id)
    db.delete(tagging)
    commit_or_409(db, integrity_detail)
