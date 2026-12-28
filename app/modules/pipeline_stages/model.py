from sqlalchemy import Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.pipeline_stages.enums import StageType
from app.modules.pipelines.model import Pipeline


class PipelineStage(Base):
    __tablename__ = "pipeline_stages"

    id: Mapped[int] = mapped_column(primary_key=True)
    pipeline_id: Mapped[int] = mapped_column(
        ForeignKey("pipelines.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    color: Mapped[str] = mapped_column(String(7))
    sort: Mapped[int]  # só entre as abertas: won e lost ficam no fim pelo type
    type: Mapped[StageType] = mapped_column(
        Enum(
            StageType,
            name="pipeline_stage_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda e: [m.value for m in e],
        )
    )

    # funil novo e etapas dele entram juntos no commit: num flush antes, erro de FK daria 500
    pipeline: Mapped[Pipeline] = relationship()
