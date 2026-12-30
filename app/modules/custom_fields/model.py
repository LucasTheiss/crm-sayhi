from typing import Any

from sqlalchemy import Enum, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.modules.custom_fields.enums import CustomFieldType, EntityType


class CustomField(Base):
    __tablename__ = "custom_fields"
    __table_args__ = (
        # empresa e entidade na frente: serve também à lista e a quem valida os valores
        Index(
            "uq_custom_fields_company_id_entity_type_name_lower",
            "company_id",
            "entity_type",
            text("lower(name)"),
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    entity_type: Mapped[EntityType] = mapped_column(
        Enum(
            EntityType,
            name="custom_field_entity_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda e: [m.value for m in e],
        )
    )
    name: Mapped[str] = mapped_column(String(100))
    type: Mapped[CustomFieldType] = mapped_column(
        Enum(
            CustomFieldType,
            name="custom_field_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda e: [m.value for m in e],
        )
    )
    # [{"id": 1, "name": "Indicação"}] em select e multiselect, [] nos outros
    options: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    required: Mapped[bool]
    sort: Mapped[int]
