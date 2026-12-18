from pydantic import BaseModel


class ContactView(BaseModel):
    id: int
