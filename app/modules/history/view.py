from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Query
from pydantic import BaseModel, Field

from app.core.types import LeadOrContact, Name
from app.modules.history.enums import HistoryType

# uma página cheia de comentários no limite dá 1 MB
MAX_COMMENT = 5000


# Em vez de Page: o histórico recebe linha no topo o tempo todo, e o offset repetiria as de baixo
@dataclass
class Cursor:
    limit: Annotated[int, Query(ge=1, le=200)] = 50
    before_id: int | None = None


class HistoryCreate(LeadOrContact):
    text: Name = Field(max_length=MAX_COMMENT)


class HistoryUpdate(BaseModel):
    text: Name | None = Field(default=None, max_length=MAX_COMMENT)


class HistoryView(BaseModel):
    id: int
    company_id: int
    lead_id: int | None
    contact_id: int | None
    author_id: int | None
    author_name: str | None
    type: HistoryType
    payload: dict[str, Any]
    created_at: datetime
