from collections.abc import Iterable
from typing import Any

from pydantic_core import to_jsonable_python
from sqlalchemy import FromClause, event, inspect, select
from sqlalchemy.orm import Session, UOWTransaction

from app.core.database import Base
from app.modules.contacts.model import Contact
from app.modules.custom_fields.model import CustomField
from app.modules.history.enums import HistoryType
from app.modules.history.model import History
from app.modules.leads.model import Lead
from app.modules.loss_reasons.model import LossReason
from app.modules.pipeline_stages.model import PipelineStage
from app.modules.pipelines.model import Pipeline
from app.modules.tags.model import Tag
from app.modules.tasks.model import Task
from app.modules.users.model import User


# configuração da empresa: todas as colunas, menos o id e as FKs
def _configuration(model: type[Base]) -> dict[HistoryType, tuple[str, ...]]:
    fields = tuple(c.key for c in model.__table__.columns if not (c.primary_key or c.foreign_keys))
    return dict.fromkeys((HistoryType.CREATED, HistoryType.UPDATED, HistoryType.DELETED), fields)


# Os campos que cada evento guarda. Mudou um deles, vão todos; em `updated` e `task_changed`, só os
# que mudaram.
EVENTS: dict[type[Base], dict[HistoryType, tuple[str, ...]]] = {
    Lead: {
        HistoryType.CREATED: (
            "pipeline_id",
            "stage_id",
            "price",
            "responsible_user_id",
            "contact_id",
        ),
        HistoryType.STAGE_CHANGED: ("pipeline_id", "stage_id", "loss_reason_id", "closed_at"),
        HistoryType.PRICE_CHANGED: ("price",),
        HistoryType.RESPONSIBLE_CHANGED: ("responsible_user_id",),
        HistoryType.CONTACT_CHANGED: ("contact_id",),
        HistoryType.DELETED: ("name", "price"),
    },
    Contact: {
        HistoryType.CREATED: ("responsible_user_id",),
        HistoryType.RESPONSIBLE_CHANGED: ("responsible_user_id",),
        HistoryType.DELETED: ("name",),
    },
    Task: {
        HistoryType.TASK_CHANGED: ("due_at", "responsible_user_id", "lead_id", "contact_id"),
        HistoryType.TASK_COMPLETED: ("type", "result"),
        HistoryType.TASK_DELETED: (
            "type",
            "text",
            "due_at",
            "responsible_user_id",
            "is_completed",
            "result",
        ),
    },
    Pipeline: _configuration(Pipeline),
    PipelineStage: _configuration(PipelineStage),
    Tag: _configuration(Tag),
    LossReason: _configuration(LossReason),
    CustomField: _configuration(CustomField),
    # nunca _configuration(User): levaria o e-mail e o hash da senha para o histórico
    User: dict.fromkeys(
        (HistoryType.CREATED, HistoryType.UPDATED, HistoryType.DELETED), ("role", "is_active")
    ),
}
DELETIONS = (HistoryType.DELETED, HistoryType.TASK_DELETED)


# As etapas de um funil excluído saem pelo CASCADE do banco, que a sessão não vê: lê antes.
@event.listens_for(Session, "before_flush")
def read_cascaded_stages(session: Session, context: UOWTransaction, _: Any) -> None:
    pipelines = [record.id for record in session.deleted if isinstance(record, Pipeline)]
    if pipelines:
        stages = select(PipelineStage).where(PipelineStage.pipeline_id.in_(pipelines))
        locked = stages.order_by(PipelineStage.id).with_for_update(key_share=True)
        context.attributes["cascaded"] = session.scalars(locked).all()


