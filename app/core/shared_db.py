from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Protocol, runtime_checkable

from fastapi import HTTPException, Query
from sqlalchemy import ColumnElement, SQLColumnExpression, inspect, select, union
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.auth import assert_company_access, is_superadmin
from app.core.database import Base
from app.core.types import LeadOrContact
from app.modules import Company, Contact, Lead, User


# Na rota de lista: page: Annotated[Page, Depends()]
@dataclass
class Page:
    limit: Annotated[int, Query(ge=1, le=200)] = 50
    offset: Annotated[int, Query(ge=0)] = 0


# property porque só leitura aceita int e int | None: em User, company_id pode ser nulo
@runtime_checkable
class CompanyScoped(Protocol):
    @property
    def company_id(self) -> int | None: ...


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


# lock=True lê de novo e trava a linha até o commit: para gravar algo calculado do que foi lido
def get_or_404[T: Base](db: Session, model: type[T], target: int, lock: bool = False) -> T:
    # NO KEY UPDATE: FOR UPDATE barraria também quem só confere a FK, e aí dá deadlock
    strength = {"key_share": True} if lock else None
    obj = db.get(model, target, populate_existing=lock, with_for_update=strength)
    if obj is None:
        raise HTTPException(status_code=404, detail="Registro não encontrado")
    return obj


def get_company_scoped[T: Base](
    db: Session,
    current: User,
    model: type[T],
    target: int,
    lock: bool = False,
) -> T:
    assert_company_scoped(model)
    obj = get_or_404(db, model, target, lock)
    assert_company_access(current, getattr(obj, "company_id"))
    return obj


def get_lead_or_contact(db: Session, current: User, target: LeadOrContact) -> Lead | Contact:
    if target.lead_id is not None:
        return get_company_scoped(db, current, Lead, target.lead_id)
    assert target.contact_id is not None  # LeadOrContact exige um dos dois
    return get_company_scoped(db, current, Contact, target.contact_id)


def list_company_scoped[T: Base](
    db: Session,
    current: User,
    model: type[T],
    page: Page,
    company_id: int | None = None,
    *order_by: SQLColumnExpression[Any],  # o id vem sempre por último, para desempatar
    search: Sequence[ColumnElement[bool]] = (),  # basta passar numa das condições
    names: Mapping[str, InstrumentedAttribute[Any]] = {},  # {"contact_name": Lead.contact_id}
    **filters: Any,  # stage_id=1; None não filtra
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
    query = query.filter_by(**{k: v for k, v in filters.items() if v is not None})
    order = (*order_by, *inspect(model).primary_key)
    target = getattr(model, "id")
    if search:
        # uma consulta por condição, cada uma com o seu índice: num OR entre duas tabelas, nenhum
        found = query.with_only_columns(target).order_by(*order).limit(page.offset + page.limit)
        query = select(model).where(target.in_(union(*(found.where(c) for c in search))))
    query = query.order_by(*order).limit(page.limit).offset(page.offset)
    if not names:
        return list(db.scalars(query))
    # JOIN só nas linhas da página: antes do LIMIT, juntaria também as que o offset pula
    query = select(model).where(target.in_(query.with_only_columns(target))).order_by(*order)
    for foreign_key in names.values():
        [reference] = foreign_key.expression.foreign_keys
        parent = reference.column.table
        query = query.outerjoin(parent, reference.column == foreign_key).add_columns(parent.c.name)
    rows = db.execute(query).all()
    # atributo solto, e não do model: rota que não pede os nomes dá erro, em vez de mostrar nulo
    for row in rows:
        vars(row[0]).update(zip(names, row[1:]))
    return [row[0] for row in rows]


# `scope` são as colunas que separam uma lista da outra: company_id=1, pipeline_id=1
def next_sort(db: Session, model: type[Base], **scope: Any) -> int:
    sort = getattr(model, "sort")
    # sem max(): na consulta repetida ele lê a lista inteira, 4 ms numa etapa com 14 mil leads
    last: int | None = db.scalar(select(sort).filter_by(**scope).order_by(sort.desc()).limit(1))
    return (last or 0) + 1


# `ids` traz todos os registros da lista, na ordem nova
def reorder(db: Session, model: type[Base], ids: list[int], **scope: Any) -> None:
    query = select(model).filter_by(**scope).order_by(*inspect(model).primary_key)
    # trava as linhas: de dois pedidos juntos vale o último inteiro, não uma mistura dos dois
    rows: dict[int, Any] = {getattr(r, "id"): r for r in db.scalars(query.with_for_update())}
    if sorted(ids) != sorted(rows):
        raise HTTPException(
            status_code=400, detail="A lista mudou, recarregue a página e ordene de novo"
        )
    for sort, target in enumerate(ids, start=1):
        rows[target].sort = sort


def resolve_company_id(db: Session, current: User, company_id: int | None) -> int:
    if company_id is None:
        if current.company_id is None:
            raise HTTPException(status_code=400, detail="Informe company_id")
        return current.company_id
    assert_company_access(current, company_id)
    get_or_404(db, Company, company_id)
    return company_id


def assert_same_company(obj: CompanyScoped, company_id: int) -> None:
    if obj.company_id != company_id:
        raise HTTPException(status_code=404, detail="Registro não encontrado")


def assert_responsible(user: User, company_id: int) -> None:
    assert_same_company(user, company_id)
    if not user.is_active:
        raise HTTPException(
            status_code=400, detail="O responsável está desativado, escolha outro usuário"
        )


def assert_company_scoped(model: type[Base]) -> None:
    if not hasattr(model, "company_id"):
        raise TypeError(
            f"{model.__name__} incompatível com validação de escopo por empresa, não tem company_id"
        )
