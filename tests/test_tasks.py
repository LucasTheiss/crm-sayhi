from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules import Task
from app.modules.tasks.enums import TaskType


# tasks ainda não tem rota: o teste vai direto ao model
@pytest.mark.asyncio
async def test_task_targets_exactly_one_record(
    db: Session, client: AsyncClient, admin_header: dict, test_company: dict
) -> None:
    async def create(path: str, **body) -> int:
        return (await client.post(path, headers=admin_header, json=body)).json()["id"]

    me = (await client.get("/users/me", headers=admin_header)).json()
    pipeline_id = await create("/pipelines", name="Vendas")
    body = {"name": "Ana", "responsible_user_id": me["id"]}
    lead_id = await create("/leads", **body, pipeline_id=pipeline_id)
    contact_id = await create("/contacts", **body)

    for target, valid in (
        ({"lead_id": lead_id}, True),
        ({"contact_id": contact_id}, True),
        ({}, False),
        ({"lead_id": lead_id, "contact_id": contact_id}, False),
    ):
        db.add(
            Task(
                company_id=test_company["id"],
                responsible_user_id=me["id"],
                type=TaskType.FOLLOW_UP,
                text="Ligar",
                due_at=datetime(2026, 12, 31, tzinfo=UTC),
                is_completed=False,
                result="",
                **target,
            )
        )
        if valid:
            db.commit()
        else:
            with pytest.raises(IntegrityError, match="ck_tasks_target"):
                db.commit()
            db.rollback()

    assert db.scalars(text("SELECT DISTINCT type FROM tasks")).all() == ["follow_up"]
