from pydantic import BaseModel

from app.core.types import LeadOrContact


class TaggingCreate(LeadOrContact):
    tag_id: int


class TaggingView(BaseModel):
    id: int
    tag_id: int
    lead_id: int | None
    contact_id: int | None
