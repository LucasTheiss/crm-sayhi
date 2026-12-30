import re

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.auth import SESSION_COOKIE
from app.core.config import settings
from app.core.database import Base
from app.main import app
from app.modules import Company, User

PUBLIC = {"/health", "/users/login", "/users/forgot-password", "/users/reset-password"}


# rota de módulo novo entra sozinha
@pytest.mark.asyncio
async def test_deactivated_user_is_refused_by_every_route(
    client: AsyncClient, superadmin_header: dict, user_header: dict
) -> None:
    me = (await client.get("/users/me", headers=user_header)).json()
    off = await client.patch(
        f"/users/{me['id']}", headers=superadmin_header, json={"is_active": False}
    )
    assert off.status_code == 200

    paths = app.openapi()["paths"]
    assert PUBLIC < paths.keys()
    for path in paths.keys() - PUBLIC:
        for method in paths[path]:
            url = re.sub(r"\{\w+\}", "1", path)
            refused = await client.request(method, url, headers=user_header, json={})
            assert refused.status_code == 401, (method, path)


@pytest.mark.asyncio
async def test_no_route_writes_with_the_cookie_from_another_origin(
    client: AsyncClient, superadmin_header: dict
) -> None:
    token = superadmin_header["Authorization"].removeprefix("Bearer ")
    headers = {"Cookie": f"{SESSION_COOKIE}={token}", "Origin": "https://nicho.sayhi.com.br"}

    paths = app.openapi()["paths"]
    for path in paths.keys() - PUBLIC:
        # GET fica de fora porque não grava: a fixture `client` confere
        for method in paths[path].keys() - {"get"}:
            url = re.sub(r"\{\w+\}", "1", path)
            refused = await client.request(method, url, headers=headers, json={})
            assert refused.status_code == 403, (method, path)
            assert settings.app_url in refused.json()["detail"], (method, path)


