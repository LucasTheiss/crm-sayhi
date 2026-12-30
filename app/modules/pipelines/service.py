from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Select, func, select, tuple_, union_all
from sqlalchemy.orm import Session, aliased

from app.modules.contacts.model import Contact
from app.modules.leads.model import Lead
from app.modules.leads.service import get_card
from app.modules.pipeline_stages.enums import StageType
from app.modules.pipeline_stages.model import PipelineStage
from app.modules.pipeline_stages.service import select_stages
from app.modules.pipelines.model import Pipeline
from app.modules.pipelines.view import BoardFilter
from app.modules.taggings.model import Tagging
from app.modules.tags.model import Tag
from app.modules.tasks.model import Task
from app.modules.users.model import User

INITIAL_STAGES = (
    ("Novo", "#3b82f6", StageType.OPEN),
    ("Ganho", "#16a34a", StageType.WON),
    ("Perdido", "#dc2626", StageType.LOST),
)
BOARD_PAGE = 20  # cards por etapa


def add_with_initial_stages(db: Session, pipeline: Pipeline) -> None:
    db.add(pipeline)  # antes das etapas, para o evento dele no histórico também vir antes
    db.add_all(
        PipelineStage(pipeline=pipeline, name=name, color=color, type=type, sort=1)
        for name, color, type in INITIAL_STAGES
    )


# os primeiros cards de cada etapa. Os nomes na consulta são os campos de BoardLead
def _get_cards(
    db: Session, stages: Sequence[PipelineStage], leads: Select[int]
) -> dict[int, list[dict[str, Any]]]:
    order = (Lead.sort.desc(), Lead.id.desc())
    page = leads.order_by(*order).limit(BOARD_PAGE)
    # uma consulta por etapa, que para no 20º card: row_number() leria todos, 40 ms em vez de 0,1.
    # subquery() porque o SQLite dos testes não aceita LIMIT antes do UNION
    pages = [page.where(Lead.stage_id == stage.id).subquery().select() for stage in stages]
    contact = aliased(Contact, name="contact")
    responsible_user = aliased(User, name="responsible_user")
    next_task = aliased(Task, name="next_task")
    next_task_id = (
        select(Task.id)
        .where(Task.lead_id == Lead.id, Task.company_id == Lead.company_id, ~Task.is_completed)
        .order_by(Task.due_at, Task.id)
        .limit(1)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Lead.id, Lead.stage_id, Lead.name, Lead.price, contact, responsible_user, next_task)
        .outerjoin(contact, contact.id == Lead.contact_id)
        .join(responsible_user, responsible_user.id == Lead.responsible_user_id)
        .outerjoin(next_task, next_task.id == next_task_id)
        .where(Lead.id.in_(union_all(*pages)))
        .order_by(*order)
    ).all()
    tags = defaultdict(list)
    for lead_id, tag in db.execute(
        select(Tagging.lead_id, Tag)
        .join(Tag, Tag.id == Tagging.tag_id)
        .where(Tagging.lead_id.in_([row.id for row in rows]))
        .order_by(Tagging.id)
    ):
        tags[lead_id].append(tag)
    cards = defaultdict(list)
    for row in rows:
        cards[row.stage_id].append({**row._asdict(), "tags": tags[row.id]})
    return cards


# as etapas do funil, cada uma com os totais e os primeiros cards. O número de consultas não depende
# de quantas etapas nem de quantos cards há
def get_board(db: Session, pipeline: Pipeline, filters: BoardFilter) -> list[dict[str, Any]]:
    query = select_stages(pipeline.id)
    if filters.stage_id is not None:
        query = query.where(PipelineStage.id == filters.stage_id)
    stages = db.scalars(query).all()
    if not stages:  # todo funil tem etapas: a pedida é de outro
        raise HTTPException(status_code=404, detail="Registro não encontrado")

    leads = select(Lead.id).where(Lead.company_id == pipeline.company_id)
    if filters.responsible_user_id is not None:
        leads = leads.where(Lead.responsible_user_id == filters.responsible_user_id)
    if filters.tag_id is not None:
        tagged = select(Tagging.lead_id).where(Tagging.tag_id == filters.tag_id)
        leads = leads.where(Lead.id.in_(tagged))
    totals = {
        stage_id: (lead_count, price_sum)
        for stage_id, lead_count, price_sum in db.execute(
            leads.with_only_columns(Lead.stage_id, func.count(), func.sum(Lead.price))
            .where(Lead.stage_id.in_([stage.id for stage in stages]))
            .group_by(Lead.stage_id)
        )
    }
    if filters.after_lead_id is not None:  # depois dos totais, que são da coluna inteira
        after = get_card(db, filters.after_lead_id, stages[0].id, pipeline.company_id)
        leads = leads.where(tuple_(Lead.sort, Lead.id) < (after.sort, after.id))
    cards = _get_cards(db, stages, leads)

    board = []
    for stage in stages:
        lead_count, price_sum = totals.get(stage.id, (0, None))
        board.append(
            {
                "id": stage.id,
                "name": stage.name,
                "color": stage.color,
                "type": stage.type,
                "lead_count": lead_count,
                "price_sum": price_sum or Decimal("0.00"),
                "leads": cards[stage.id],
            }
        )
    return board
