from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.main import app
from app.modules import UserToken

NEW_EMAIL = "novo@example.com"
INVALID_LINK = {"detail": "Link inválido ou expirado, peça outro"}


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    sent: list[tuple[str, str]] = []

    def fake_send(to: str, _: str, body: str) -> None:
        sent.append((to, body.split("#token=")[1].split()[0]))

    monkeypatch.setattr("app.modules.users.controller.send_email", fake_send)
    return sent


async def forgot(client: AsyncClient, email: str = "user@example.com") -> Response:
    return await client.post("/users/forgot-password", json={"email": email})


async def reset(client: AsyncClient, token: str, password: str = "nova12345") -> Response:
    return await client.post("/users/reset-password", json={"token": token, "password": password})


async def request_change(client: AsyncClient, headers: dict, **fields) -> Response:
    return await client.post(
        "/users/me/email/change-request",
        headers=headers,
        json={"email": NEW_EMAIL, "current_password": "secret123", **fields},
    )


async def confirm(client: AsyncClient, headers: dict, token: str) -> Response:
    return await client.post("/users/me/email/confirm", headers=headers, json={"token": token})


async def login(client: AsyncClient, email: str, password: str) -> Response:
    return await client.post("/users/login", json={"email": email, "password": password})


def expire_tokens(db: Session) -> None:
    db.execute(update(UserToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()


@pytest.mark.asyncio
async def test_reset_password(
    client: AsyncClient, db: Session, user_header: dict, outbox: list
) -> None:
    sent = await forgot(client, "User@Example.com")
    unknown = await forgot(client, "naoexiste@example.com")
    assert (sent.status_code, sent.json()) == (unknown.status_code, unknown.json())
    assert sent.status_code == 200
    [(to, token)] = outbox
    assert to == "user@example.com"

    # o banco guarda só o hash
    saved = db.scalars(select(UserToken)).one()
    assert token not in (saved.token_hash, saved.new_email)

    # senha curta não gasta o token
    assert (await reset(client, token, "curta")).status_code == 422
    assert (await reset(client, token)).status_code == 204
    again = await reset(client, token, "outra12345")
    assert (again.status_code, again.json()) == (400, INVALID_LINK)

    assert (await client.get("/users/me", headers=user_header)).status_code == 401
    assert (await login(client, "user@example.com", "secret123")).status_code == 401
    assert (await login(client, "user@example.com", "nova12345")).status_code == 200


@pytest.mark.asyncio
async def test_forgot_password_answers_before_looking_up_the_email(
    client: AsyncClient, user_header: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    order: list[str] = []

    async def spy(scope, receive, send) -> None:
        async def record(message) -> None:
            await send(message)
            order.append(message["type"])

        await app(scope, receive, record)

    # procurar antes de responder deixa a resposta mais lenta só para e-mail cadastrado
    monkeypatch.setattr(
        "app.modules.users.controller.send_email", lambda *_: order.append("send_email")
    )
    monkeypatch.setattr(
        "app.modules.users.controller.issue_token", lambda *_: order.append("issue_token") or "x"
    )
    async with AsyncClient(transport=ASGITransport(app=spy), base_url="http://test") as http:
        assert (await forgot(http)).status_code == 200
    assert order == ["http.response.start", "http.response.body", "issue_token", "send_email"]


@pytest.mark.asyncio
async def test_reset_refuses_old_expired_and_wrong_tokens(
    client: AsyncClient, db: Session, user_header: dict, outbox: list
) -> None:
    await forgot(client)
    await forgot(client)
    await request_change(client, user_header)
    [(_, replaced), (_, current), (_, other_type)] = outbox

    for token in (replaced, other_type, "inventado"):
        assert (await reset(client, token)).status_code == 400, token

    expire_tokens(db)
    assert (await reset(client, current)).status_code == 400
    assert (await login(client, "user@example.com", "secret123")).status_code == 200


@pytest.mark.asyncio
async def test_change_email(client: AsyncClient, user_header: dict, outbox: list) -> None:
    user = (await client.get("/users/me", headers=user_header)).json()

    requested = await request_change(client, user_header, email="Novo@Example.com")
    assert requested.status_code == 200
    [(to, token)] = outbox
    assert to == NEW_EMAIL
    # só vale depois da confirmação
    assert (await client.get("/users/me", headers=user_header)).json() == user

    confirmed = await confirm(client, user_header, token)
    assert confirmed.status_code == 200
    assert confirmed.json() == {**user, "email": NEW_EMAIL}
    assert (await confirm(client, user_header, token)).status_code == 400
    assert (await login(client, NEW_EMAIL, "secret123")).status_code == 200


@pytest.mark.asyncio
async def test_change_email_refusals(
    client: AsyncClient, db: Session, user_header: dict, admin_header: dict, outbox: list
) -> None:
    for fields, status in (
        ({"current_password": "senhaerrada"}, 400),
        ({"email": "admin@example.com"}, 409),
        ({"email": "invalido"}, 422),
    ):
        assert (await request_change(client, user_header, **fields)).status_code == status, fields
    assert outbox == []

    # link de um usuário não serve na conta de outro, nem se perde com a tentativa
    await request_change(client, user_header)
    await request_change(client, admin_header)
    [(_, user_token), (_, admin_token)] = outbox
    assert (await confirm(client, admin_header, user_token)).status_code == 400
    assert (await confirm(client, user_header, user_token)).status_code == 200

    # o e-mail foi ocupado entre o pedido e a confirmação
    assert (await confirm(client, admin_header, admin_token)).status_code == 409

    await request_change(client, admin_header, email="outro@example.com")
    expire_tokens(db)
    assert (await confirm(client, admin_header, outbox[-1][1])).status_code == 400


@pytest.mark.asyncio
async def test_changes_revoke_pending_tokens(
    client: AsyncClient, superadmin_header: dict, user_header: dict, outbox: list
) -> None:
    user = (await client.get("/users/me", headers=user_header)).json()

    # quem pediu a troca de e-mail com a senha roubada perde o link quando a senha muda
    await request_change(client, user_header)
    await forgot(client)
    [(_, change), (_, reset_link)] = outbox
    assert (await reset(client, reset_link)).status_code == 204
    new_login = await login(client, "user@example.com", "nova12345")
    user_header = {"Authorization": f"Bearer {new_login.json()['access_token']}"}
    assert (await confirm(client, user_header, change)).status_code == 400

    # link de senha enviado ao e-mail antigo morre quando o superadmin troca o e-mail
    await forgot(client)
    changed = await client.patch(
        f"/users/{user['id']}", headers=superadmin_header, json={"email": NEW_EMAIL}
    )
    assert changed.status_code == 200
    assert (await reset(client, outbox[-1][1])).status_code == 400


@pytest.mark.asyncio
async def test_token_routes_have_rate_limit(
    client: AsyncClient, user_header: dict, outbox: list
) -> None:
    for call, limit, allowed in (
        (lambda: forgot(client), 5, 200),
        (lambda: request_change(client, user_header), 5, 200),
        (lambda: reset(client, "inventado"), 20, 400),
        (lambda: confirm(client, user_header, "inventado"), 20, 400),
    ):
        statuses = [(await call()).status_code for _ in range(limit + 1)]
        assert statuses == [allowed] * limit + [429]


@pytest.mark.asyncio
async def test_email_routes_require_login(client: AsyncClient) -> None:
    assert (await request_change(client, {})).status_code == 401
    assert (await confirm(client, {}, "qualquer")).status_code == 401


@pytest.mark.asyncio
async def test_user_with_tokens_can_be_deleted(
    client: AsyncClient, db: Session, superadmin_header: dict, user_header: dict, outbox: list
) -> None:
    user = (await client.get("/users/me", headers=user_header)).json()
    await forgot(client)
    deleted = await client.delete(f"/users/{user['id']}", headers=superadmin_header)
    assert deleted.status_code == 204
    assert db.scalars(select(UserToken)).all() == []
