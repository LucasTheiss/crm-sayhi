# O que o SQLite dos outros testes não prova: migrations, limite de inteiro, \u0000, acento e
# trava de linha. Mesmas fixtures do conftest, com `engine` trocado por um Postgres de verdade.
import asyncio
import os
import subprocess
import sys
from collections.abc import Iterator
from decimal import Decimal

import pytest
from docker.errors import DockerException
from httpx import AsyncClient, Response
from sqlalchemy import Engine, create_engine, func, text, update
from sqlalchemy.orm import Session
from testcontainers.community.postgres import PostgresContainer

from app.core.database import Base
from app.modules import Contact, Lead, LossReason, Pipeline, PipelineStage, Tag, Task, User
from app.modules.users.enums import TokenType
from app.modules.users.service import issue_token


@pytest.fixture(scope="module")
def migrated() -> Iterator[Engine]:
    try:
        container = PostgresContainer("postgres:16", driver="psycopg")
    except DockerException:
        if os.environ.get("CI"):
            raise
        pytest.skip("precisa do Docker ligado")
    with container:
        url = container.get_connection_url()
        # processo à parte: o alembic lê a URL do ambiente e troca a configuração de log
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env={**os.environ, "DATABASE_URL": url},
            check=True,
        )
        engine = create_engine(url)
        yield engine
        engine.dispose()


@pytest.fixture
def engine(migrated: Engine) -> Iterator[Engine]:
    yield migrated
    with migrated.begin() as connection:
        tables = ", ".join(Base.metadata.tables)
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.mark.asyncio
async def test_value_refused_by_postgres_is_422(
    client: AsyncClient, superadmin_header: dict, test_company: dict
) -> None:
    big = 2**31
    user = {"name": "Ana", "email": "ana@example.com", "password": "secret123"}
    for method, path, body in (
        ("GET", f"/users/{big}", None),
        ("PATCH", f"/users/{big}", {"name": "Ana"}),
        ("DELETE", f"/users/{big}", None),
        ("GET", f"/users?company_id={big}", None),
        ("POST", "/users", {**user, "company_id": big}),
        ("POST", "/users", {**user, "company_id": test_company["id"], "name": "a\x00b"}),
        ("GET", f"/companies/{big}", None),
        ("GET", f"/companies?company_id={big}", None),
        ("POST", "/companies", {"name": "a\x00b"}),
        ("PATCH", f"/companies/{test_company['id']}", {"name": "a\x00b"}),
    ):
        refused = await client.request(method, path, headers=superadmin_header, json=body)
        assert refused.status_code == 422, (method, path, body)
        assert refused.json() == {"detail": "Valor inválido, revise os dados enviados"}


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/companies", "/tags", "/loss_reasons"])
async def test_name_ignores_case_with_accent(
    client: AsyncClient, superadmin_header: dict, test_company: dict, path: str
) -> None:
    # um body só para todos: cada rota ignora o campo que não é dela
    body = {"company_id": test_company["id"], "color": "#ff0000"}
    for name, status in (("Ação", 201), ("AÇÃO", 409)):
        created = await client.post(path, headers=superadmin_header, json={**body, "name": name})
        assert created.status_code == status, name


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/users", "/companies"])
async def test_edit_and_delete_at_the_same_time(
    client: AsyncClient, db: Session, superadmin_header: dict, test_company: dict, path: str
) -> None:
    async def create(n: int) -> int:
        if path == "/companies":
            created = await client.post(path, headers=superadmin_header, json={"name": f"E{n}"})
            return created.json()["id"]
        user = User(
            name="Ana",
            email=f"ana{n}@example.com",
            password_hash="x",
            company_id=test_company["id"],
        )
        db.add(user)
        db.flush()
        # link pendente: editar e excluir travam também a linha dele
        issue_token(db, user, TokenType.PASSWORD_RESET)
        db.commit()
        return user.id

    # quem chega primeiro varia, então repete
    for n in range(20):
        url = f"{path}/{await create(n)}"
        changes = {"is_active": False} if path == "/users" else {"name": f"Nova {n}"}
        edited, deleted = await asyncio.gather(
            client.patch(url, headers=superadmin_header, json=changes),
            client.delete(url, headers=superadmin_header),
        )
        assert edited.status_code in (200, 404), edited.text
        assert deleted.status_code == 204, deleted.text


