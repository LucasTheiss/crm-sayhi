from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_admin, require_superadmin
from app.core.database import get_db
from app.core.shared_db import (
    commit_or_409,
    get_lead_or_contact,
    get_or_404,
    resolve_company_id,
)
from app.core.types import LeadOrContactFilter
from app.modules.history.enums import HistoryType
from app.modules.history.model import History
from app.modules.history.view import Cursor, HistoryCreate, HistoryUpdate, HistoryView
from app.modules.users.model import User

controller = APIRouter()

integrity_detail = "Não foi possível salvar o comentário, recarregue a página e tente de novo"


def _list(db: Session, cursor: Cursor, query: Select[History]) -> list[History]:
    if cursor.before_id is not None:
        query = query.where(History.id < cursor.before_id)
    return list(db.scalars(query.order_by(History.id.desc()).limit(cursor.limit)))


def _get_comment(db: Session, history_id: int) -> History:
    comment = get_or_404(db, History, history_id)
    if comment.type != HistoryType.COMMENT:
        raise HTTPException(status_code=400, detail="Só comentário pode ser editado ou excluído")
    return comment


@controller.post("", response_model=HistoryView, status_code=201)
def create_comment(
    body: HistoryCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> History:
    comment = History(
        company_id=get_lead_or_contact(db, current, body).company_id,
        lead_id=body.lead_id,
        contact_id=body.contact_id,
        author_id=current.id,
        author_name=current.name,
        type=HistoryType.COMMENT,
        payload={"text": body.text},
    )
    db.add(comment)
    commit_or_409(db, integrity_detail)
    return comment


@controller.get("", response_model=list[HistoryView])
def list_timeline(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    cursor: Annotated[Cursor, Depends()],
    target: Annotated[LeadOrContactFilter, Query()],
) -> list[History]:
    company_id = get_lead_or_contact(db, current, target).company_id
    query = select(History).filter_by(company_id=company_id, **target.model_dump())
    return _list(db, cursor, query)


@controller.get("/company", response_model=list[HistoryView])
def list_company_events(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
    cursor: Annotated[Cursor, Depends()],
    company_id: int | None = None,
) -> list[History]:
    company_id = resolve_company_id(db, current, company_id)
    # a mesma expressão do índice da lista, em model.py
    of_company = func.coalesce(History.lead_id, History.contact_id).is_(None)
    return _list(db, cursor, select(History).where(History.company_id == company_id, of_company))


@controller.patch("/{history_id}", response_model=HistoryView)
def update_comment(
    history_id: int,
    body: HistoryUpdate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_superadmin)],
) -> History:
    comment = _get_comment(db, history_id)
    if body.text is not None:
        comment.payload = {"text": body.text}
    commit_or_409(db, integrity_detail)
    return comment


@controller.delete("/{history_id}", status_code=204)
def delete_comment(
    history_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_superadmin)],
) -> None:
    db.delete(_get_comment(db, history_id))
    commit_or_409(db, integrity_detail)
