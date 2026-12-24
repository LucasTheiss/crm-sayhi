import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Session


@pytest.mark.asyncio
async def test_value_refused_by_the_database_is_422(
    client: AsyncClient, superadmin_header: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # o SQLite aceita id enorme e \u0000, então o teste simula a recusa do Postgres
    def refuse(*_: object) -> None:
        raise DataError("INSERT", {}, Exception("integer out of range"))

    monkeypatch.setattr(Session, "commit", refuse)
    created = await client.post(
        "/companies", headers=superadmin_header, json={"name": "Nova Empresa"}
    )
    assert created.status_code == 422
    assert created.json() == {"detail": "Valor inválido, revise os dados enviados"}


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


@pytest.mark.asyncio
@pytest.mark.parametrize("table", ["users", "companies"])
@pytest.mark.parametrize(("deleted_first", "status"), [(True, 404), (False, 200)])
async def test_update_while_another_request_deletes(
    client: AsyncClient,
    superadmin_header: dict,
    monkeypatch: pytest.MonkeyPatch,
    table: str,
    deleted_first: bool,
    status: int,
) -> None:
    company = await client.post("/companies", headers=superadmin_header, json={"name": "Nova"})
    target = company.json()["id"]
    if table == "users":
        payload = {"name": "Ana", "email": "ana@example.com", "password": "secret123"}
        user = await client.post(
            "/users", headers=superadmin_header, json={**payload, "company_id": target}
        )
        target = user.json()["id"]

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
        f"/{table}/{target}", headers=superadmin_header, json={"name": "Outro"}
    )
    assert updated.status_code == status, updated.text
