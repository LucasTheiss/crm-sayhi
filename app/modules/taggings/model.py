from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Tagging(Base):
    __tablename__ = "taggings"
    __table_args__ = (
        CheckConstraint("(lead_id IS NULL) <> (contact_id IS NULL)", name="ck_taggings_target"),
        # o alvo vem antes: assim o unique também serve à lista de tags de um lead ou contato
        UniqueConstraint("lead_id", "tag_id", name="uq_taggings_lead_id_tag_id"),
        UniqueConstraint("contact_id", "tag_id", name="uq_taggings_contact_id_tag_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # o índice é para excluir a tag
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), index=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"))
