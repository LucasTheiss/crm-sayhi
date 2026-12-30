from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_admin
from app.core.database import get_db
from app.core.shared_db import (
    Page,
    assert_responsible,
    assert_same_company,
    commit_or_409,
    get_company_scoped,
    get_or_404,
    list_company_scoped,
    resolve_company_id,
)
from app.core.types import Search
from app.modules.contacts.model import Contact
from app.modules.custom_fields.service import get_with_new_values, new_values
from app.modules.leads.model import Lead
from app.modules.leads.service import get_entry_stage, get_stage, search_leads, set_sort, set_stage
from app.modules.leads.view import LeadCreate, LeadListView, LeadUpdate, LeadView
from app.modules.loss_reasons.model import LossReason
from app.modules.users.model import User

controller = APIRouter()

integrity_detail = "Não foi possível salvar o negócio, recarregue a página e tente de novo"


def _assert_references(db: Session, body: LeadCreate | LeadUpdate, company_id: int) -> None:
    if body.responsible_user_id is not None:
        assert_responsible(get_or_404(db, User, body.responsible_user_id), company_id)
    if body.contact_id is not None:
        assert_same_company(get_or_404(db, Contact, body.contact_id), company_id)
    if body.loss_reason_id is not None:
        assert_same_company(get_or_404(db, LossReason, body.loss_reason_id), company_id)


@controller.post("", response_model=LeadView, status_code=201)
def create_lead(
    body: LeadCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Lead:
    company_id = resolve_company_id(db, current, body.company_id)
    _assert_references(db, body, company_id)
    if body.pipeline_id is not None:
        stage = get_entry_stage(db, body.pipeline_id, company_id)
    else:
        assert body.stage_id is not None  # LeadCreate exige um dos dois
        stage = get_stage(db, body.stage_id, company_id)
    lead = Lead(
        company_id=company_id,
        responsible_user_id=body.responsible_user_id,
        contact_id=body.contact_id,
        name=body.name,
        price=body.price,
        custom_fields=new_values(db, Lead, company_id, body.custom_fields),
    )
    set_stage(db, lead, stage, body.loss_reason_id)
    set_sort(db, lead, None)
    db.add(lead)
    commit_or_409(db, integrity_detail)
    return lead


@controller.get("", response_model=list[LeadListView])
def list_leads(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
    pipeline_id: int | None = None,
    stage_id: int | None = None,
    contact_id: int | None = None,
    responsible_user_id: int | None = None,
    search: Search = "",
) -> list[Lead]:
    return list_company_scoped(
        db,
        current,
        Lead,
        page,
        company_id,
        Lead.id.desc(),
        search=search_leads(search),
        names={"contact_name": Lead.contact_id},
        pipeline_id=pipeline_id,
        stage_id=stage_id,
        contact_id=contact_id,
        responsible_user_id=responsible_user_id,
    )


@controller.get("/{lead_id}", response_model=LeadView)
def get_lead(
    lead_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Lead:
    return get_company_scoped(db, current, Lead, lead_id)


@controller.patch("/{lead_id}", response_model=LeadView)
def update_lead(
    lead_id: int,
    body: LeadUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Lead:
    lead = get_with_new_values(db, current, Lead, lead_id, body.custom_fields)
    _assert_references(db, body, lead.company_id)
    stage_id = lead.stage_id if body.stage_id is None else body.stage_id
    moved = stage_id != lead.stage_id or "after_lead_id" in body.model_fields_set
    set_stage(db, lead, get_stage(db, stage_id, lead.company_id), body.loss_reason_id)
    nullable = {"contact_id", "price"}
    exclude = {"stage_id", "after_lead_id", "loss_reason_id", "custom_fields"}
    changes = body.model_dump(exclude_unset=True, exclude=exclude)
    for field, value in changes.items():
        if value is not None or field in nullable:
            setattr(lead, field, value)
    if moved:
        set_sort(db, lead, body.after_lead_id)
    commit_or_409(db, integrity_detail)
    return lead


@controller.delete("/{lead_id}", status_code=204)
def delete_lead(
    lead_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    db.delete(get_company_scoped(db, current, Lead, lead_id, lock=True))
    commit_or_409(db, integrity_detail)
