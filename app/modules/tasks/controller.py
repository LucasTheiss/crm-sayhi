from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.core.shared_db import (
    Page,
    assert_responsible,
    assert_same_company,
    commit_or_409,
    get_company_scoped,
    get_or_404,
    list_company_scoped,
    resolve_company_id,
)
from app.modules.contacts.model import Contact
from app.modules.leads.model import Lead
from app.modules.tasks.model import Task
from app.modules.tasks.view import TaskCreate, TaskListView, TaskUpdate, TaskView
from app.modules.users.model import User

controller = APIRouter()

integrity_detail = "Não foi possível salvar a tarefa, recarregue a página e tente de novo"
refused_detail = (
    "Você só pode mudar o prazo da tarefa e concluí-la, e o resultado entra ao concluir. "
    "Peça o resto a um admin"
)


def _assert_references(db: Session, body: TaskCreate | TaskUpdate, company_id: int) -> None:
    if body.lead_id is not None:
        assert_same_company(get_or_404(db, Lead, body.lead_id), company_id)
    if body.contact_id is not None:
        assert_same_company(get_or_404(db, Contact, body.contact_id), company_id)
    if body.responsible_user_id is not None:
        assert_responsible(get_or_404(db, User, body.responsible_user_id), company_id)


@controller.post("", response_model=TaskView, status_code=201)
def create_task(
    body: TaskCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Task:
    company_id = resolve_company_id(db, current, body.company_id)
    _assert_references(db, body, company_id)
    task = Task(
        company_id=company_id, is_completed=False, **body.model_dump(exclude={"company_id"})
    )
    db.add(task)
    commit_or_409(db, integrity_detail)
    return task


@controller.get("", response_model=list[TaskListView])
def list_tasks(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
    lead_id: int | None = None,
    contact_id: int | None = None,
    responsible_user_id: int | None = None,
    is_completed: bool | None = None,
) -> list[Task]:
    return list_company_scoped(
        db,
        current,
        Task,
        page,
        company_id,
        Task.due_at,
        names={"lead_name": Task.lead_id, "contact_name": Task.contact_id},
        lead_id=lead_id,
        contact_id=contact_id,
        responsible_user_id=responsible_user_id,
        is_completed=is_completed,
    )


@controller.get("/{task_id}", response_model=TaskView)
def get_task(
    task_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Task:
    return get_company_scoped(db, current, Task, task_id)


# quem não é admin só faz o que deixa rastro no histórico
def _allowed_task_fields(current: User, task: Task, body: TaskUpdate) -> set[str]:
    if current.role == "admin":
        return set(TaskUpdate.model_fields)
    allowed = {"due_at"}
    if body.is_completed:
        # concluir de novo não muda nada, então clique duplo não dá erro
        allowed |= {"is_completed"} if task.is_completed else {"is_completed", "result"}
    return allowed


@controller.patch("/{task_id}", response_model=TaskView)
def update_task(
    task_id: int,
    body: TaskUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Task:
    task = get_company_scoped(db, current, Task, task_id, lock=True)
    sent = body.model_dump(exclude_unset=True)
    changes = {k: v for k, v in sent.items() if v is not None or k == "result"}
    if not changes.keys() <= _allowed_task_fields(current, task, body):
        raise HTTPException(status_code=403, detail=refused_detail)
    _assert_references(db, body, task.company_id)
    # TaskUpdate só deixa vir um com valor: o outro entra nulo e limpa o alvo antigo
    if body.lead_id is not None or body.contact_id is not None:
        task.lead_id, task.contact_id = body.lead_id, body.contact_id
    for field, value in changes.items():
        setattr(task, field, value)
    commit_or_409(db, integrity_detail)
    return task


@controller.delete("/{task_id}", status_code=204)
def delete_task(
    task_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> None:
    task = get_company_scoped(db, current, Task, task_id, lock=True)
    if current.role != "admin":
        raise HTTPException(status_code=403, detail=refused_detail)
    db.delete(task)
    commit_or_409(db, integrity_detail)
