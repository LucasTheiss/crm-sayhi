from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import assert_company_access, get_current_user, is_superadmin, require_superadmin
from app.core.database import get_db
from app.core.shared_db import Page, commit_or_409, get_or_404
from app.modules.companies.model import Company
from app.modules.companies.view import CompanyCreate, CompanyUpdate, CompanyView
from app.modules.users.model import User

controller = APIRouter()

duplicate_detail = "Já existe uma empresa com esse nome"
in_use_detail = "Empresa com usuário, registro ou histórico não pode ser excluída"


@controller.post("", response_model=CompanyView, status_code=201)
def create_company(
    body: CompanyCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_superadmin)],
) -> Company:
    company = Company(name=body.name)
    db.add(company)
    commit_or_409(db, duplicate_detail)
    return company


@controller.get("/{company_id}", response_model=CompanyView, status_code=200)
def get_company(
    company_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Company:
    assert_company_access(current, company_id)
    return get_or_404(db, Company, company_id)


@controller.get("", response_model=list[CompanyView], status_code=200)
def list_companies(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
) -> list[Company]:
    query = select(Company).order_by(Company.id).limit(page.limit).offset(page.offset)
    if company_id is not None:
        assert_company_access(current, company_id)
        query = query.where(Company.id == company_id)
    elif not is_superadmin(current):
        query = query.where(Company.id == current.company_id)
    return list(db.scalars(query))


@controller.patch("/{company_id}", response_model=CompanyView, status_code=200)
def update_company(
    company_id: int,
    body: CompanyUpdate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_superadmin)],
) -> Company:
    company = get_or_404(db, Company, company_id)
    if body.name is not None:
        company.name = body.name
    commit_or_409(db, duplicate_detail)
    return company


@controller.delete("/{company_id}", status_code=204)
def delete_company(
    company_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_superadmin)],
) -> None:
    db.delete(get_or_404(db, Company, company_id))
    commit_or_409(db, in_use_detail)
