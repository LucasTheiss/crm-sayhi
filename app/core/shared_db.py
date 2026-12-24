from dataclasses import dataclass
from typing import Annotated, Protocol, runtime_checkable

from fastapi import HTTPException, Query
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.auth import assert_company_access, is_superadmin
from app.core.database import Base
from app.modules import Company, User


# Na rota de lista: page: Annotated[Page, Depends()]
@dataclass
class Page:
    limit: Annotated[int, Query(ge=1, le=200)] = 50
    offset: Annotated[int, Query(ge=0)] = 0


# função padrão para erros de integrity
def commit_or_409(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=detail) from None
    except StaleDataError:  # outro pedido excluiu o registro enquanto este editava
        db.rollback()
        raise HTTPException(status_code=404, detail="Registro não encontrado") from None


def get_or_404[T: Base](db: Session, model: type[T], target: int) -> T:
    obj = db.get(model, target)
    if obj is None:
        raise HTTPException(status_code=404, detail=f"Registro de {model.__name__} não encontrado")
    return obj


def get_company_scoped[T: Base](
    db: Session,
    current: User,
    model: type[T],
    target: int,
) -> T:
    assert_company_scoped(model)
    obj = get_or_404(db, model, target)
    assert_company_access(current, getattr(obj, "company_id"))
    return obj


def list_company_scoped[T: Base](
    db: Session, current: User, model: type[T], page: Page, company_id: int | None = None
) -> list[T]:
    assert_company_scoped(model)
    column = getattr(model, "company_id")  # Base não declara a coluna
    query = select(model)
    if not is_superadmin(current):
        if company_id is not None and company_id != current.company_id:
            raise HTTPException(status_code=404, detail="Registro não encontrado")
        query = query.where(column == current.company_id)
    elif company_id is not None:
        query = query.where(column == company_id)
    query = query.order_by(*inspect(model).primary_key).limit(page.limit).offset(page.offset)
    return list(db.scalars(query))


def resolve_company_id(db: Session, current: User, company_id: int | None) -> int:
    if company_id is None:
        if current.company_id is None:
            raise HTTPException(status_code=400, detail="Informe company_id")
        return current.company_id
    assert_company_access(current, company_id)
    get_or_404(db, Company, company_id)
    return company_id


def assert_same_company(db: Session, model: type[Base], target: int, company_id: int) -> None:
    if getattr(get_or_404(db, model, target), "company_id", None) != company_id:
        raise HTTPException(status_code=404, detail=f"Registro de {model.__name__} não encontrado")


def assert_responsible(db: Session, user_id: int, company_id: int) -> None:
    assert_same_company(db, User, user_id, company_id)
    if not get_or_404(db, User, user_id).is_active:
        raise HTTPException(
            status_code=400, detail="O responsável está desativado, escolha outro usuário"
        )


def assert_company_scoped(model: type[Base]) -> None:
    if not hasattr(model, "company_id"):
        raise TypeError(
            f"{model.__name__} incompatível com validação de escopo por empresa, não tem company_id"
        )


@runtime_checkable
class CompanyScoped(Protocol):
    company_id: int
