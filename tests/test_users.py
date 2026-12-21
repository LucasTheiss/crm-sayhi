import pytest
from httpx import AsyncClient

base_company = 1

@pytest.fixture
async def superadmin_header(client: AsyncClient) -> dict:
    global admin_headers
    login = await client.post(
            "/users/login",
            json={"email": "teste@gmail.com", "password": "senha123"},
        )
    token = login.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}

@pytest.mark.asyncio
async def test_create_lists_and_hides_password(client: AsyncClient, superadmin_header: dict) -> None:
    created = await client.post(
        "/users",
        headers=superadmin_header,
        json={"name": "Ana", "email": "Ana@Example.com", "password": "secret123", "company_id": base_company},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["email"] == "ana@example.com"
    assert "password" not in body
    assert "password_hash" not in body
    assert "secret123" not in body
    assert body["company_id"] == 1

    login = await client.post(
        "/users/login",
        json={"email": "ana@example.com", "password": "secret123"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    listed = await client.get("/users", headers=headers)
    assert listed.status_code == 200
    assert listed.json() == [body]


@pytest.mark.asyncio
async def test_duplicate_email(client: AsyncClient, superadmin_header: dict) -> None:
    payload = {"name": "Ana", "email": "ana@example.com", "password": "secret123", "company_id": base_company}
    assert (await client.post("/users", headers=superadmin_header, json=payload)).status_code == 201
    assert (await client.post("/users", headers=superadmin_header, json=payload)).status_code == 409


@pytest.mark.asyncio
async def test_bad_login(client: AsyncClient) -> None:
    wrong = await client.post(
        "/users/login",
        json={"email": "teste@gmail.com", "password": "senhaerrada"},
    )
    assert wrong.status_code == 401


@pytest.mark.asyncio
async def test_me_update_and_delete(client: AsyncClient) -> None:
    created = await client.post(
        "/users",
        json={"name": "Ana", "email": "ana@example.com", "password": "secret123"},
    )
    user_id = created.json()["id"]
    assert (await client.get("/users/me")).status_code == 401

    login = await client.post(
        "/users/login",
        json={"email": "ana@example.com", "password": "secret123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    me = await client.get("/users/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["name"] == "Ana"

    updated = await client.patch(f"/users/{user_id}", json={"name": "Ana Souza"}, headers=headers)
    assert updated.status_code == 200
    assert updated.json()["name"] == "Ana Souza"

    assert (await client.delete(f"/users/{user_id}", headers=headers)).status_code == 204
    assert (await client.get(f"/users/{user_id}", headers=headers)).status_code == 404
