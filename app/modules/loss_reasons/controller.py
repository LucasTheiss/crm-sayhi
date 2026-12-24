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
from app.modules.loss_reasons.model import LossReason
from app.modules.loss_reasons.view import LossReasonCreate, LossReasonUpdate, LossReasonView
from app.modules.users.model import User

controller = APIRouter()

duplicate_detail = "Já existe um motivo de perda com esse nome"
in_use_detail = "Motivo de perda em uso, troque o motivo dos negócios antes de excluir"


@controller.post("", response_model=LossReasonView, status_code=201)
def create_loss_reason(
    body: LossReasonCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> LossReason:
    company_id = resolve_company_id(db, current, body.company_id)
    reason = LossReason(company_id=company_id, name=body.name)
    db.add(reason)
    commit_or_409(db, duplicate_detail)
    db.refresh(reason)
    return reason


@controller.get("", response_model=list[LossReasonView])
def list_loss_reasons(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
) -> list[LossReason]:
    return list_company_scoped(db, current, LossReason, page, company_id)


@controller.get("/{loss_reason_id}", response_model=LossReasonView)
def get_loss_reason(
    loss_reason_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> LossReason:
    return get_company_scoped(db, current, LossReason, loss_reason_id)


@controller.patch("/{loss_reason_id}", response_model=LossReasonView)
def update_loss_reason(
    loss_reason_id: int,
    body: LossReasonUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> LossReason:
    reason = get_company_scoped(db, current, LossReason, loss_reason_id)
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(reason, field, value)
    commit_or_409(db, duplicate_detail)
    return reason


@controller.delete("/{loss_reason_id}", status_code=204)
def delete_loss_reason(
    loss_reason_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    db.delete(get_company_scoped(db, current, LossReason, loss_reason_id))
    commit_or_409(db, in_use_detail)