@pytest.mark.asyncio
async def test_reset_link_works_once_at_the_same_time(
    client: AsyncClient, db: Session, user_header: dict
) -> None:
    user = db.query(User).filter_by(email="user@example.com").one()
    token = issue_token(db, user, TokenType.PASSWORD_RESET)
    db.commit()
    body = {"token": token, "password": "nova12345"}
    answers = await asyncio.gather(
        *(client.post("/users/reset-password", json=body) for _ in range(5))
    )
    assert sorted(r.status_code for r in answers) == [204, 400, 400, 400, 400]


@pytest.mark.asyncio
async def test_last_of_two_orders_at_the_same_time_wins(
    client: AsyncClient, superadmin_header: dict, test_company: dict
) -> None:
    company = {"company_id": test_company["id"]}

    async def create() -> int:
        body = {**company, "name": "Vendas"}
        return (await client.post("/pipelines", headers=superadmin_header, json=body)).json()["id"]

    async def put(ids: list[int]) -> int:
        body = {**company, "pipeline_ids": ids}
        moved = await client.put("/pipelines/order", headers=superadmin_header, json=body)
        return moved.status_code

    a, b, c = [await create() for _ in range(3)]
    for _ in range(20):
        assert await put([a, b, c]) == 204
        assert await asyncio.gather(put([c, b, a]), put([b, a, c])) == [204, 204]
        listed = (await client.get("/pipelines", headers=superadmin_header)).json()
        # a ordem inteira de um dos dois: sem trava, saía uma terceira que ninguém pediu
        assert [row["id"] for row in listed] in ([c, b, a], [b, a, c])


# funil com duas etapas abertas e um lead na primeira
async def create_lead(client: AsyncClient, headers: dict) -> tuple[dict, list[int]]:
    async def create(path: str, **body) -> dict:
        return (await client.post(path, headers=headers, json={"name": "Vendas", **body})).json()

    me = (await client.get("/users/me", headers=headers)).json()["id"]
    pipeline_id = (await create("/pipelines"))["id"]
    await create("/pipeline_stages", pipeline_id=pipeline_id, color="#f59e0b")
    path = f"/pipeline_stages?pipeline_id={pipeline_id}"
    stages = [row["id"] for row in (await client.get(path, headers=headers)).json()]
    return await create("/leads", stage_id=stages[0], responsible_user_id=me), stages


# o outro pedido já gravou em `db` e só faz o commit com este esperando: assim a corrida é certa
async def patch_before_commit(
    client: AsyncClient,
    db: Session,
    path: str,
    headers: dict,
    changes: dict | None,
    method: str = "PATCH",
) -> Response:
    patching = asyncio.create_task(client.request(method, path, headers=headers, json=changes))
    waiting = text("SELECT count(*) FROM pg_locks WHERE NOT granted")
    while not (patching.done() or db.scalar(waiting)):
        await asyncio.sleep(0.01)
    db.commit()
    return await patching