# texto diferente contaria que o id existe em outra empresa
@pytest.mark.asyncio
async def test_id_from_other_company_answers_like_a_missing_one(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    body = {"company_id": other_company["id"], "name": "Vendas"}
    created = await client.post("/pipelines", headers=superadmin_header, json=body)
    pipeline_id = created.json()["id"]
    stages = await client.get(
        f"/pipeline_stages?pipeline_id={pipeline_id}", headers=superadmin_header
    )
    for table, outside in (
        ("pipelines", pipeline_id),
        ("pipeline_stages", stages.json()[0]["id"]),
    ):
        for target in (outside, 999):
            refused = await client.get(f"/{table}/{target}", headers=admin_header)
            assert refused.status_code == 404, (table, target)
            assert refused.json() == {"detail": "Registro não encontrado"}, (table, target)


# sem company_id ali, a consulta repetida lê o índice da empresa inteira
def test_index_of_a_foreign_key_has_company_id_right_after() -> None:
    for table in Base.metadata.tables.values():
        for index in table.indexes:
            first_two = list(index.columns)[:2]
            if "company_id" in table.columns and first_two and first_two[0].foreign_keys:
                assert "company_id" in [column.name for column in first_two], index.name


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/users", "/companies"])
async def test_list_pagination(
    client: AsyncClient, db: Session, superadmin_header: dict, path: str
) -> None:
    async def ids(query: str) -> list[int]:
        listed = await client.get(f"{path}?{query}", headers=superadmin_header)
        assert listed.status_code == 200, query
        return [row["id"] for row in listed.json()]

    # a fixture já criou um registro de cada
    for n in range(60):
        if path == "/users":
            db.add(User(name="Ana", email=f"ana{n}@example.com", password_hash="x", company_id=1))
        else:
            db.add(Company(name=f"Empresa {n}"))
    db.commit()

    every = await ids("limit=200")
    assert len(every) == 61
    assert every == sorted(every)
    assert await ids("") == every[:50]
    assert await ids("limit=10&offset=5") == every[5:15]
    assert await ids("offset=50") == every[50:]
    assert await ids("offset=61") == []

    for query in ("limit=0", "limit=201", "limit=abc", "offset=-1"):
        refused = await client.get(f"{path}?{query}", headers=superadmin_header)
        assert refused.status_code == 422, query


@pytest.mark.asyncio
async def test_list_brings_the_names_in_one_query(
    client: AsyncClient, queries: list[str], admin_header: dict
) -> None:
    me = (await client.get("/users/me", headers=admin_header)).json()["id"]
    # um body só para todos: cada rota ignora o campo que não é dela
    body = {"responsible_user_id": me, "type": "call", "text": "Ligar"}
    body["due_at"] = "2026-12-31T15:00:00Z"

    async def create(path: str, **fields) -> int:
        created = await client.post(path, headers=admin_header, json={**body, **fields})
        assert created.status_code == 201, created.text
        return created.json()["id"]

    async def names(path: str, *fields: str) -> list[list[str | None]]:
        queries.clear()
        listed = await client.get(path, headers=admin_header)
        # a do usuário logado e a da lista, qualquer que seja o número de linhas
        assert len(queries) == 2, queries
        return [[row[field] for field in fields] for row in listed.json()]

    body["pipeline_id"] = await create("/pipelines", name="Vendas")
    ana, bia = [await create("/contacts", name=name) for name in ("Ana", "Bia")]
    site = await create("/leads", name="Site", contact_id=ana)
    await create("/tasks", lead_id=site)
    assert await names("/leads", "contact_name") == [["Ana"]]
    # a tarefa é do lead: o contato dele não aparece como se fosse o dela
    assert await names("/tasks", "lead_name", "contact_name") == [["Site", None]]

    await create("/leads", name="Plano")
    store = await create("/leads", name="Loja", contact_id=bia)
    await create("/tasks", contact_id=ana)
    await create("/tasks", lead_id=store)
    assert await names("/leads", "contact_name") == [["Bia"], [None], ["Ana"]]
    assert await names("/tasks", "lead_name", "contact_name") == [
        ["Site", None],
        [None, "Ana"],
        ["Loja", None],
    ]


@pytest.mark.asyncio
async def test_invalid_body_is_422_and_is_not_echoed(
    client: AsyncClient, superadmin_header: dict
) -> None:
    # \ud800 é meio caractere: não vira UTF-8, nem na resposta
    headers = {**superadmin_header, "Content-Type": "application/json"}
    for path, body in (
        ("/companies", r'{"name": "\ud800"}'),
        ("/users/login", r'{"email": "teste@gmail.com", "password": "\ud800"}'),
        ("/users/login", r'{"email": "\ud800@gmail.com", "password": "senha123"}'),
        ("/users/reset-password", r'{"token": "\ud800", "password": "senha123"}'),
    ):
        response = await client.post(path, headers=headers, content=body)
        assert response.status_code == 422, body

    short = await client.post("/users/reset-password", json={"token": "x", "password": "curta"})
    assert short.status_code == 422
    assert short.json()["detail"][0]["loc"] == ["body", "password"]
    assert "curta" not in short.text


# só o deadlock vira 409, provado em test_postgres.py
@pytest.mark.asyncio
async def test_other_database_failure_is_still_500(
    client: AsyncClient, superadmin_header: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object) -> None:
        raise OperationalError("SELECT 1", None, Exception("conexão perdida"))

    monkeypatch.setattr(Session, "scalars", fail)
    # o cliente de teste repassa o erro que em produção vira 500
    with pytest.raises(OperationalError):
        await client.get("/tags", headers=superadmin_header)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "table",
    [
        "users",
        "companies",
        "loss_reasons",
        "tags",
        "contacts",
        "custom_fields",
        "pipelines",
        "pipeline_stages",
        "leads",
        "tasks",
        "taggings",
        "history",
    ],
)
async def test_create_while_another_request_deletes(
    client: AsyncClient,
    superadmin_header: dict,
    user_header: dict,
    test_company: dict,
    monkeypatch: pytest.MonkeyPatch,
    table: str,
) -> None:
    me = (await client.get("/users/me", headers=user_header)).json()
    pipeline = await client.post(
        "/pipelines",
        headers=superadmin_header,
        json={"company_id": test_company["id"], "name": "Vendas"},
    )
    contact = await client.post(
        "/contacts", headers=user_header, json={"name": "Ana", "responsible_user_id": me["id"]}
    )
    tag = await client.post(
        "/tags",
        headers=superadmin_header,
        json={"company_id": test_company["id"], "name": "Quente", "color": "#ff0000"},
    )
    # um body só para todos: cada rota ignora o campo que não é dela
    body = {
        "company_id": test_company["id"],
        "name": "Nova",
        "email": "nova@example.com",
        "password": "secret123",
        "color": "#ff0000",
        "responsible_user_id": me["id"],
        "pipeline_id": pipeline.json()["id"],
        "contact_id": contact.json()["id"],
        "tag_id": tag.json()["id"],
        "entity_type": "lead",
        "type": "url" if table == "custom_fields" else "call",
        "text": "Nova",
        "due_at": "2026-12-31T15:00:00Z",
    }
    commit = Session.commit

    def commit_with_rival(db: Session) -> None:
        commit(db)
        db.execute(text(f"DELETE FROM {table} WHERE id = (SELECT max(id) FROM {table})"))

    monkeypatch.setattr(Session, "commit", commit_with_rival)
    created = await client.post(f"/{table}", headers=superadmin_header, json=body)
    assert created.status_code == 201, created.text


@pytest.mark.asyncio
@pytest.mark.parametrize("table", ["users", "companies", "leads", "tasks", "history"])
@pytest.mark.parametrize(("deleted_first", "status"), [(True, 404), (False, 200)])
async def test_update_while_another_request_deletes(
    client: AsyncClient,
    superadmin_header: dict,
    monkeypatch: pytest.MonkeyPatch,
    table: str,
    deleted_first: bool,
    status: int,
) -> None:
    async def create(path: str, **body) -> int:
        return (await client.post(path, headers=superadmin_header, json=body)).json()["id"]

    target = await create("/companies", name="Nova")
    if table != "companies":
        body = {"name": "Ana", "company_id": target}
        target = await create("/users", **body, email="ana@example.com", password="secret123")
    if table in ("leads", "tasks", "history"):
        body["responsible_user_id"] = target
        pipeline_id = await create("/pipelines", **body)
        target = await create("/leads", **body, pipeline_id=pipeline_id)
    if table == "tasks":
        task = {"type": "call", "text": "Ligar", "due_at": "2026-12-31T15:00:00Z"}
        target = await create("/tasks", **body, **task, lead_id=target)
    if table == "history":
        target = await create("/history", text="Oi", lead_id=target)

    commit = Session.commit

    def commit_with_rival(db: Session) -> None:
        # texto puro: a Session não fica sabendo, como se fosse outro pedido
        rival = text(f"DELETE FROM {table} WHERE id = {target}")
        if deleted_first:
            db.execute(rival)
        commit(db)
        if not deleted_first:
            db.execute(rival)

    monkeypatch.setattr(Session, "commit", commit_with_rival)
    updated = await client.patch(
        f"/{table}/{target}", headers=superadmin_header, json={"name": "Outro", "text": "Outro"}
    )
    assert updated.status_code == status, updated.text
