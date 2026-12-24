import os
from collections.abc import AsyncIterator, Iterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# antes de importar app: o teste não depende do .env de quem roda
os.environ["JWT_SECRET"] = "segredo-somente-para-os-testes-automatizados"

from app.core import rate_limit
from app.core.database import Base, get_db
from app.main import app
from app.modules import Company
from app.modules.users.model import User


@pytest.fixture
def engine() -> Iterator[Engine]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # SQLite ignora FK por padrão, Postgres não
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
async def client(engine: Engine) -> AsyncIterator[AsyncClient]:
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db() -> Iterator[Session]:
        db = sessions()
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
