from typing import Any, Protocol, cast

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import check_own_company, is_superadmin
from app.core.database import Base
from app.modules import User


# Protocol: descreve quem tem company_id, sem herança
class CompanyScoped(Protocol):
    company_id: int | None

# função padrão para erros de integrity
def commit_or_409(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=detail) from None

def get_or_404(db: Session, model: type[Base], target: int) -> Base:
    obj = db.get(model, target)
    if obj is None:
        raise HTTPException(status_code=404, detail=f"Registro de {model.__name__} não encontrado")
    return obj

def get_company_scoped(
        db: Session,
        current: User,
        model: type[Base],
        target: int,
    ) -> Base:
    assert_company_scoped(model)
    obj = get_or_404(db, model, target)
    check_own_company(current, cast(CompanyScoped, obj).company_id)
    return obj

def list_company_scoped(
        db: Session,
        current: User,
        model: type[Base],
        company_id: int | None = None
    ) -> list[Base]:
    assert_company_scoped(model)
    # coluna SQL: o Protocol não tipa a expressão de comparação, por isso Any
    scope_col: Any = cast(Any, model).company_id
    query = select(model)
    if not is_superadmin(current):
        if company_id is not None and company_id != current.company_id:
            raise HTTPException(status_code=404, detail="Registro não encontrado")
        query = query.where(scope_col == current.company_id)
    elif company_id is not None:
        query = query.where(scope_col == company_id)
    return list(db.scalars(query))

def assert_company_scoped(model: type[Base]) -> None:
    if not hasattr(model, "company_id"):
        raise TypeError(f"{model.__name__} não tem company_id, sem escopo por empresa")