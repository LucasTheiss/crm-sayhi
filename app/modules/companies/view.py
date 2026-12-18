from pydantic import BaseModel


class CompanyView(BaseModel):
    id: int
