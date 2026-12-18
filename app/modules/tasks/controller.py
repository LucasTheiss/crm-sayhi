from typing import Annotated
from fastapi import APIRouter, Depends
from fastapi.security import HTTPBearer

from app.core.database import get_db
from app.modules.tasks.model import Task


controller = APIRouter()
_bearer = HTTPBearer(auto_error=False)

@controller.post("", responseModel=TaskView, status_code=201)
def create_task(body: TaskCreate, db: Annotated[Session, Depends(get_db)]) -> Task:
    task = Task(body=)