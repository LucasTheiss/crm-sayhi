from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_admin
from app.core.database import get_db
from app.core.shared_db import (
    Page,
    commit_or_409,
    get_company_scoped,
    list_company_scoped,
    next_sort,
    reorder,
    resolve_company_id,
)
from app.modules.pipelines.model import Pipeline
from app.modules.pipelines.service import add_with_initial_stages, get_board
from app.modules.pipelines.view import (
    BoardFilter,
    BoardStage,
    PipelineCreate,
    PipelineOrder,
    PipelineUpdate,
    PipelineView,
)
from app.modules.users.model import User

controller = APIRouter()

integrity_detail = "Não foi possível salvar o funil, recarregue a página e tente de novo"
in_use_detail = "Funil em uso, mova os negócios para outro funil antes de excluir"


@controller.post("", response_model=PipelineView, status_code=201)
def create_pipeline(
    body: PipelineCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> Pipeline:
    company_id = resolve_company_id(db, current, body.company_id)
    pipeline = Pipeline(
        company_id=company_id,
        sort=next_sort(db, Pipeline, company_id=company_id),
        **body.model_dump(exclude={"company_id"}),
    )
    add_with_initial_stages(db, pipeline)
    commit_or_409(db, integrity_detail)
    return pipeline


@controller.get("", response_model=list[PipelineView])
def list_pipelines(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
) -> list[Pipeline]:
    return list_company_scoped(
        db, current, Pipeline, page, company_id, Pipeline.is_pinned.desc(), Pipeline.sort
    )


@controller.put("/order", status_code=204)
def reorder_pipelines(
    body: PipelineOrder,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    company_id = resolve_company_id(db, current, body.company_id)
    reorder(db, Pipeline, body.pipeline_ids, company_id=company_id)
    commit_or_409(db, integrity_detail)


@controller.get("/{pipeline_id}", response_model=PipelineView)
def get_pipeline(
    pipeline_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Pipeline:
    return get_company_scoped(db, current, Pipeline, pipeline_id)


@controller.get("/{pipeline_id}/board", response_model=list[BoardStage])
def get_pipeline_board(
    pipeline_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    filters: Annotated[BoardFilter, Query()],
) -> list[dict[str, Any]]:
    return get_board(db, get_company_scoped(db, current, Pipeline, pipeline_id), filters)


@controller.patch("/{pipeline_id}", response_model=PipelineView)
def update_pipeline(
    pipeline_id: int,
    body: PipelineUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> Pipeline:
    pipeline = get_company_scoped(db, current, Pipeline, pipeline_id, lock=True)
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(pipeline, field, value)
    commit_or_409(db, integrity_detail)
    return pipeline


@controller.delete("/{pipeline_id}", status_code=204)
def delete_pipeline(
    pipeline_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    db.delete(get_company_scoped(db, current, Pipeline, pipeline_id, lock=True))
    commit_or_409(db, in_use_detail)
