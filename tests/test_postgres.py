# O que o SQLite não prova: migrations, limite de inteiro, \u0000, acento, trava, pool e jsonb.
# Rodam sempre em Postgres; os dos outros arquivos, só no CI.
import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from itertools import count, product

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import Dialect, Engine, event, func, select, text, update
from sqlalchemy.orm import Session

from app.core import database
from app.core.auth import access_token
from app.core.database import POOL_SIZE, Base, get_db
from app.main import app
from app.modules import (
    Company,
    Contact,
    CustomField,
    Lead,
    LossReason,
    Pipeline,
    PipelineStage,
    Tag,
    Task,
    User,
)
from app.modules.custom_fields.service import (
    clear_values,
    get_with_new_values,
    new_values,
    set_options,
)
from app.modules.custom_fields.view import OptionUpdate
from app.modules.leads.service import set_sort
from app.modules.users.enums import TokenType
from app.modules.users.service import (
    change_email,
    change_password,
    consume_token,
    issue_token,
)


@pytest.fixture
def engine(postgres: Engine) -> Engine:
    return postgres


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
@pytest.mark.parametrize("path", ["/companies", "/tags", "/loss_reasons", "/custom_fields"])
async def test_name_ignores_case_with_accent(
    client: AsyncClient, superadmin_header: dict, test_company: dict, path: str
) -> None:
    # um body só para todos: cada rota ignora o campo que não é dela
    body = {"company_id": test_company["id"], "color": "#ff0000"}
    body |= {"entity_type": "lead", "type": "text"}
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


# quem usa o link segura ele, e só no commit revoga os outros e grava o usuário
@pytest.mark.asyncio
async def test_account_changed_while_its_link_is_used(
    client: AsyncClient, db: Session, superadmin_header: dict, test_company: dict
) -> None:
    numbers = count()

    # dois links pendentes, e o usado é o mais novo: quem revoga os dois passa antes pelo outro
    def create_user(type: TokenType) -> tuple[User, str]:
        email = f"ana{next(numbers)}@example.com"
        user = User(name="Ana", email=email, password_hash="x", company_id=test_company["id"])
        db.add(user)
        db.flush()
        [other] = set(TokenType) - {type}
        issue_token(db, user, other)
        token = issue_token(db, user, type, f"novo-{email}")
        db.commit()
        return user, token

    links = (
        (
            TokenType.PASSWORD_RESET,
            "/users/reset-password",
            lambda user: change_password(db, user, "nova12345"),
        ),
        (
            TokenType.EMAIL_CHANGE,
            "/users/me/email/confirm",
            lambda user: change_email(db, user, f"novo-{user.email}"),
        ),
    )
    edits = (("PATCH", {"is_active": False}, 200), ("DELETE", None, 204))
    for (type, url, use), (method, body, done) in product(links, edits):
        user, token = create_user(type)
        consume_token(db, token, type)
        event.listen(db, "before_commit", lambda _: use(user), once=True)
        path = f"/users/{user.id}"
        changed = await patch_before_commit(client, db, path, superadmin_header, body, method)
        assert changed.status_code == done, (url, method, changed.text)

        # os dois pela API: quem chega primeiro varia, então repete
        for _ in range(5):
            user, token = create_user(type)
            headers = {"Authorization": f"Bearer {access_token(user)}"}
            link = {"token": token, "password": "nova12345"}
            used, changed = await asyncio.gather(
                client.post(url, headers=headers, json=link),
                client.request(method, f"/users/{user.id}", headers=superadmin_header, json=body),
            )
            # 400: o link já tinha sido revogado; 401: a conta já não entrava
            assert used.status_code in (200, 204, 400, 401), (url, method, used.text)
            assert changed.status_code == done, (url, method, changed.text)


# pedir outro link segura o antigo, e gravar o novo confere o usuário que o pedido já travou
@pytest.mark.asyncio
async def test_account_changed_while_another_link_is_requested(
    client: AsyncClient, db: Session, superadmin_header: dict, user_header: dict
) -> None:
    user = db.query(User).filter_by(email="user@example.com").one()
    for method, path, status in (
        ("POST", "/users/reset-password", 400),
        ("PATCH", f"/users/{user.id}", 200),
        ("DELETE", f"/users/{user.id}", 204),
    ):
        old = issue_token(db, user, TokenType.PASSWORD_RESET)
        db.commit()
        issue_token(db, user, TokenType.PASSWORD_RESET)
        # um body só para todas: cada rota ignora o campo que não é dela
        body = {"token": old, "password": "nova12345", "is_active": False}
        answer = await patch_before_commit(client, db, path, superadmin_header, body, method)
        assert answer.status_code == status, (method, answer.text)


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
        assert (moved.status_code, deleted.status_code) == (200, 409)
        # com FOR UPDATE no lead, um esperava o outro, e deadlock também é 409
        assert deleted.json() == {
            "detail": "Funil em uso, mova os negócios para outro funil antes de excluir"
        }