@pytest.mark.asyncio
async def test_lead_moved_while_another_request_closes_it(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, (_, contacted, _, lost) = await create_lead(client, admin_header)
    reason = await client.post("/loss_reasons", headers=admin_header, json={"name": "Preço"})
    closing = {"stage_id": lost, "loss_reason_id": reason.json()["id"]}
    path = f"/leads/{lead['id']}"

    db.execute(update(Lead).values(**closing, closed_at=func.now()))
    moving = await patch_before_commit(client, db, path, admin_header, {"stage_id": contacted})
    moved = moving.json()
    assert moved == {**lead, "stage_id": contacted, "updated_at": moved["updated_at"]}
    # sem trava, a etapa ficava aberta com a data e o motivo do outro pedido
    assert (await client.get(path, headers=admin_header)).json() == moved

    # closed_at é calculado na API, e o SQLite não prova que volta igual: ele perde o fuso
    closed = (await client.patch(path, headers=admin_header, json=closing)).json()
    assert closed["closed_at"] is not None
    assert (await client.get(path, headers=admin_header)).json() == closed

    # nem que o evento guarda a mesma data, ao fechar e ao reabrir
    await client.patch(path, headers=admin_header, json={"stage_id": contacted})
    timeline = await client.get(f"/history?lead_id={lead['id']}&limit=2", headers=admin_header)
    reopening, closing_event = [row["payload"] for row in timeline.json()]
    assert closing_event["after"]["closed_at"] == closed["closed_at"]
    assert reopening["before"]["closed_at"] == closed["closed_at"]


@pytest.mark.asyncio
async def test_lead_moved_while_its_pipeline_is_deleted(
    client: AsyncClient, admin_header: dict
) -> None:
    for _ in range(20):
        lead, (_, contacted, *_) = await create_lead(client, admin_header)
        moved, deleted = await asyncio.gather(
            client.patch(
                f"/leads/{lead['id']}", headers=admin_header, json={"stage_id": contacted}
            ),
            client.delete(f"/pipelines/{lead['pipeline_id']}", headers=admin_header),
        )
        # com FOR UPDATE no lead, os dois esperavam um pelo outro e um deles dava 500
        assert (moved.status_code, deleted.status_code) == (200, 409)


@pytest.mark.asyncio
async def test_task_moved_while_another_request_moves_it(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    async def create(path: str, **body) -> dict:
        return (await client.post(path, headers=admin_header, json=body)).json()

    lead, stages = await create_lead(client, admin_header)
    record = {"name": "Ana", "responsible_user_id": lead["responsible_user_id"]}
    other = await create("/leads", **record, stage_id=stages[0])
    contact = await create("/contacts", **record)
    body = {"type": "call", "text": "Ligar", "due_at": "2026-12-31T12:00:00-03:00"}
    task = await create("/tasks", **record, **body, lead_id=lead["id"])
    path = f"/tasks/{task['id']}"
    # o SQLite não prova que a data volta igual à que o POST respondeu: ele perde o fuso
    assert (await client.get(path, headers=admin_header)).json() == task

    db.execute(update(Task).values(lead_id=None, contact_id=contact["id"]))
    change = {"lead_id": other["id"]}
    moved = await patch_before_commit(client, db, path, admin_header, change)
    # sem trava, os dois alvos ficavam preenchidos, e o CHECK recusava o pedido (409)
    assert moved.status_code == 200
    assert moved.json() == {**task, **change}
    assert (await client.get(path, headers=admin_header)).json() == moved.json()


@pytest.mark.asyncio
async def test_deadlock_asks_to_try_again(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    record = {"name": "Ana", "responsible_user_id": lead["responsible_user_id"]}
    contact = await client.post("/contacts", headers=admin_header, json=record)
    path, change = f"/leads/{lead['id']}", {"contact_id": contact.json()["id"]}

    # o pedido trava o lead e espera o contato, que é de `db`; no commit, `db` espera o lead
    db.execute(text("SET LOCAL deadlock_timeout = '10s'"))  # quem desiste é sempre o pedido
    db.get_one(Contact, change["contact_id"], with_for_update=True)
    db.get_one(Lead, lead["id"]).name = "Loja"
    refused = await patch_before_commit(client, db, path, admin_header, change)
    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "Outro pedido mexeu nos mesmos dados ao mesmo tempo, tente de novo"
    }
    repeated = (await client.patch(path, headers=admin_header, json=change)).json()
    assert (repeated["name"], repeated["contact_id"]) == ("Loja", change["contact_id"])


def test_lead_checks_the_pipeline_before_the_stage(migrated: Engine) -> None:
    query = """
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'leads'::regclass AND contype = 'f' ORDER BY oid
    """
    with migrated.connect() as connection:
        fks = connection.scalars(text(query)).all()
    # o motivo está na migration de leads; quem recriar uma das duas FKs recria a outra
    assert fks.index("fk_leads_pipeline_id") < fks.index("fk_leads_stage_id")


# o "antes" do evento sai do que foi lido: sem trava, seria o de antes do outro pedido
@pytest.mark.asyncio
@pytest.mark.parametrize("model", [Lead, Contact, Pipeline, PipelineStage, Tag, LossReason])
async def test_event_starts_from_what_the_other_request_left(
    client: AsyncClient, db: Session, admin_header: dict, user_header: dict, model: type[Base]
) -> None:
    lead, _ = await create_lead(client, admin_header)
    admin_id = lead["responsible_user_id"]
    user_id = (await client.get("/users/me", headers=user_header)).json()["id"]
    # um body só para todos: cada rota ignora o campo que não é dela
    body = {"name": "Ana", "color": "#ff0000", "pipeline_id": lead["pipeline_id"]}
    body["responsible_user_id"] = admin_id
    table = model.__tablename__
    created = (await client.post(f"/{table}", headers=admin_header, json=body)).json()
    record, path = db.get_one(model, created["id"]), f"/{table}/{created['id']}"

    field, first, second = {
        Lead: ("price", Decimal("10.00"), "20.00"),
        Contact: ("responsible_user_id", user_id, admin_id),
    }.get(model, ("name", "Bia", "Carla"))
    setattr(record, field, first)
    db.flush()
    patched = await patch_before_commit(client, db, path, admin_header, {field: second})
    assert patched.status_code == 200
    target = {Lead: "?lead_id=", Contact: "?contact_id="}.get(model)
    url = f"/history{target}{created['id']}" if target else "/history/company"
    last, previous, *_ = (await client.get(url, headers=admin_header)).json()
    assert (last["author_id"], previous["author_id"]) == (admin_id, None)  # `db` não tem autor
    assert last["payload"]["before"] == previous["payload"]["after"]

    # excluir duas vezes: sem trava, as duas respondiam 204 e cada uma deixava um evento
    db.delete(record)
    db.flush()
    gone = await patch_before_commit(client, db, path, admin_header, None, "DELETE")
    assert gone.status_code == 404
    listed = await client.get("/history/company?limit=200", headers=admin_header)
    events = [row for row in listed.json() if row["type"] == "deleted"]
    assert len([row for row in events if row["payload"]["record"]["table"] == table]) == 1


@pytest.mark.asyncio
async def test_stage_created_while_its_pipeline_is_deleted(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    pipeline = await client.post("/pipelines", headers=admin_header, json={"name": "Vendas"})
    pipeline_id = pipeline.json()["id"]
    # a trava de DELETE /pipelines, que ainda vai ler as etapas
    db.delete(db.get_one(Pipeline, pipeline_id, with_for_update={"key_share": True}))
    stage = {"pipeline_id": pipeline_id, "name": "Contato", "color": "#ff0000"}
    refused = await patch_before_commit(client, db, "/pipeline_stages", admin_header, stage, "POST")
    # sem trava, a etapa entrava e podia sair com o funil sem deixar evento
    assert refused.status_code == 404


@pytest.mark.asyncio
async def test_task_completed_while_its_lead_is_deleted(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    body = {"name": "Ana", "type": "call", "text": "Ligar", "due_at": "2026-12-31T15:00:00Z"}
    body |= {field: lead[field] for field in ("stage_id", "responsible_user_id")}
    done = {"is_completed": True}

    async def create_task() -> tuple[int, str]:
        created = await client.post("/leads", headers=admin_header, json=body)
        lead_id = created.json()["id"]
        task = await client.post("/tasks", headers=admin_header, json={**body, "lead_id": lead_id})
        return lead_id, f"/tasks/{task.json()['id']}"

    # o pedido trava a tarefa e espera o lead, que é de `db`; no commit, `db` espera a tarefa
    lead_id, path = await create_task()
    db.execute(text("SET LOCAL deadlock_timeout = '10s'"))  # quem desiste é sempre o pedido
    db.delete(db.get_one(Lead, lead_id, with_for_update=True))
    refused = await patch_before_commit(client, db, path, admin_header, done)
    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "Outro pedido mexeu nos mesmos dados ao mesmo tempo, tente de novo"
    }

    # os dois pela API: quem chega primeiro varia, então repete
    for _ in range(5):
        lead_id, path = await create_task()
        completed, deleted = await asyncio.gather(
            client.patch(path, headers=admin_header, json=done),
            client.delete(f"/leads/{lead_id}", headers=admin_header),
        )
        assert (completed.status_code, deleted.status_code) in (
            (200, 204),
            (404, 204),
            (409, 204),
            (200, 409),
        )


@pytest.mark.asyncio
async def test_comment_while_the_lead_is_deleted(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    body = {"lead_id": lead["id"], "text": "Oi"}
    db.delete(db.get_one(Lead, lead["id"]))
    db.flush()
    refused = await patch_before_commit(client, db, "/history", admin_header, body, "POST")
    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "Não foi possível salvar o comentário, recarregue a página e tente de novo"
    }

    # quem chega primeiro varia, então repete
    record = {field: lead[field] for field in ("name", "stage_id", "responsible_user_id")}
    for _ in range(20):
        created = await client.post("/leads", headers=admin_header, json=record)
        body["lead_id"] = created.json()["id"]
        commented, deleted = await asyncio.gather(
            client.post("/history", headers=admin_header, json=body),
            client.delete(f"/leads/{body['lead_id']}", headers=admin_header),
        )
        assert commented.status_code in (201, 404, 409), commented.text
        assert deleted.status_code == 204, deleted.text


@pytest.mark.asyncio
async def test_comment_with_null_character_is_422(client: AsyncClient, admin_header: dict) -> None:
    lead, _ = await create_lead(client, admin_header)
    body = {"lead_id": lead["id"], "text": "a\x00b"}
    refused = await client.post("/history", headers=admin_header, json=body)
    assert refused.status_code == 422
    assert refused.json() == {"detail": "Valor inválido, revise os dados enviados"}
