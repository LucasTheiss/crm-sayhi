from sqlalchemy.orm import Session

from app.modules.pipeline_stages.enums import StageType
from app.modules.pipeline_stages.model import PipelineStage
from app.modules.pipelines.model import Pipeline

INITIAL_STAGES = (
    ("Novo", "#3b82f6", StageType.OPEN),
    ("Ganho", "#16a34a", StageType.WON),
    ("Perdido", "#dc2626", StageType.LOST),
)


def add_with_initial_stages(db: Session, pipeline: Pipeline) -> None:
    db.add(pipeline)  # antes das etapas, para o evento dele no histórico também vir antes
    db.add_all(
        PipelineStage(pipeline=pipeline, name=name, color=color, type=type, sort=1)
        for name, color, type in INITIAL_STAGES
    )