# os cards da etapa, de cima para baixo
def cards(db: Session) -> list[int]:
    return list(db.scalars(select(Lead.id).order_by(Lead.sort.desc(), Lead.id.desc())))


async def drop(client: AsyncClient, headers: dict, lead_id: int, after: int) -> None:
    changes = {"after_lead_id": after}
    moved = await client.patch(f"/leads/{lead_id}", headers=headers, json=changes)
    assert moved.status_code == 200, moved.text


# sempre em segundo lugar, cada card cai no meio do vão do anterior: a conta não pode arredondar
@pytest.mark.asyncio
async def test_many_cards_dropped_in_the_same_gap(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    record = {name: lead[name] for name in ("name", "stage_id", "responsible_user_id")}
    for _ in range(2):
        await client.post("/leads", headers=admin_header, json=record)
    first, below, last = cards(db)
    for n in range(150):
        await drop(client, admin_header, last, first)
        below, last = last, below
        assert cards(db) == [first, below, last], n


@pytest.mark.asyncio
async def test_two_cards_enter_the_same_place_at_the_same_time(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    record = {name: lead[name] for name in ("name", "stage_id", "responsible_user_id")}
    await asyncio.gather(
        *(client.post("/leads", headers=admin_header, json=record) for _ in range(9))
    )
    assert len({*db.scalars(select(Lead.sort))}) == 10

    a, b, c, *rest = cards(db)
    # `b` é o mais novo: se empatassem, ficaria em cima de `c`, que foi solto depois
    set_sort(db, db.get_one(Lead, b), a)
    path, changes = f"/leads/{c}", {"after_lead_id": a}
    moved = await patch_before_commit(client, db, path, admin_header, changes)
    assert moved.status_code == 200, moved.text
    assert cards(db) == [a, c, b, *rest]

    # quem chega primeiro varia, então repete
    move = partial(drop, client, admin_header)
    for _ in range(20):
        await asyncio.gather(move(b, a), move(c, a))
        assert sorted(cards(db)[1:3]) == sorted([b, c])
        # um embaixo do outro: quem travasse também o card de cima daria deadlock
        await asyncio.gather(move(b, c), move(c, b))


@pytest.mark.asyncio
async def test_pipeline_deleted_while_a_lead_enters_it(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    gone, (stage_id, *_) = await create_lead(client, admin_header)
    await client.delete(f"/leads/{gone['id']}", headers=admin_header)
    moving = db.get_one(Lead, lead["id"])
    moving.pipeline_id, moving.stage_id = gone["pipeline_id"], stage_id
    set_sort(db, moving, None)
    path = f"/pipelines/{gone['pipeline_id']}"
    refused = await patch_before_commit(client, db, path, admin_header, None, "DELETE")
    # quem exclui trava as etapas antes do DELETE: sem isso, um esperava o outro, e deadlock também
    # é 409
    assert refused.json() == {
        "detail": "Funil em uso, mova os negócios para outro funil antes de excluir"
    }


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


# o `get_db` de verdade, com o pool dele, no banco dos testes. `db` vem antes: usa o trocado
@pytest.fixture
def real_get_db(db: Session, migrated: Engine) -> Iterator[None]:
    def connect(dialect: Dialect, _record: object, _args: list, params: dict) -> None:
        params.update(dialect.create_connect_args(migrated.url)[1])

    event.listen(database.engine, "do_connect", connect)
    del app.dependency_overrides[get_db]
    yield
    database.engine.dispose()
    event.remove(database.engine, "do_connect", connect)


# esperando a conexão numa thread, 60 pedidos juntos ocupavam as 40, e quem já tinha a conexão não
# terminava: a API inteira parava pelos 30 s que o pool espera, e parte dos pedidos dava 500
@pytest.mark.asyncio
async def test_queue_for_a_connection_does_not_stop_the_api(
    client: AsyncClient, db: Session, admin_header: dict, real_get_db: None
) -> None:
    lead, _ = await create_lead(client, admin_header)
    # um body só para todas: cada rota ignora o campo que não é dela
    body = {"name": "Loja", "lead_id": lead["id"], "type": "call", "text": "Ligar"}
    body |= {"due_at": "2026-12-31T15:00:00Z", "responsible_user_id": lead["responsible_user_id"]}
    # três rotas: a fila é uma só, e não uma para cada
    routes = (("PATCH", f"/leads/{lead['id']}"), ("POST", "/tasks"), ("POST", "/history"))
    waiting = text("SELECT count(*) FROM pg_locks WHERE NOT granted")
    db.get_one(Lead, lead["id"], with_for_update=True)
    requests = [
        client.request(method, path, headers=admin_header, json=body)
        for method, path in routes * 20
    ]
    stuck = asyncio.gather(*requests, return_exceptions=True)
    try:
        async with asyncio.timeout(10):
            while db.scalar(waiting) < POOL_SIZE:
                await asyncio.sleep(0.01)
            health = await client.get("/health")
    finally:  # se falhar no meio, pedido com transação aberta trava a limpeza das tabelas
        db.commit()
        answers = await stuck
    assert {answer.status_code for answer in (health, *answers)} == {200, 201}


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
@pytest.mark.parametrize(
    "model", [Lead, Contact, Task, Pipeline, PipelineStage, Tag, LossReason, CustomField, User]
)
async def test_event_starts_from_what_the_other_request_left(
    client: AsyncClient, db: Session, admin_header: dict, user_header: dict, model: type[Base]
) -> None:
    lead, _ = await create_lead(client, admin_header)
    admin_id = lead["responsible_user_id"]
    user_id = (await client.get("/users/me", headers=user_header)).json()["id"]
    # um body só para todos: cada rota ignora o campo que não é dela
    body = {"name": "Ana", "color": "#ff0000", "pipeline_id": lead["pipeline_id"]}
    body |= {"responsible_user_id": admin_id, "entity_type": "lead", "type": "text"}
    body |= {"email": "ana@example.com", "password": "secret123"}
    if model is Task:
        body |= {"lead_id": lead["id"], "type": "call", "text": "Ligar"}
        body["due_at"] = "2026-12-31T15:00:00Z"
    table = model.__tablename__
    created = (await client.post(f"/{table}", headers=admin_header, json=body)).json()
    record, path = db.get_one(model, created["id"]), f"/{table}/{created['id']}"

    field, first, second = {
        Lead: ("price", Decimal("10.00"), "20.00"),
        Contact: ("responsible_user_id", user_id, admin_id),
        Task: ("due_at", datetime(2027, 1, 1, tzinfo=UTC), "2027-01-02T00:00:00Z"),
        User: ("is_active", False, True),
    }.get(model, ("name", "Bia", "Carla"))
    setattr(record, field, first)
    db.flush()
    patched = await patch_before_commit(client, db, path, admin_header, {field: second})
    assert patched.status_code == 200
    query = {
        Lead: f"?lead_id={created['id']}",
        Contact: f"?contact_id={created['id']}",
        Task: f"?lead_id={lead['id']}",
    }.get(model, "/company?")
    last, previous, *_ = (await client.get(f"/history{query}", headers=admin_header)).json()
    assert (last["author_id"], previous["author_id"]) == (admin_id, None)  # `db` não tem autor
    assert last["payload"]["before"] == previous["payload"]["after"]

    # excluir duas vezes: sem trava, as duas respondiam 204 e cada uma deixava um evento
    db.delete(record)
    db.flush()
    gone = await patch_before_commit(client, db, path, admin_header, None, "DELETE")
    assert gone.status_code == 404
    if model is not Task:
        query = "/company?"
    listed = await client.get(f"/history{query}&limit=200", headers=admin_header)
    events = [row for row in listed.json() if row["type"] in ("deleted", "task_deleted")]
    assert len([row for row in events if row["payload"]["record"]["table"] == table]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "old", "new"), [("role", "user", "admin"), ("is_active", True, False)]
)
async def test_user_changed_twice_at_the_same_time(
    client: AsyncClient,
    db: Session,
    superadmin_header: dict,
    user_header: dict,
    field: str,
    old: str | bool,
    new: str | bool,
) -> None:
    user = db.query(User).filter_by(email="user@example.com").one()
    # os dois pedem o mesmo, e depois um desfaz a mudança que o outro repete
    for value in (new, old):
        setattr(user, field, value)
        db.flush()
        path, changes = f"/users/{user.id}", {field: new}
        changed = await patch_before_commit(client, db, path, superadmin_header, changes)
        assert changed.json()[field] == new

    url = f"/history/company?company_id={user.company_id}"
    listed = (await client.get(url, headers=superadmin_header)).json()
    superadmin = (await client.get("/users/me", headers=superadmin_header)).json()["id"]
    # sem trava, o segundo repetia o evento do primeiro, ou achava que não havia o que mudar
    assert [
        (row["author_id"], row["payload"]["before"], row["payload"]["after"]) for row in listed
    ] == [
        (superadmin, {field: old}, {field: new}),
        (None, {field: new}, {field: old}),  # `db` não tem autor
        (None, {field: old}, {field: new}),
        (superadmin, {}, {"role": "user", "is_active": True}),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["POST", "DELETE"])
async def test_stage_created_or_deleted_while_its_pipeline_is_deleted(
    client: AsyncClient, db: Session, admin_header: dict, method: str
) -> None:
    pipeline = await client.post("/pipelines", headers=admin_header, json={"name": "Vendas"})
    stage = {"pipeline_id": pipeline.json()["id"], "name": "Contato", "color": "#ff0000"}
    created = await client.post("/pipeline_stages", headers=admin_header, json=stage)
    path = "/pipeline_stages" if method == "POST" else f"/pipeline_stages/{created.json()['id']}"
    # a trava de DELETE /pipelines, que ainda vai ler as etapas
    db.delete(db.get_one(Pipeline, stage["pipeline_id"], with_for_update={"key_share": True}))
    refused = await patch_before_commit(client, db, path, admin_header, stage, method)
    # sem trava, a etapa nova entrava e podia sair com o funil sem deixar evento. Ao excluir, travar
    # a etapa antes do funil dá deadlock
    assert refused.status_code == 404


@pytest.mark.asyncio
async def test_last_two_open_stages_deleted_at_the_same_time(
    client: AsyncClient, admin_header: dict
) -> None:
    for _ in range(5):
        lead, (first, second, *_) = await create_lead(client, admin_header)
        await client.delete(f"/leads/{lead['id']}", headers=admin_header)
        answers = await asyncio.gather(
            client.delete(f"/pipeline_stages/{first}", headers=admin_header),
            client.delete(f"/pipeline_stages/{second}", headers=admin_header),
        )
        # sem travar o funil, cada um contava as duas, e as duas saíam
        assert sorted(answer.status_code for answer in answers) == [204, 400]


# a tarefa trava antes, e o evento dela espera o lead que está sendo excluído
@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["complete", "delete", "leave", "arrive"])
async def test_task_changed_while_a_lead_is_deleted(
    client: AsyncClient, db: Session, admin_header: dict, action: str
) -> None:
    lead, _ = await create_lead(client, admin_header)
    body = {"name": "Ana", "type": "call", "text": "Ligar", "due_at": "2026-12-31T15:00:00Z"}
    body |= {field: lead[field] for field in ("stage_id", "responsible_user_id")}
    method = "DELETE" if action == "delete" else "PATCH"

    # o lead que vai ser excluído, a tarefa e o que muda nela
    async def prepare() -> tuple[int, str, dict | None]:
        created = await client.post("/leads", headers=admin_header, json=body)
        doomed = created.json()["id"]
        old, new = (lead["id"], doomed) if action == "arrive" else (doomed, lead["id"])
        task = await client.post("/tasks", headers=admin_header, json={**body, "lead_id": old})
        changes = {"complete": {"is_completed": True}, "delete": None}
        return doomed, f"/tasks/{task.json()['id']}", changes.get(action, {"lead_id": new})

    # o pedido trava a tarefa e espera o lead, que é de `db`; no commit, `db` espera a tarefa
    doomed, path, changes = await prepare()
    db.execute(text("SET LOCAL deadlock_timeout = '10s'"))  # quem desiste é sempre o pedido
    db.delete(db.get_one(Lead, doomed, with_for_update=True))
    refused = await patch_before_commit(client, db, path, admin_header, changes, method)
    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "Não foi possível salvar a tarefa, recarregue a página e tente de novo"
        if action == "arrive"  # a tarefa ainda não é dele: `db` não espera, e não há deadlock
        else "Outro pedido mexeu nos mesmos dados ao mesmo tempo, tente de novo"
    }
    timeline = await client.get(f"/history?lead_id={lead['id']}", headers=admin_header)
    assert [row["type"] for row in timeline.json()] == ["created"]

    # os dois pela API: quem chega primeiro varia, então repete
    for _ in range(5):
        doomed, path, changes = await prepare()
        changed, deleted = await asyncio.gather(
            client.request(method, path, headers=admin_header, json=changes),
            client.delete(f"/leads/{doomed}", headers=admin_header),
        )
        done = 204 if action == "delete" else 200
        assert (changed.status_code, deleted.status_code) in (
            (done, 204),
            (404, 204),
            (409, 204),
            (done, 409),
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
        if commented.status_code == 409:  # deadlock também é 409, com outro texto
            assert commented.json() == refused.json()
        assert deleted.status_code == 204, deleted.text


@pytest.mark.asyncio
async def test_comment_with_null_character_is_422(client: AsyncClient, admin_header: dict) -> None:
    lead, _ = await create_lead(client, admin_header)
    body = {"lead_id": lead["id"], "text": "a\x00b"}
    refused = await client.post("/history", headers=admin_header, json=body)
    assert refused.status_code == 422
    assert refused.json() == {"detail": "Valor inválido, revise os dados enviados"}


async def create_field(client: AsyncClient, headers: dict, **fields) -> dict:
    body = {"entity_type": "lead", "name": "Origem", "type": "text", **fields}
    created = await client.post("/custom_fields", headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_custom_values_come_back_as_they_were_sent(
    client: AsyncClient, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    path, values = f"/leads/{lead['id']}", {}
    for type, value in (
        ("text", 'Ação "x" \\ 😀'),
        ("textarea", "a\n\tb"),
        ("number", 0.1),
        ("number", 1e-7),
        ("number", -(10**20)),
        ("date", "2026-12-31"),
        ("checkbox", False),
        ("url", "https://example.com/?a=1"),
    ):
        field = await create_field(client, admin_header, type=type, name=str(len(values)))
        values[str(field["id"])] = value
    changes = {"custom_fields": {**values, "a\x00b": 1}}
    updated = await client.patch(path, headers=admin_header, json=changes)
    assert updated.json()["custom_fields"] == values
    assert (await client.get(path, headers=admin_header)).json() == updated.json()

    text_key = next(iter(values))
    changes = {"custom_fields": {text_key: "a\x00b"}}
    refused = await client.patch(path, headers=admin_header, json=changes)
    assert refused.status_code == 422
    assert refused.json() == {"detail": "Valor inválido, revise os dados enviados"}


@pytest.mark.asyncio
async def test_custom_field_events(client: AsyncClient, admin_header: dict) -> None:
    before = (await client.get("/history/company", headers=admin_header)).json()
    options = ["Google", "Evento"]
    field = await create_field(client, admin_header, type="select", options=options, required=True)
    path = f"/custom_fields/{field['id']}"
    _, kept = field["options"]
    changes = {"name": "Canal", "options": [kept]}
    assert (await client.patch(path, headers=admin_header, json=changes)).status_code == 200
    assert (await client.delete(path, headers=admin_header)).status_code == 204
    assert (await client.get(path, headers=admin_header)).status_code == 404

    record = {"table": "custom_fields", "id": field["id"], "name": "Canal"}
    values = {k: v for k, v in field.items() if k not in ("id", "company_id")}
    old = {name: field[name] for name in changes}
    listed = (await client.get("/history/company", headers=admin_header)).json()
    assert listed[3:] == before
    assert [(row["type"], row["payload"]) for row in reversed(listed[:3])] == [
        ("created", {"before": {}, "after": values, "record": {**record, "name": "Origem"}}),
        ("updated", {"before": old, "after": changes, "record": record}),
        ("deleted", {"before": {**values, **changes}, "after": {}, "record": record}),
    ]


# a integração que guardou o id de uma opção excluída tem de levar erro, e não gravar outra
@pytest.mark.asyncio
async def test_id_of_a_removed_option_does_not_come_back(
    client: AsyncClient, admin_header: dict
) -> None:
    field = await create_field(client, admin_header, type="select", options=["Google", "Evento"])
    kept, gone = field["options"]
    for options in ([kept], [kept, {"name": "Evento"}]):
        updated = await client.patch(
            f"/custom_fields/{field['id']}", headers=admin_header, json={"options": options}
        )
        assert updated.status_code == 200, options
    _, new = updated.json()["options"]
    assert new == {"id": new["id"], "name": "Evento"}
    assert new["id"] != gone["id"]


# a limpeza alcança só o campo, a entidade e a empresa dele, e não conta como edição do registro
@pytest.mark.asyncio
@pytest.mark.parametrize("entity", ["lead", "contact"])
@pytest.mark.parametrize("type", ["text", "select", "multiselect"])
async def test_cleanup_reaches_only_the_value(
    client: AsyncClient,
    db: Session,
    admin_header: dict,
    other_company: dict,
    entity: str,
    type: str,
) -> None:
    lead, _ = await create_lead(client, admin_header)
    options = {} if type == "text" else {"options": ["Google", "Evento", "Indicação"]}
    field = await create_field(client, admin_header, entity_type=entity, type=type, **options)
    key, path = str(field["id"]), f"/custom_fields/{field['id']}"
    a, b, c = [option["id"] for option in field["options"]] or (0, 0, 0)
    # antes e depois, com um vizinho que guarda o mesmo número
    cases = {
        "text": [({key: "x"}, {}), ({key: "x", "0": a}, {"0": a})],
        "select": [({key: a}, {}), ({key: b, "0": a}, {"0": a}), ({key: c}, {key: c})],
        "multiselect": [
            ({key: [a]}, {}),
            ({key: [b, a], "0": a}, {"0": a}),
            ({key: [b, c, a]}, {key: [c]}),
            ({key: [c]}, {key: [c]}),
        ],
    }[type] + [({"0": a}, {"0": a}), ({}, {})]

    old = datetime(2026, 1, 1, tzinfo=UTC)
    for company_id in (lead["company_id"], other_company["id"]):
        for values, _ in cases:
            record = {"company_id": company_id, "custom_fields": values, "name": "Ana"}
            record["responsible_user_id"] = lead["responsible_user_id"]
            stage = {name: lead[name] for name in ("pipeline_id", "stage_id")}
            db.add_all([Lead(**record, **stage, sort=1, updated_at=old), Contact(**record)])
    db.commit()

    if type == "text":
        answer = await client.delete(path, headers=admin_header)
    else:  # tira duas opções de uma vez
        changes = {"options": field["options"][2:]}
        answer = await client.patch(path, headers=admin_header, json=changes)
    assert answer.status_code in (200, 204), answer.text
    before, after = zip(*cases)
    reached = (Lead if entity == "lead" else Contact, lead["company_id"])
    for model in (Lead, Contact):
        for company_id in (lead["company_id"], other_company["id"]):
            query = select(model.custom_fields).where(
                model.company_id == company_id, model.name == "Ana"
            )
            saved = tuple(db.scalars(query.order_by(model.id)))
            expected = after if (model, company_id) == reached else before
            assert saved == expected, (model, company_id)
    dates = select(Lead.updated_at).where(Lead.name == "Ana").distinct()
    assert db.scalars(dates).all() == [old]


# a limpeza e a mudança do campo são um commit só
@pytest.mark.asyncio
async def test_refused_change_of_the_field_keeps_the_value(
    client: AsyncClient, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    await create_field(client, admin_header, name="Canal")
    field = await create_field(client, admin_header, type="select", options=["Google", "Evento"])
    gone, kept = field["options"]
    path, changes = f"/leads/{lead['id']}", {"custom_fields": {str(field["id"]): gone["id"]}}
    filled = await client.patch(path, headers=admin_header, json=changes)
    repeated = {"name": "canal", "options": [kept]}
    refused = await client.patch(
        f"/custom_fields/{field['id']}", headers=admin_header, json=repeated
    )
    assert refused.status_code == 409
    assert (await client.get(path, headers=admin_header)).json() == filled.json()


# `cleanup` é excluir o campo (DELETE) ou tirar a opção (PATCH), e `save` é criar ou editar o lead
@pytest.mark.asyncio
@pytest.mark.parametrize("first", ["cleanup", "save"])
@pytest.mark.parametrize("cleanup", ["DELETE", "PATCH"])
@pytest.mark.parametrize("save", ["POST", "PATCH"])
async def test_value_saved_while_it_is_cleared(
    client: AsyncClient, db: Session, admin_header: dict, first: str, cleanup: str, save: str
) -> None:
    lead, _ = await create_lead(client, admin_header)
    field = await create_field(client, admin_header, type="select", options=["Google", "Evento"])
    gone, kept = field["options"]
    values = {str(field["id"]): gone["id"]}
    lead_path, field_path = f"/leads/{lead['id']}", f"/custom_fields/{field['id']}"
    record = {name: lead[name] for name in ("name", "stage_id", "responsible_user_id")}

    if first == "cleanup":
        body = {**record, "custom_fields": values}
        assert (await client.patch(lead_path, headers=admin_header, json=body)).status_code == 200
        definition = db.get_one(CustomField, field["id"], with_for_update={"key_share": True})

        def clear(_: Session) -> None:
            if cleanup == "PATCH":
                set_options(db, definition, [OptionUpdate(**kept)])
            else:
                clear_values(db, definition)
                db.delete(definition)

        # só limpa com o pedido já esperando: se ele segurasse o lead, daria deadlock
        event.listen(db, "before_commit", clear, once=True)
        path = "/leads" if save == "POST" else lead_path
        saved = await patch_before_commit(client, db, path, admin_header, body, save)
        if cleanup == "PATCH":  # a opção sumiu, o campo não
            assert saved.status_code == 422
        else:
            assert saved.status_code == (201 if save == "POST" else 200)
            assert saved.json()["custom_fields"] == {}
    else:
        if save == "POST":
            company_id = lead["company_id"]
            filled = new_values(db, Lead, company_id, values)
            place = {"pipeline_id": lead["pipeline_id"], "sort": 2}
            db.add(Lead(**record, **place, company_id=company_id, custom_fields=filled))
        else:
            admin = db.get_one(User, lead["responsible_user_id"])
            get_with_new_values(db, admin, Lead, lead["id"], values)
        db.flush()
        changes = {"options": [kept]} if cleanup == "PATCH" else None
        cleared = await patch_before_commit(client, db, field_path, admin_header, changes, cleanup)
        assert cleared.status_code == (200 if cleanup == "PATCH" else 204)

    # sem trava na definição, o valor entrava depois da limpeza e ficava para sempre
    leads = (await client.get("/leads", headers=admin_header)).json()
    assert [row["custom_fields"] for row in leads] == [{}] * len(leads)


@pytest.mark.asyncio
async def test_two_custom_fields_of_a_lead_at_the_same_time(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    a, b = [str((await create_field(client, admin_header, name=n))["id"]) for n in "ab"]
    admin = db.get_one(User, lead["responsible_user_id"])
    get_with_new_values(db, admin, Lead, lead["id"], {a: "1"})
    db.flush()
    path, changes = f"/leads/{lead['id']}", {"custom_fields": {b: "2"}}
    edited = await patch_before_commit(client, db, path, admin_header, changes)
    # o jsonb é gravado inteiro: sem trava, o segundo apagava o valor do primeiro
    assert edited.json()["custom_fields"] == {a: "1", b: "2"}


@pytest.mark.asyncio
async def test_two_cleanups_at_the_same_time(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    a, b = [str((await create_field(client, admin_header, name=n))["id"]) for n in "ab"]
    body = {name: lead[name] for name in ("name", "stage_id", "responsible_user_id")}
    body["custom_fields"] = {a: "1", b: "2"}
    first, last = [
        (await client.post("/leads", headers=admin_header, json=body)).json()["id"]
        for _ in range(2)
    ]
    # a outra limpeza lê do último para o primeiro, como pode sair em outro plano de consulta
    db.get_one(Company, lead["company_id"], with_for_update={"key_share": True})
    db.get_one(Lead, last).custom_fields = {a: "1"}
    db.flush()
    db.get_one(Lead, first).custom_fields = {a: "1"}  # no commit, com o pedido já esperando
    path = f"/custom_fields/{a}"
    deleted = await patch_before_commit(client, db, path, admin_header, None, "DELETE")
    # sem trava na empresa, cada um segurava um lead e esperava o outro
    assert deleted.status_code == 204, deleted.text


@pytest.mark.asyncio
async def test_values_saved_while_the_fields_are_reordered(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    a, b = [(await create_field(client, admin_header, name=n))["id"] for n in "ab"]
    # com outro nome, `a` vai para depois de `b` na tabela e no índice
    await client.patch(f"/custom_fields/{a}", headers=admin_header, json={"name": "c"})
    db.get_one(CustomField, a, with_for_update=True)
    then = partial(db.get_one, CustomField, b, with_for_update=True)
    event.listen(db, "before_commit", lambda _: then(), once=True)
    path, changes = f"/leads/{lead['id']}", {"custom_fields": {a: "1", b: "2"}}
    edited = await patch_before_commit(client, db, path, admin_header, changes)
    # travando fora da ordem do id, o pedido segurava `b` e esperava `a`
    assert edited.status_code == 200, edited.text


# numa empresa grande a limpeza dura segundos: lead que não tem nem recebe aquele valor não espera
@pytest.mark.asyncio
async def test_lead_without_the_value_does_not_wait_for_the_cleanup(
    client: AsyncClient, db: Session, admin_header: dict
) -> None:
    lead, _ = await create_lead(client, admin_header)
    cleaning, other = [(await create_field(client, admin_header, name=n))["id"] for n in "ab"]
    db.get_one(CustomField, cleaning, with_for_update={"key_share": True})
    record = {name: lead[name] for name in ("name", "stage_id", "responsible_user_id")}
    for method, path, body in (
        ("PATCH", f"/leads/{lead['id']}", {"name": "Loja"}),
        ("PATCH", f"/leads/{lead['id']}", {"custom_fields": {other: "1"}}),
        ("POST", "/leads", record),
        ("POST", "/leads", {**record, "custom_fields": {other: "1"}}),
    ):
        request = client.request(method, path, headers=admin_header, json=body)
        answer = await asyncio.wait_for(request, timeout=10)
        assert answer.status_code in (200, 201), (method, body)


async def create(client: AsyncClient, headers: dict, path: str, **body) -> dict:
    created = await client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


async def found(client: AsyncClient, headers: dict, path: str, **params) -> list[str]:
    listed = await client.get(path, headers=headers, params=params)
    assert listed.status_code == 200, params
    return [row["name"] for row in listed.json()]


@pytest.mark.asyncio
async def test_search_contacts(client: AsyncClient, admin_header: dict) -> None:
    me = (await client.get("/users/me", headers=admin_header)).json()["id"]
    joao, ana, loja = "João da Silva", "Ana Souza", "Loja 24 Horas"
    percent, plain = r"50% a_b \ ", "500 axb /"
    for contact in (
        {"name": joao, "phone": "+55 11 99999-1234"},
        {"name": ana, "phone": "(11) 99999-1234", "email": "ana.silva@empresa.com"},
        {"name": loja, "phone": "(21) 3333-4444"},
        {"name": percent},
        {"name": plain},
    ):
        await create(client, admin_header, "/contacts", responsible_user_id=me, **contact)
    percent = percent.strip()
    everyone = [plain, percent, loja, ana, joao]

    for search, expected in (
        *((blank, everyone) for blank in ("", "  ")),
        # no Mac, o acento pode vir separado da letra
        *((name, [joao]) for name in ("joao", "JOÃO", "Joa\u0303o", "joão silva", "silva jo")),
        ("silva", [ana, joao]),
        ("silva souza", [ana]),
        ("joao souza", []),
        ("silva@emp", [ana]),
        *(
            (phone, [ana, joao])
            for phone in (
                "99999-1234",
                "(11) 99999 1234",
                "11999991234",
                "+55 11 99999-1234",
                "5511999991234",
                "\u202d+55 11 99999-1234\u202c",
            )
        ),
        ("+55 21 3333-4444", [loja]),
        ("21999991234", []),
        ("55999991234", []),  # 55 com 11 números é o DDD do Rio Grande do Sul
        ("loja 24", [loja]),
        ("24", [loja]),
        *((literal, [percent]) for literal in ("50%", "a_b", "\\")),
        ("()", []),
        ("zzz", []),
    ):
        assert await found(client, admin_header, "/contacts", search=search) == expected, search

    page = {"search": "silva", "limit": 1}
    assert await found(client, admin_header, "/contacts", **page) == [ana]
    assert await found(client, admin_header, "/contacts", **page, offset=1) == [joao]


@pytest.mark.asyncio
async def test_search_leads(client: AsyncClient, admin_header: dict, user_header: dict) -> None:
    admin, user = [
        (await client.get("/users/me", headers=headers)).json()["id"]
        for headers in (admin_header, user_header)
    ]
    post = partial(create, client, admin_header)
    contact = {"responsible_user_id": admin, "email": "reforma@empresa.com"}
    ana = (await post("/contacts", name="Ana Souza", phone="11999991234", **contact))["id"]
    joao = (await post("/contacts", name="João", responsible_user_id=admin))["id"]
    sales, support = [(await post("/pipelines", name=name))["id"] for name in ("Vendas", "Suporte")]
    color = {"color": "#f59e0b"}
    contacted = await post("/pipeline_stages", pipeline_id=sales, name="Contato", **color)
    kitchen, bathroom, website, ana_twice = (
        "Reforma da cozinha",
        "Reforma do banheiro",
        "Site",
        "Reforma da Ana",
    )
    for lead in (
        {"name": kitchen, "contact_id": ana, "pipeline_id": sales},
        {"name": bathroom, "pipeline_id": sales},
        {"name": website, "contact_id": joao, "stage_id": contacted["id"]},
        {"name": ana_twice, "contact_id": ana, "pipeline_id": support, "responsible_user_id": user},
    ):
        await post("/leads", **{"responsible_user_id": admin, **lead})

    for params, expected in (
        ({"search": " "}, [ana_twice, website, bathroom, kitchen]),
        ({"search": "reforma"}, [ana_twice, bathroom, kitchen]),
        ({"search": "ANÁ"}, [ana_twice, kitchen]),
        ({"search": "reforma ana"}, [ana_twice, kitchen]),
        ({"search": "souza cozinha"}, [kitchen]),
        ({"search": "joao site"}, [website]),
        ({"search": "joao reforma"}, []),
        ({"search": "11999991234"}, []),
        ({"search": "empresa.com"}, []),
        ({"search": "reforma", "pipeline_id": sales}, [bathroom, kitchen]),
        ({"search": "reforma", "stage_id": contacted["id"]}, []),
        ({"search": "site", "stage_id": contacted["id"]}, [website]),
        ({"search": "reforma", "contact_id": ana}, [ana_twice, kitchen]),
        ({"search": "reforma", "responsible_user_id": admin}, [bathroom, kitchen]),
        ({"search": "reforma", "limit": 1}, [ana_twice]),
        ({"search": "ana", "limit": 1, "offset": 1}, [kitchen]),
        ({"search": "ana", "limit": 1, "offset": 2}, []),
        ({"search": "reforma", "pipeline_id": sales, "limit": 1, "offset": 1}, [kitchen]),
        # só com palavras de 1 ou 2 letras, a consulta é outra
        ({"search": "an"}, [ana_twice, bathroom, kitchen]),
        ({"search": "an da"}, [ana_twice, kitchen]),
        ({"search": "jo"}, [website]),
        ({"search": "an", "pipeline_id": sales, "limit": 1, "offset": 1}, [kitchen]),
    ):
        assert await found(client, admin_header, "/leads", **params) == expected, params

    listed = await client.get("/leads", headers=admin_header, params={"search": "reforma"})
    names = [row["contact_name"] for row in listed.json()]
    assert names == ["Ana Souza", None, "Ana Souza"]


@pytest.mark.asyncio
async def test_search_stays_in_the_company(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    test_company: dict,
    other_company: dict,
) -> None:
    for company, suffix in ((test_company, "de dentro"), (other_company, "de fora")):
        post = partial(create, client, superadmin_header, company_id=company["id"])
        user = await post(
            path="/users", name="Bia", email=f"{suffix[3:]}@x.com", password="secret123"
        )
        owner = {"responsible_user_id": user["id"]}
        contact = await post(path="/contacts", name=f"Ana {suffix}", phone="11999991234", **owner)
        pipeline = await post(path="/pipelines", name="Vendas")
        record = {"contact_id": contact["id"], "pipeline_id": pipeline["id"], **owner}
        await post(path="/leads", name=f"Reforma {suffix}", **record)

    for path, name, searches in (
        ("/contacts", "Ana", ("ana", "11999991234")),
        ("/leads", "Reforma", ("ana", "an", "reforma", "reforma ana")),
    ):
        inside, outside = f"{name} de dentro", f"{name} de fora"
        for search in searches:
            search_in = partial(found, client, path=path, search=search)
            other = {"company_id": other_company["id"]}
            assert await search_in(admin_header) == [inside], search
            assert await search_in(superadmin_header) == [outside, inside], search
            assert await search_in(superadmin_header, **other) == [outside], search
            params = {"search": search, **other}
            refused = await client.get(path, headers=admin_header, params=params)
            assert refused.status_code == 404, search


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/contacts", "/leads"])
async def test_search_limits(client: AsyncClient, admin_header: dict, path: str) -> None:
    many_words = " ".join("abcde" * 10) + "f"
    assert len(many_words) == 100
    for search, status in ((many_words, 200), ("a" * 101, 422), ("a\x00b", 422)):
        listed = await client.get(path, headers=admin_header, params={"search": search})
        assert listed.status_code == status, search
