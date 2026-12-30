import os
import subprocess
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC

import pytest
from docker.errors import DockerException
from fastapi import Request
from httpx import ASGITransport, AsyncClient
from sqlalchemy import DateTime, Engine, create_engine, event, text
from sqlalchemy.dialects import sqlite
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from testcontainers.community.postgres import PostgresContainer

# antes de importar app: o teste não depende do .env de quem roda
os.environ["JWT_SECRET"] = "segredo-somente-para-os-testes-automatizados"

from app.core import rate_limit
from app.core.database import Base, get_db
from app.main import app
from app.modules import Company
from app.modules.users.model import User


@pytest.fixture(scope="session")
def migrated() -> Iterator[Engine]:
    try:
        container = PostgresContainer("postgres:16", driver="psycopg")
        # o padrão é 1 s: aqui cada rodada com deadlock esperaria à toa. Sem fsync, esvaziar as
        # tabelas entre um teste e outro não espera o disco
        container.with_command("postgres -c deadlock_timeout=100ms -c fsync=off")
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
def postgres(migrated: Engine) -> Iterator[Engine]:
    yield migrated
    with migrated.begin() as connection:
        tables = ", ".join(Base.metadata.tables)
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


# o SQLite guarda a data sem o fuso: aqui ela volta em UTC, como do Postgres
class UtcDateTime(sqlite.DATETIME):
    def result_processor(self, *args) -> Callable:
        parse = super().result_processor(*args)
        return lambda value: value and parse(value).replace(tzinfo=UTC)


@pytest.fixture
def engine(request: pytest.FixtureRequest) -> Iterator[Engine]:
    if os.environ.get("CI"):  # o GitHub define; aqui, `CI=1` repete o que ele faz
        yield request.getfixturevalue("postgres")
        return
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine.dialect.colspecs = {**engine.dialect.colspecs, DateTime: UtcDateTime}
    # SQLite ignora FK por padrão, Postgres não
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


# o SQL que chega ao banco
@pytest.fixture
def queries(engine: Engine) -> Iterator[list[str]]:
    sent: list[str] = []

    def record(*args) -> None:
        sent.append(args[2])

    event.listen(engine, "before_cursor_execute", record)
    yield sent
    event.remove(engine, "before_cursor_execute", record)


@pytest.fixture
async def client(engine: Engine) -> AsyncIterator[AsyncClient]:
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db(request: Request = None) -> Iterator[Session]:
        db = sessions()
        # o cookie da sessão vale em GET vindo de qualquer lugar: um que gravasse abriria a porta
        if request is not None and request.method == "GET":
            event.listen(db, "before_commit", lambda _: pytest.fail("GET não pode gravar"))
        try:
            yield db
        finally:
            db.close()

    rate_limit._hits.clear()
    db = sessions()
    superadmin = User(name="superadmin", email="teste@gmail.com", password="senha123", role="admin")
    company = Company(name="Empresa")
    db.add(superadmin)
    db.add(company)
    db.commit()

    app.dependency_overrides[get_db] = override_get_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            yield http
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def db(client: AsyncClient) -> Iterator[Session]:
    yield from app.dependency_overrides[get_db]()


@pytest.fixture
async def superadmin_header(client: AsyncClient) -> dict:
    login = await client.post(
        "/users/login", json={"email": "teste@gmail.com", "password": "senha123"}
    )
    token = login.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def test_company(client: AsyncClient, superadmin_header: dict) -> dict:
    companies = await client.get("/companies", headers=superadmin_header)

    return companies.json()[0]


@pytest.fixture
async def other_company(client: AsyncClient, superadmin_header: dict) -> dict:
    company = await client.post(
        "/companies", headers=superadmin_header, json={"name": "Outra Empresa"}
    )

    return company.json()


@pytest.fixture
async def admin_header(client: AsyncClient, superadmin_header: dict, test_company: dict) -> dict:
    await client.post(
        "/users",
        headers=superadmin_header,
        json={
            "name": "admin",
            "email": "admin@example.com",
            "password": "secret123",
            "role": "admin",
            "company_id": test_company["id"],
        },
    )

    login = await client.post(
        "/users/login", json={"email": "admin@example.com", "password": "secret123"}
    )

    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.fixture
async def user_header(client: AsyncClient, superadmin_header: dict, test_company: dict) -> dict:
    await client.post(
        "/users",
        headers=superadmin_header,
        json={
            "name": "user",
            "email": "user@example.com",
            "password": "secret123",
            "company_id": test_company["id"],
        },
    )

    login = await client.post(
        "/users/login", json={"email": "user@example.com", "password": "secret123"}
    )

    return {"Authorization": f"Bearer {login.json()['access_token']}"}
