from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import rate_limit
from app.core.auth import access_token
from app.core.config import settings
from app.main import app
from app.modules import User, UserToken
from app.modules.users.enums import TokenType
from app.modules.users.service import issue_token

NEW_EMAIL = "novo@example.com"
INVALID_LINK = {"detail": "Link inválido ou expirado, peça outro"}


async def get_me(client: AsyncClient, headers: dict) -> dict:
    return (await client.get("/users/me", headers=headers)).json()


async def create_user(client: AsyncClient, headers: dict, **fields) -> dict:
    created = await client.post(
        "/users",
        headers=headers,
        json={"name": "Ana", "email": "ana@example.com", "password": "secret123", **fields},
    )
    assert created.status_code == 201
    return created.json()


@pytest.mark.asyncio
async def test_bad_login(client: AsyncClient) -> None:
    wrong = await client.post(
        "/users/login",
        json={"email": "teste@gmail.com", "password": "senhaerrada"},
    )
    assert wrong.status_code == 401

    unknown = await client.post(
        "/users/login",
        json={"email": "naoexiste@gmail.com", "password": "senha123"},
    )
    assert unknown.status_code == 401
    assert unknown.json() == wrong.json()


@pytest.mark.asyncio
async def test_login_checks_a_hash_for_unknown_email(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    hashes: list[str] = []
    monkeypatch.setattr(
        User, "verify_password", lambda user, _: bool(hashes.append(user.password_hash))
    )
    for email in ("teste@gmail.com", "naoexiste@gmail.com"):
        login = await client.post("/users/login", json={"email": email, "password": "senha123"})
        assert login.status_code == 401, email

    # mesmos parâmetros do argon2, logo mesmo custo
    known, unknown = (h.split("$")[:4] for h in hashes)
    assert known == unknown


@pytest.mark.asyncio
async def test_login_rate_limit(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    now = 1_000_000 * rate_limit.WINDOW_SECONDS
    monkeypatch.setattr(rate_limit.time, "time", lambda: now)
    monkeypatch.setattr(User, "verify_password", lambda user, password: password == "senha123")

    async def login(email: str, password: str) -> Response:
        return await client.post("/users/login", json={"email": email, "password": password})

    for _ in range(10):
        assert (await login("teste@gmail.com", "senhaerrada")).status_code == 401
    # nem a senha certa passa, e maiúscula não abre outra contagem
    blocked = await login("TESTE@gmail.com", "senha123")
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == str(rate_limit.WINDOW_SECONDS)

    # outra conta segue livre até o limite do IP
    for n in range(89):
        assert (await login(f"conta{n}@example.com", "senhaerrada")).status_code == 401, n
    assert (await login("outra@example.com", "senhaerrada")).status_code == 429

    now += rate_limit.WINDOW_SECONDS
    assert (await login("teste@gmail.com", "senha123")).status_code == 200


@pytest.mark.asyncio
async def test_invalid_tokens(client: AsyncClient, superadmin_header: dict) -> None:
    def signed(payload: dict) -> str:
        return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

    assert (await client.get("/users/me")).status_code == 401

    future = datetime.now(UTC) + timedelta(hours=1)
    valid = superadmin_header["Authorization"].removeprefix("Bearer ")
    mark = jwt.decode(valid, options={"verify_signature": False})["pwd"]
    tokens = [
        "invalido",
        jwt.encode(
            {"sub": "1", "exp": future}, "outro-segredo" * 3, algorithm=settings.jwt_algorithm
        ),
        signed({"exp": future}),
        signed({"sub": "abc", "exp": future}),
        signed({"sub": "1", "pwd": mark}),
        signed({"sub": "1", "pwd": mark, "exp": datetime.now(UTC) - timedelta(seconds=1)}),
        access_token(User(id=999, password="secret123")),
        signed({"sub": "1", "exp": future}),
        signed({"sub": "1", "pwd": mark, "exp": future}),
    ]
    for token in tokens:
        me = await client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 401, token


def test_password_is_optional_on_model() -> None:
    user = User(name="Ana", email="ana@example.com")
    assert user.password_hash is None

    user.set_password("secret123")
    assert user.verify_password("secret123")
    assert not user.verify_password("senhaerrada")

    user.password_hash = "hash invalido"
    assert not user.verify_password("secret123")


@pytest.mark.asyncio
async def test_create_lists_and_hides_password(
    client: AsyncClient, superadmin_header: dict, test_company: dict
) -> None:
    body = await create_user(
        client, superadmin_header, email="Ana@Example.com", company_id=test_company["id"]
    )
    assert body["email"] == "ana@example.com"
    assert "password" not in body
    assert "password_hash" not in body
    assert "secret123" not in body.values()
    assert body["company_id"] == test_company["id"]
    assert body["role"] == "user"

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
async def test_field_validation(
    client: AsyncClient, superadmin_header: dict, test_company: dict
) -> None:
    shortest = {"password": "x" * 8}
    user = await create_user(
        client, superadmin_header, name=" Ana ", company_id=test_company["id"], **shortest
    )
    assert user["name"] == "Ana"

    payload = {
        "name": "Bia",
        "email": "bia@example.com",
        "password": "secret123",
        "company_id": test_company["id"],
    }
    for changes in (
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 201},
        {"email": "invalido"},
        {"password": "x" * 7},
        {"password": "x" * 129},
        {"role": "superadmin"},
    ):
        created = await client.post(
            "/users", headers=superadmin_header, json={**payload, **changes}
        )
        assert created.status_code == 422, changes
        updated = await client.patch(
            f"/users/{user['id']}", headers=superadmin_header, json=changes
        )
        assert updated.status_code == 422, changes

    nulls = dict.fromkeys(("name", "email", "password", "role", "is_active"))
    for changes in (nulls, shortest):
        kept = await client.patch(f"/users/{user['id']}", headers=superadmin_header, json=changes)
        assert (kept.status_code, kept.json()) == (200, user), changes

    # espaço faz parte da senha
    await create_user(client, superadmin_header, **{**payload, "password": " secret123 "})
    assert (await login(client, "bia@example.com", "secret123")).status_code == 401
    assert (await login(client, "bia@example.com", " secret123 ")).status_code == 200
    assert (await login(client, "bia@example.com", "x" * 129)).status_code == 422


@pytest.mark.asyncio
async def test_duplicate_email(
    client: AsyncClient, superadmin_header: dict, test_company: dict
) -> None:
    payload = {
        "name": "Ana",
        "email": "ana@example.com",
        "password": "secret123",
        "company_id": test_company["id"],
    }
    assert (await client.post("/users", headers=superadmin_header, json=payload)).status_code == 201
    assert (await client.post("/users", headers=superadmin_header, json=payload)).status_code == 409

    superadmin = await get_me(client, superadmin_header)
    updated = await client.patch(
        f"/users/{superadmin['id']}", headers=superadmin_header, json={"email": "ana@example.com"}
    )
    assert updated.status_code == 409
    assert await get_me(client, superadmin_header) == superadmin


@pytest.mark.asyncio
async def test_superadmin_create_requires_existing_company(
    client: AsyncClient, superadmin_header: dict
) -> None:
    payload = {"name": "Ana", "email": "ana@example.com", "password": "secret123"}

    missing = await client.post("/users", headers=superadmin_header, json=payload)
    assert missing.status_code == 400

    unknown = await client.post(
        "/users", headers=superadmin_header, json={**payload, "company_id": 999}
    )
    assert unknown.status_code == 404


@pytest.mark.asyncio
async def test_create_authorizations(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    test_company: dict,
    other_company: dict,
) -> None:
    # admin cria na própria empresa, com ou sem company_id
    created = await create_user(client, admin_header)
    assert created["role"] == "user"
    assert created["company_id"] == test_company["id"]

    created = await create_user(
        client, admin_header, email="bia@example.com", company_id=test_company["id"], role="user"
    )
    assert created["company_id"] == test_company["id"]

    payload = {"name": "Leo", "email": "leo@example.com", "password": "secret123"}

    # admin não cria em outra empresa nem cria outro admin
    outside = await client.post(
        "/users", headers=admin_header, json={**payload, "company_id": other_company["id"]}
    )
    assert outside.status_code == 404

    new_admin = await client.post("/users", headers=admin_header, json={**payload, "role": "admin"})
    assert new_admin.status_code == 403

    # user não cria ninguém
    assert (await client.post("/users", headers=user_header, json=payload)).status_code == 403


@pytest.mark.asyncio
async def test_list_and_get_are_company_scoped(
    client: AsyncClient,
    superadmin_header: dict,
    user_header: dict,
    test_company: dict,
    other_company: dict,
) -> None:
    superadmin = await get_me(client, superadmin_header)
    user = await get_me(client, user_header)
    outsider = await create_user(client, superadmin_header, company_id=other_company["id"])

    # superadmin vê todas as empresas e pode filtrar
    listed = await client.get("/users", headers=superadmin_header)
    assert {u["id"] for u in listed.json()} == {superadmin["id"], user["id"], outsider["id"]}

    filtered = await client.get(
        f"/users?company_id={other_company['id']}", headers=superadmin_header
    )
    assert filtered.json() == [outsider]
    assert (
        await client.get(f"/users/{outsider['id']}", headers=superadmin_header)
    ).json() == outsider

    # user só vê a própria empresa
    own = await client.get(f"/users?company_id={test_company['id']}", headers=user_header)
    assert own.json() == [user]
    assert (await client.get(f"/users/{user['id']}", headers=user_header)).json() == user
    # nem avançando a página
    assert (await client.get("/users?offset=1", headers=user_header)).json() == []

    for path in (
        f"/users?company_id={other_company['id']}",
        f"/users/{outsider['id']}",
        "/users/999",
    ):
        assert (await client.get(path, headers=user_header)).status_code == 404, path


@pytest.mark.asyncio
async def test_me_update_and_delete(
    client: AsyncClient, superadmin_header: dict, user_header: dict
) -> None:
    me = await client.get("/users/me", headers=user_header)
    assert me.status_code == 200
    assert me.json()["name"] == "user"

    user_id = me.json()["id"]

    updated = await client.patch(
        f"/users/{user_id}",
        json={
            "password": "novasenha123",
            "current_password": "secret123",
        },
        headers=user_header,
    )
    assert updated.status_code == 200
    assert updated.json() == me.json()

    old_password = await client.post(
        "/users/login", json={"email": "user@example.com", "password": "secret123"}
    )
    assert old_password.status_code == 401
    new_password = await client.post(
        "/users/login", json={"email": "user@example.com", "password": "novasenha123"}
    )
    assert new_password.status_code == 200

    # a troca de senha derruba o token antigo
    assert (await client.get("/users/me", headers=user_header)).status_code == 401
    user_header = {"Authorization": f"Bearer {new_password.json()['access_token']}"}

    assert (await client.delete(f"/users/{user_id}", headers=user_header)).status_code == 403
    assert (await client.delete(f"/users/{user_id}", headers=superadmin_header)).status_code == 204
    assert (await client.get(f"/users/{user_id}", headers=superadmin_header)).status_code == 404
    assert (await client.get("/users/me", headers=user_header)).status_code == 401


@pytest.mark.asyncio
async def test_password_change(
    client: AsyncClient, superadmin_header: dict, user_header: dict
) -> None:
    user = await get_me(client, user_header)
    superadmin = await get_me(client, superadmin_header)

    # na própria conta, inclusive a do superadmin, a senha atual é obrigatória
    for headers, target in ((user_header, user), (superadmin_header, superadmin)):
        for extra in ({}, {"current_password": None}, {"current_password": "senhaerrada"}):
            denied = await client.patch(
                f"/users/{target['id']}", headers=headers, json={"password": "nova12345", **extra}
            )
            assert denied.status_code == 400, (target["email"], extra)
        assert (await client.get("/users/me", headers=headers)).json() == target

    # token roubado não testa senhas à vontade: esgotado o limite, nem a certa passa
    for _ in range(9):
        await client.patch(
            f"/users/{user['id']}",
            headers=user_header,
            json={"password": "nova12345", "current_password": "senhaerrada"},
        )
    blocked = await client.patch(
        f"/users/{user['id']}",
        headers=user_header,
        json={"password": "nova12345", "current_password": "secret123"},
    )
    assert blocked.status_code == 429

    # superadmin troca a senha de outra conta sem a atual, e o token dela cai
    changed = await client.patch(
        f"/users/{user['id']}", headers=superadmin_header, json={"password": "nova12345"}
    )
    assert changed.status_code == 200
    assert (await client.get("/users/me", headers=user_header)).status_code == 401
    assert (await client.get("/users/me", headers=superadmin_header)).status_code == 200


@pytest.mark.asyncio
async def test_update_authorizations(
    client: AsyncClient, db: Session, superadmin_header: dict, admin_header: dict, user_header: dict
) -> None:
    superadmin = await get_me(client, superadmin_header)
    admin = await get_me(client, admin_header)
    user = await get_me(client, user_header)

    # user: não edita colegas, não enxerga fora da empresa e não muda o próprio nome ou role
    forbidden = await client.patch(
        f"/users/{admin['id']}", headers=user_header, json={"name": "qualquer"}
    )
    assert forbidden.status_code == 403

    outside = await client.patch(
        f"/users/{superadmin['id']}", headers=user_header, json={"name": "qualquer"}
    )
    assert outside.status_code == 404

    for changes in ({"name": "qualquer"}, {"role": "admin"}, {"email": "novo@example.com"}):
        own = await client.patch(f"/users/{user['id']}", headers=user_header, json=changes)
        assert own.status_code == 403, changes

    # admin: só edita o nome dos usuários da empresa
    renamed = await client.patch(
        f"/users/{user['id']}", headers=admin_header, json={"name": "vendedor"}
    )
    assert renamed.status_code == 200
    assert renamed.json() == {**user, "name": "vendedor"}

    for changes in (
        {"password": "novasenha123"},
        {"email": "novo@example.com"},
        {"role": "admin"},
        {"name": "outro", "role": "admin"},
    ):
        denied = await client.patch(f"/users/{user['id']}", headers=admin_header, json=changes)
        assert denied.status_code == 403, changes
    assert (await get_me(client, user_header))["name"] == "vendedor"

    # superadmin não rebaixa a si mesmo; repetir o papel atual não é mudança
    path = f"/users/{superadmin['id']}"
    demoted = await client.patch(path, headers=superadmin_header, json={"role": "user"})
    assert demoted.status_code == 400
    kept = await client.patch(path, headers=superadmin_header, json={"role": "admin"})
    assert kept.json() == superadmin

    # nem outro superadmin: usuário comum sem empresa enxergaria os superadmins
    other = User(name="outro", email="outro@example.com", password="secret123", role="admin")
    db.add(other)
    db.commit()
    path = f"/users/{other.id}"
    demoted = await client.patch(path, headers=superadmin_header, json={"role": "user"})
    assert demoted.status_code == 400
    kept = await client.patch(
        path, headers=superadmin_header, json={"name": "novo", "role": "admin"}
    )
    assert (kept.status_code, kept.json()["name"]) == (200, "novo")

    # superadmin: edita todos os campos
    promoted = await client.patch(
        f"/users/{user['id']}",
        headers=superadmin_header,
        json={"name": "gerente", "email": "gerente@example.com", "role": "admin"},
    )
    assert promoted.status_code == 200
    assert promoted.json() == {
        **user,
        "name": "gerente",
        "email": "gerente@example.com",
        "role": "admin",
    }


@pytest.mark.asyncio
async def test_deactivate_authorizations(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    test_company: dict,
    other_company: dict,
) -> None:
    superadmin = await get_me(client, superadmin_header)
    admin = await get_me(client, admin_header)
    user = await get_me(client, user_header)
    other_admin = await create_user(
        client, superadmin_header, company_id=test_company["id"], role="admin"
    )
    outsider = await create_user(
        client, superadmin_header, email="bia@example.com", company_id=other_company["id"]
    )

    for headers, target, status in (
        (user_header, user, 403),
        (user_header, admin, 403),
        (admin_header, admin, 403),
        (admin_header, other_admin, 403),
        (admin_header, outsider, 404),
        (superadmin_header, superadmin, 400),
        (superadmin_header, other_admin, 200),
    ):
        response = await client.patch(
            f"/users/{target['id']}", headers=headers, json={"is_active": False}
        )
        assert response.status_code == status, (target["email"], response.text)


@pytest.mark.asyncio
async def test_delete_authorizations(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    test_company: dict,
    other_company: dict,
) -> None:
    admin = await get_me(client, admin_header)
    user = await get_me(client, user_header)
    other_admin = await create_user(
        client, superadmin_header, company_id=test_company["id"], role="admin"
    )
    outsider = await create_user(
        client, superadmin_header, email="bia@example.com", company_id=other_company["id"]
    )

    for target, status in (
        (admin["id"], 400),
        (other_admin["id"], 403),
        (outsider["id"], 404),
        (999, 404),
        (user["id"], 204),
    ):
        deleted = await client.delete(f"/users/{target}", headers=admin_header)
        assert deleted.status_code == status, target

    deleted = await client.delete(f"/users/{other_admin['id']}", headers=superadmin_header)
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_delete_user_with_tasks(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, user_header: dict
) -> None:
    user = await get_me(client, user_header)
    # contato de outro responsável: só a tarefa impede a exclusão
    body = {"name": "Ana", "responsible_user_id": (await get_me(client, admin_header))["id"]}
    contact = (await client.post("/contacts", headers=admin_header, json=body)).json()
    task = {
        "contact_id": contact["id"],
        "responsible_user_id": user["id"],
        "type": "call",
        "text": "Ligar",
        "due_at": "2026-12-31T15:00:00Z",
    }
    assert (await client.post("/tasks", headers=admin_header, json=task)).status_code == 201

    deleted = await client.delete(f"/users/{user['id']}", headers=superadmin_header)
    assert deleted.status_code == 409
    assert (await client.get("/users/me", headers=user_header)).status_code == 200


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
    assert (await reset(client, token, "x" * 7)).status_code == 422
    assert (await reset(client, token, "x" * 8)).status_code == 204
    again = await reset(client, token, "outra12345")
    assert (again.status_code, again.json()) == (400, INVALID_LINK)

    assert (await client.get("/users/me", headers=user_header)).status_code == 401
    assert (await login(client, "user@example.com", "secret123")).status_code == 401
    assert (await login(client, "user@example.com", "x" * 8)).status_code == 200


@pytest.mark.asyncio
async def test_login_lasts_12_hours_and_a_link_1_hour(
    client: AsyncClient, db: Session, superadmin_header: dict, outbox: list
) -> None:
    session = superadmin_header["Authorization"].removeprefix("Bearer ")
    exp = jwt.decode(session, options={"verify_signature": False})["exp"]
    await forgot(client, "teste@gmail.com")
    link = db.scalars(select(UserToken)).one()
    for expires_at, hours in ((datetime.fromtimestamp(exp, UTC), 12), (link.expires_at, 1)):
        left = expires_at - datetime.now(UTC)
        assert timedelta(hours=hours, minutes=-1) < left <= timedelta(hours=hours), hours


@pytest.mark.asyncio
async def test_deactivated_user_loses_access(
    client: AsyncClient, db: Session, admin_header: dict, user_header: dict, outbox: list
) -> None:
    user = await get_me(client, user_header)
    assert user["is_active"] is True
    path = f"/users/{user['id']}"
    await forgot(client)
    [(_, token)] = outbox

    off = await client.patch(path, headers=admin_header, json={"is_active": False})
    assert off.status_code == 200
    assert off.json() == {**user, "is_active": False}

    # cai a sessão aberta, o login e o link de senha, o já enviado e um novo
    assert (await client.get("/users/me", headers=user_header)).status_code == 401
    assert (await login(client, "user@example.com", "secret123")).status_code == 403
    assert (await reset(client, token)).status_code == 400
    await forgot(client)
    assert len(outbox) == 1

    # nem com link emitido no mesmo instante da desativação, nem com token que já diz desativado
    saved = db.get_one(User, user["id"])
    late = issue_token(db, saved, TokenType.PASSWORD_RESET)
    db.commit()
    assert (await reset(client, late)).status_code == 403
    headers = {"Authorization": f"Bearer {access_token(saved)}"}
    assert (await client.get("/users/me", headers=headers)).status_code == 401

    # senha errada não revela que a conta existe
    assert (await login(client, "user@example.com", "senhaerrada")).status_code == 401

    on = await client.patch(path, headers=admin_header, json={"is_active": True})
    assert on.json() == user
    assert (await login(client, "user@example.com", "secret123")).status_code == 200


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
async def test_other_changes_keep_the_pending_link(
    client: AsyncClient, admin_header: dict, user_header: dict, outbox: list
) -> None:
    user = await get_me(client, user_header)
    await forgot(client)
    await request_change(client, user_header)
    renamed = await client.patch(
        f"/users/{user['id']}", headers=admin_header, json={"name": "vendedor"}
    )
    assert renamed.status_code == 200
    [(_, reset_link), _] = outbox
    assert (await reset(client, reset_link)).status_code == 204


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

    # o limite é de cada usuário: o superadmin não herda o bloqueio
    other = await login(client, "teste@gmail.com", "senha123")
    other_header = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert (await request_change(client, other_header)).status_code == 400
    assert (await confirm(client, other_header, "inventado")).status_code == 400


@pytest.mark.asyncio
async def test_forgot_password_rate_limit_by_ip(client: AsyncClient) -> None:
    for n in range(20):
        assert (await forgot(client, f"conta{n}@example.com")).status_code == 200, n
    assert (await forgot(client, "outra@example.com")).status_code == 429


@pytest.mark.asyncio
async def test_invalid_body_counts_in_rate_limit(client: AsyncClient) -> None:
    for n in range(20):
        assert (await reset(client, "inventado", "curta")).status_code == 422, n
    assert (await reset(client, "inventado")).status_code == 429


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
