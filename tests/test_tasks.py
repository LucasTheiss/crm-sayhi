from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules import Contact, Lead, Task
from app.modules.tasks.enums import TaskType


# tasks ainda não tem rota: o teste vai direto ao model
@pytest.mark.asyncio
async def test_task_targets_exactly_one_record(
    db: Session, client: AsyncClient, superadmin_header: dict, test_company: dict
) -> None:
    me = (await client.get("/users/me", headers=superadmin_header)).json()
    contact = Contact(id=1, company_id=test_company["id"], responsible_user_id=me["id"], name="Ana")
    db.add_all([Lead(id=1), contact])
    db.commit()

    for target, valid in (
        ({"lead_id": 1}, True),
        ({"contact_id": 1}, True),
        ({}, False),
        ({"lead_id": 1, "contact_id": 1}, False),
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
