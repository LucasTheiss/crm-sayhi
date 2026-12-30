from sqlalchemy import Select, case, select

from app.modules.pipeline_stages.enums import StageType
from app.modules.pipeline_stages.model import PipelineStage


# na ordem do funil: as abertas, depois ganho e perdido
def select_stages(pipeline_id: int) -> Select[PipelineStage]:
    open_won_lost = case(
        (PipelineStage.type == StageType.OPEN, 0), (PipelineStage.type == StageType.WON, 1), else_=2
    )
    return (
        select(PipelineStage)
        .where(PipelineStage.pipeline_id == pipeline_id)
        .order_by(open_won_lost, PipelineStage.sort, PipelineStage.id)
    )
