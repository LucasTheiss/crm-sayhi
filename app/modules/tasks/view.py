from pydantic import BaseModel


class TaskView(BaseModel):
    id: int
