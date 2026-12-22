from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient, Response
from sqlalchemy.orm import Session

from app.core import rate_limit
from app.core.auth import access_token
from app.core.config import settings
from app.modules import Lead, Task, User
from app.modules.tasks.enums import TaskType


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
    client: AsyncClient, superadmin_header: dict, admin_header: dict, user_header: dict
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
    client: AsyncClient, db: Session, superadmin_header: dict, user_header: dict
) -> None:
    user = await get_me(client, user_header)
    db.add(Lead(id=1))
    db.flush()
    db.add(
        Task(
            company_id=user["company_id"],
            lead_id=1,
            responsible_user_id=user["id"],
            type=TaskType.CALL,
            text="Ligar",
            due_at=datetime(2026, 12, 31, tzinfo=UTC),
            is_completed=False,
            result="",
        )
    )
    db.commit()

    deleted = await client.delete(f"/users/{user['id']}", headers=superadmin_header)
    assert deleted.status_code == 409
    assert (await client.get("/users/me", headers=user_header)).status_code == 200
