import pytest
from httpx import AsyncClient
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