# Aqui os ids novos já existem e a sessão ainda sabe o valor de antes. O evento entra nela e é
# gravado no mesmo commit. `update()` e `delete()` em massa passam por fora: grave à mão.
@event.listens_for(Session, "after_flush")
def record_history(session: Session, context: UOWTransaction) -> None:
    for record in session.new:
        if fields := EVENTS.get(type(record), {}).get(HistoryType.CREATED):
            _add(session, record, HistoryType.CREATED, after=fields)
    for record in session.dirty:
        changed = {attr.key for attr in inspect(record).attrs if attr.history.has_changes()}
        for kind, group in EVENTS.get(type(record), {}).items():
            if kind == HistoryType.TASK_COMPLETED:
                if "is_completed" in changed and record.is_completed:
                    _add(session, record, kind, after=group)
            elif kind not in (HistoryType.CREATED, *DELETIONS) and changed & {*group}:
                only_changed = kind in (HistoryType.UPDATED, HistoryType.TASK_CHANGED)
                stored = changed & {*group} if only_changed else group
                _add(session, record, kind, before=stored, after=stored)
    for record in (*session.deleted, *context.attributes.get("cascaded", ())):
        for kind in DELETIONS:
            if fields := EVENTS.get(type(record), {}).get(kind):
                _add(session, record, kind, before=fields)


def _add(
    session: Session,
    record: Any,
    kind: HistoryType,
    before: Iterable[str] = (),
    after: Iterable[str] = (),
) -> None:
    if isinstance(record, User) and record.company_id is None:
        return  # conta de superadmin não é de empresa nenhuma
    payload: dict[str, Any] = {
        "before": _values(session, record, before, old=True),
        "after": _values(session, record, after),
    }
    targets: list[dict[str, int | None]] = [{}]  # vazio: evento da empresa
    company_id = getattr(record, "company_id", None)
    match record:
        case Lead() if kind != HistoryType.DELETED:
            targets = [{"lead_id": record.id}]
        case Contact() if kind != HistoryType.DELETED:
            targets = [{"contact_id": record.id}]
        case _:  # evento da empresa ou de tarefa
            payload["record"] = {
                "table": record.__tablename__,
                "id": record.id,
                "name": record.text if isinstance(record, Task) else record.name,
            }
    if isinstance(record, Task):
        new = {"lead_id": record.lead_id, "contact_id": record.contact_id}
        old = {field: _old(record, field) for field in new}
        # trocou de lead ou contato: aparece na linha do tempo dos dois
        targets = [old, new] if kind == HistoryType.TASK_CHANGED and old != new else [new]
    if isinstance(record, PipelineStage):
        # etapa nova não carrega o funil sozinha
        pipeline = record.pipeline or session.get_one(Pipeline, record.pipeline_id)
        payload["record"]["pipeline"] = {"id": pipeline.id, "name": pipeline.name}
        company_id = pipeline.company_id
    for target in targets:
        session.add(
            History(
                company_id=company_id,
                author_id=session.info.get("author_id"),  # nulo fora da API, como num script
                type=kind,
                payload=to_jsonable_python(payload),  # Decimal e data em texto, como na API
                **target,
            )
        )


def _values(
    session: Session, record: Any, fields: Iterable[str], old: bool = False
) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for field in fields:
        value = _old(record, field) if old else getattr(record, field)
        foreign_key = next(iter(record.__table__.c[field].foreign_keys), None)
        if foreign_key is None:
            values[field] = value
        else:
            key = field.removesuffix("_id")
            values[key] = _with_name(session, foreign_key.column.table, value)
    return values


def _old(record: Any, field: str) -> Any:
    value, changes = getattr(record, field), inspect(record).attrs[field].history
    if changes.added:
        # vem vazio se trocaram o valor sem ler a linha: para aqui, e não grava um falso
        [value] = changes.deleted
    return value


# o nome vai junto do id: renomear ou excluir depois não muda o que o evento mostra
def _with_name(session: Session, table: FromClause, id: int | None) -> dict[str, Any] | None:
    if id is None:
        return None
    # só a coluna: carregar aqui o objeto criado neste mesmo flush daria duas cópias dele
    return {"id": id, "name": session.scalar(select(table.c.name).where(table.c.id == id))}
