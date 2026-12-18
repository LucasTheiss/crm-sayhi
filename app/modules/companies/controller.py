from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.companies.model import Company
from app.modules.companies.view import CompanyCreate, CompanyUpdate, CompanyView
from app.modules.users.controller import require_superadmin
from app.modules.users.model import User

controller = APIRouter()

def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Nome de empresa já cadastrado") from None

def _get_or_404(db: Session, company_id: int) -> Company:
    company = db.get(Company, company_id)
    if company is  None:
        raise HTTPException(status_code=404, detail="Empresa não encontrada")
    return company

@controller.post("", response_model=CompanyView, status_code=201)
def create_company(
        body: CompanyCreate, 
        db: Annotated[Session, Depends(get_db)], 
        _: Annotated[User, Depends(require_superadmin)]
    ) -> Company:
    company = Company(name=body.name)
    db.add(company)
    _commit(db)
    db.refresh(company)
    return company


@controller.get("", response_model=list[CompanyView], status_code=200)
def list_companies(
        db: Annotated[Session, Depends(get_db)],
        _: Annotated[User, Depends(require_superadmin)]
    ) -> list[Company]:
    return list(db.scalars(select(Company)))

@controller.patch("/{company_id}", response_model=CompanyView, status_code=200)
def update_company(
        company_id: int,
        body: CompanyUpdate,
        db: Annotated[Session, Depends(get_db)],
        _: Annotated[User, Depends(require_superadmin)]
    ) -> Company:
    company = _get_or_404(db, company_id)
    if body.name is not None:
        company.name = body.name
    _commit(db)
    db.refresh(company)
    return company

@controller.delete("/{company_id}", status_code=204)
def delete_company(
        company_id: int,
        db: Annotated[Session, Depends(get_db)],
        _: Annotated[User, Depends(require_superadmin)]
    ) -> None:
    db.delete(_get_or_404(db, company_id))
    db.commit()