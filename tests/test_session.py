import json
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import app

LOGIN = {"email": "admin@example.com", "password": "secret123"}
TAG = {"name": "Quente", "color": "#dc2626"}


# https: como no navegador, o cookie Secure não vai em http
@pytest.fixture
async def browser(client: AsyncClient, admin_header: dict) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://test",
        headers={"Origin": settings.app_url},
    ) as http:
        yield http


@pytest.mark.asyncio
async def test_cookie_opens_and_closes_the_session(browser: AsyncClient) -> None:
    assert (await browser.get("/users/me")).status_code == 401
    login = await browser.post("/users/login", json=LOGIN)
    # sem Domain: com ele, ou sem Secure ou Path=/, o navegador recusa um cookie __Host-
    assert login.headers["set-cookie"].split("; ") == [
        f"__Host-session={login.json()['access_token']}",
        "HttpOnly",
        "Max-Age=43200",
        "Path=/",
        "SameSite=strict",
        "Secure",
    ]
    assert login.headers["cache-control"] == "no-store"
    assert (await browser.get("/users/me")).json()["email"] == LOGIN["email"]
    assert (await browser.post("/tags", json=TAG)).status_code == 201

    logout = await browser.post("/users/logout")
    assert logout.status_code == 204
    name, *attributes = logout.headers["set-cookie"].split("; ")
    assert name.startswith("__Host-session=")
    assert {"Max-Age=0", "Path=/", "Secure"} <= set(attributes)
    assert (await browser.get("/users/me")).status_code == 401
    # sair sem sessão é 401, como em toda rota: a tela vai para o login do mesmo jeito
    assert (await browser.post("/users/logout")).status_code == 401


@pytest.mark.asyncio
async def test_only_app_url_writes_with_the_cookie(
    browser: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "app_url", "https://crm.sayhi.com.br")
    await browser.post("/users/login", json=LOGIN)
    del browser.headers["Origin"]
    for origin in (
        None,
        "null",
        "https://site-malicioso.com",
        "https://crm.sayhi.com.br.site-malicioso.com",
        "https://nicho.sayhi.com.br",  # para o SameSite, é o mesmo site
        "https://crm.sayhi.com.br:8443",
        "https://crm.sayhi.com.br/",
        "http://crm.sayhi.com.br",
    ):
        headers = {} if origin is None else {"Origin": origin}
        refused = await browser.post("/tags", headers=headers, json=TAG)
        assert refused.status_code == 403, origin
        assert settings.app_url in refused.json()["detail"], origin
        # ler não muda nada, e o navegador não entrega a resposta a outro site
        assert (await browser.get("/tags", headers=headers)).json() == [], origin
    allowed = await browser.post("/tags", headers={"Origin": settings.app_url}, json=TAG)
    assert allowed.status_code == 201


@pytest.mark.asyncio
async def test_authorization_header_does_not_skip_the_origin_check(
    browser: AsyncClient, admin_header: dict, user_header: dict
) -> None:
    await browser.post("/users/login", json=LOGIN)
    del browser.headers["Origin"]
    # sem token Bearer vale o cookie, com a conferência: proxy com senha manda Basic
    for value in ("", "Bearer", "Basic YTpi", "qualquer"):
        headers = {"Authorization": value}
        assert (await browser.get("/users/me", headers=headers)).status_code == 200, value
        assert (await browser.post("/tags", headers=headers, json=TAG)).status_code == 403, value

    # com ele vale só o cabeçalho, até quando é ruim
    invalid = {"Authorization": "Bearer vencido"}
    assert (await browser.get("/users/me", headers=invalid)).status_code == 401
    assert (await browser.post("/tags", headers=invalid, json=TAG)).status_code == 401
    me = await browser.get("/users/me", headers=user_header)
    assert me.json()["email"] == "user@example.com"
    # integração, como o n8n, não manda Origin
    assert (await browser.post("/tags", headers=admin_header, json=TAG)).status_code == 201


@pytest.mark.asyncio
async def test_sibling_subdomain_does_not_replace_the_session(
    client: AsyncClient, admin_header: dict, user_header: dict
) -> None:
    ours, planted = (
        header["Authorization"].removeprefix("Bearer ") for header in (admin_header, user_header)
    )
    # os dois bytes que Chrome e Edge aceitam antes do nome, e que o strip do Python tira
    for space in ("\xa0", "\x85"):
        sibling = f"{space}__Host-session={planted}"
        both = f"__Host-session={ours}; {sibling}".encode("latin-1")
        me = await client.get("/users/me", headers={b"Cookie": both})
        assert me.json()["email"] == LOGIN["email"], space
        alone = await client.get("/users/me", headers={b"Cookie": sibling.encode("latin-1")})
        assert alone.status_code == 401, space


@pytest.mark.asyncio
async def test_public_routes_ignore_the_cookie(client: AsyncClient, admin_header: dict) -> None:
    # sessão morta no navegador não trava o login nem a troca de senha
    headers = {"Cookie": "__Host-session=vencido", "Origin": "https://nicho.sayhi.com.br"}
    body = {**LOGIN, "token": "inventado"}
    for path, status in (
        ("/users/login", 200),
        ("/users/forgot-password", 200),
        ("/users/reset-password", 400),
    ):
        assert (await client.post(path, headers=headers, json=body)).status_code == status, path


# sem se declarar JSON, o pedido de outro site sai sem o navegador perguntar antes: se o login
# aceitasse, esse site poria a vítima na conta dele
@pytest.mark.asyncio
async def test_login_refuses_a_body_not_declared_as_json(
    client: AsyncClient, admin_header: dict
) -> None:
    for headers in ({}, {"Content-Type": "text/plain"}):
        forged = await client.post("/users/login", headers=headers, content=json.dumps(LOGIN))
        assert forged.status_code == 422, headers
        assert "set-cookie" not in forged.headers, headers


@pytest.mark.asyncio
async def test_new_password_closes_every_session(browser: AsyncClient) -> None:
    await browser.post("/users/login", json=LOGIN)
    me = (await browser.get("/users/me")).json()
    change = {"password": "outra-senha-1", "current_password": LOGIN["password"]}
    assert (await browser.patch(f"/users/{me['id']}", json=change)).status_code == 200
    # a de quem trocou também: ela entra de novo, com a senha nova
    assert (await browser.get("/users/me")).status_code == 401
    assert (await browser.post("/users/logout")).status_code == 401
    again = await browser.post("/users/login", json={**LOGIN, "password": change["password"]})
    assert again.status_code == 200
    assert (await browser.get("/users/me")).json() == me
