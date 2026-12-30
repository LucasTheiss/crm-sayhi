from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_admin
from app.core.database import get_db
from app.core.shared_db import (
    Page,
    commit_or_409,
    get_company_scoped,
    get_or_404,
    next_sort,
    reorder,
)
from app.modules.pipeline_stages.enums import StageType
from app.modules.pipeline_stages.model import PipelineStage
from app.modules.pipeline_stages.view import (
    PipelineStageCreate,
    PipelineStageOrder,
    PipelineStageUpdate,
    PipelineStageView,
)
from app.modules.pipelines.model import Pipeline
from app.modules.users.model import User

controller = APIRouter()

integrity_detail = "Não foi possível salvar a etapa, recarregue a página e tente de novo"
in_use_detail = "Etapa em uso, mova os negócios para outra etapa antes de excluir"


def _get_stage(db: Session, current: User, stage_id: int, lock: bool = False) -> PipelineStage:
    stage = get_or_404(db, PipelineStage, stage_id, lock)
    get_company_scoped(db, current, Pipeline, stage.pipeline_id)
    return stage


@controller.post("", response_model=PipelineStageView, status_code=201)
def create_pipeline_stage(
    body: PipelineStageCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> PipelineStage:
    # trava o funil: excluído agora, levaria a etapa nova sem gravar no histórico
    get_company_scoped(db, current, Pipeline, body.pipeline_id, lock=True)
    stage = PipelineStage(
        type=StageType.OPEN,
        sort=next_sort(db, PipelineStage, pipeline_id=body.pipeline_id),
        **body.model_dump(),
    )
    db.add(stage)
    commit_or_409(db, integrity_detail)
    return stage


@controller.get("", response_model=list[PipelineStageView])
def list_pipeline_stages(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    pipeline_id: int,
) -> list[PipelineStage]:
    get_company_scoped(db, current, Pipeline, pipeline_id)
    open_won_lost = case(
        (PipelineStage.type == StageType.OPEN, 0), (PipelineStage.type == StageType.WON, 1), else_=2
    )
    query = (
        select(PipelineStage)
        .where(PipelineStage.pipeline_id == pipeline_id)
        .order_by(open_won_lost, PipelineStage.sort, PipelineStage.id)
        .limit(page.limit)
        .offset(page.offset)
    )
    return list(db.scalars(query))


@controller.put("/order", status_code=204)
def reorder_pipeline_stages(
    body: PipelineStageOrder,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    get_company_scoped(db, current, Pipeline, body.pipeline_id)
    reorder(db, PipelineStage, body.stage_ids, pipeline_id=body.pipeline_id, type=StageType.OPEN)
    commit_or_409(db, integrity_detail)


@controller.get("/{stage_id}", response_model=PipelineStageView)
def get_pipeline_stage(
    stage_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> PipelineStage:
    return _get_stage(db, current, stage_id)


@controller.patch("/{stage_id}", response_model=PipelineStageView)
def update_pipeline_stage(
    stage_id: int,
    body: PipelineStageUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> PipelineStage:
    stage = _get_stage(db, current, stage_id, lock=True)
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(stage, field, value)
    commit_or_409(db, integrity_detail)
    return stage


@controller.delete("/{stage_id}", status_code=204)
def delete_pipeline_stage(
    stage_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    # trava o funil antes de contar, senão dois pedidos juntos excluem as duas últimas abertas; e
    # antes da etapa, como DELETE /pipelines, senão os dois dão deadlock
    pipeline_id = _get_stage(db, current, stage_id).pipeline_id
    get_or_404(db, Pipeline, pipeline_id, lock=True)
    stage = _get_stage(db, current, stage_id, lock=True)
    if stage.type != StageType.OPEN:
        raise HTTPException(
            status_code=400, detail="As etapas de ganho e de perda não podem ser excluídas"
        )
    open_stages = select(func.count()).where(
        PipelineStage.pipeline_id == stage.pipeline_id, PipelineStage.type == StageType.OPEN
    )
    if db.scalar(open_stages) == 1:
        raise HTTPException(
            status_code=400,
            detail="O funil precisa de uma etapa aberta, crie outra antes de excluir esta",
        )
    db.delete(stage)
    commit_or_409(db, in_use_detail)
