# O que o SQLite dos outros testes não prova: migrations, limite de inteiro, \u0000, acento e
# trava de linha. Mesmas fixtures do conftest, com `engine` trocado por um Postgres de verdade.
import asyncio
import os
import subprocess
import sys
from collections.abc import Iterator

import pytest
from docker.errors import DockerException
from httpx import AsyncClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session
from testcontainers.community.postgres import PostgresContainer

from app.core.database import Base
from app.modules import User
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
async def test_company_name_ignores_case_with_accent(
    client: AsyncClient, superadmin_header: dict
) -> None:
    for name, status in (("Ação", 201), ("AÇÃO", 409)):
        created = await client.post("/companies", headers=superadmin_header, json={"name": name})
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
