from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import ColumnElement, and_, exists, func, select
from sqlalchemy.orm import Session

from app.core.search import has, has_all, split_words
from app.core.shared_db import assert_same_company, get_or_404, next_sort
from app.modules.contacts.model import Contact
from app.modules.leads.model import Lead
from app.modules.pipeline_stages.enums import StageType
from app.modules.pipeline_stages.model import PipelineStage
from app.modules.pipelines.model import Pipeline


def get_stage(db: Session, stage_id: int, company_id: int) -> PipelineStage:
    stage = get_or_404(db, PipelineStage, stage_id)
    assert_same_company(get_or_404(db, Pipeline, stage.pipeline_id), company_id)
    return stage


def get_entry_stage(db: Session, pipeline_id: int, company_id: int) -> PipelineStage:
    stage = db.scalar(
        select(PipelineStage)
        .where(PipelineStage.pipeline_id == pipeline_id, PipelineStage.type == StageType.OPEN)
        .order_by(PipelineStage.sort, PipelineStage.id)
        .limit(1)
    )
    # só depois da etapa: funil excluído entre as duas leituras dá 404, e não "sem etapa aberta"
    assert_same_company(get_or_404(db, Pipeline, pipeline_id), company_id)
    if stage is None:
        raise HTTPException(
            status_code=400,
            detail="O funil não tem etapa aberta, crie uma antes de cadastrar o negócio",
        )
    return stage


def set_stage(db: Session, lead: Lead, stage: PipelineStage, loss_reason_id: int | None) -> None:
    # lead novo ainda não tem etapa: conta como aberto
    before = db.get_one(PipelineStage, lead.stage_id).type if lead.stage_id else StageType.OPEN
    if stage.type != StageType.LOST:
        if loss_reason_id is not None:
            raise HTTPException(
                status_code=400,
                detail="Só negócio perdido tem motivo da perda, tire o motivo ou mude a etapa",
            )
        lead.loss_reason_id = None
    elif loss_reason_id is not None:
        lead.loss_reason_id = loss_reason_id
    elif lead.loss_reason_id is None:
        raise HTTPException(status_code=400, detail="Informe o motivo da perda")
    if stage.type != before:
        lead.closed_at = None if stage.type == StageType.OPEN else datetime.now(UTC)
    lead.pipeline_id = stage.pipeline_id
    lead.stage_id = stage.id


# um card que a tela viu na etapa: se ele já saiu de lá, a tela está velha
def get_card(db: Session, lead_id: int, stage_id: int, company_id: int) -> Lead:
    card = get_or_404(db, Lead, lead_id)
    assert_same_company(card, company_id)
    if card.stage_id != stage_id:
        raise HTTPException(
            status_code=400, detail="A etapa mudou, recarregue a página e tente de novo"
        )
    return card


# põe o card logo abaixo de `after_lead_id`, na etapa em que o lead já está; nulo é o topo
def set_sort(db: Session, lead: Lead, after_lead_id: int | None) -> None:
    if not db.is_modified(lead):  # mudar só a ordem não conta como edição
        lead.updated_at = Lead.updated_at
    # um por vez na etapa: dois juntos empatariam, e nenhum card caberia mais entre eles
    get_or_404(db, PipelineStage, lead.stage_id, lock=True)
    stage = {"stage_id": lead.stage_id, "company_id": lead.company_id}
    if after_lead_id is None:
        lead.sort = Decimal(next_sort(db, Lead, **stage))
        return
    after = get_card(db, after_lead_id, **stage)
    if after is lead:
        raise HTTPException(status_code=400, detail="O negócio não pode ficar abaixo dele mesmo")
    below = (
        select(Lead.sort)
        .filter_by(**stage)
        .where(Lead.sort < after.sort, Lead.id != lead.id)
        .order_by(Lead.sort.desc())
        .limit(1)
    )
    low = func.coalesce(below.scalar_subquery(), after.sort - 2)
    # shortcut: cada card solto no mesmo vão soma uma casa, e depois de 5 mil o índice recusa a
    # linha, renumerar a etapa se ocorrer. No Postgres, * 0.5 é exato; / 2 e Decimal arredondam
    lead.sort = db.scalars(select((after.sort + low) * Decimal("0.5"))).one()


# uma condição para cada nome que pode ter a palavra mais longa
def search_leads(search: str) -> list[ColumnElement[bool]]:
    words = split_words(search)
    if not words:
        return []
    contact_name = select(Contact.name).where(Contact.id == Lead.contact_id).scalar_subquery()
    # o índice acha 3 letras seguidas: com menos, o Postgres leria os leads de todas as empresas
    if len(words[0]) < 3:
        return [has_all(words, Lead.name, contact_name)]
    return [
        and_(has(Lead.name, words[0]), has_all(words[1:], Lead.name, contact_name)),
        exists().where(
            Contact.id == Lead.contact_id,
            Contact.company_id == Lead.company_id,  # já é: escrito, o Postgres lê menos contatos
            has(Contact.name, words[0]),
            has_all(words[1:], Lead.name, Contact.name),
        ),
    ]
