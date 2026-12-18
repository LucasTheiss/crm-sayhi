from pydantic import BaseModel


class LeadView(BaseModel):
    id: int
