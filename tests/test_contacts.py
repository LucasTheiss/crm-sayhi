import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.orm import Session


async def my_id(client: AsyncClient, headers: dict) -> int:
    return (await client.get("/users/me", headers=headers)).json()["id"]


@pytest.fixture
async def body(client: AsyncClient, user_header: dict) -> dict:
    return {
        "responsible_user_id": await my_id(client, user_header),
        "name": "Ana",
        "phone": "+55 11 99999-0000",
        "email": "ana@example.com",
    }


@pytest.fixture
async def outsider_id(client: AsyncClient, superadmin_header: dict, other_company: dict) -> int:
    user = {"name": "Bia", "email": "bia@example.com", "password": "secret123"}
    created = await client.post(
        "/users", headers=superadmin_header, json={**user, "company_id": other_company["id"]}
    )
    return created.json()["id"]


async def create_contact(client: AsyncClient, headers: dict, body: dict) -> dict:
    created = await client.post("/contacts", headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_crud(
    client: AsyncClient, admin_header: dict, user_header: dict, test_company: dict, body: dict
) -> None:
    contact = await create_contact(client, user_header, body)
    assert contact == {
        "id": contact["id"],
        "company_id": test_company["id"],
        **body,
        "custom_fields": {},
        "created_at": contact["created_at"],
    }
    path = f"/contacts/{contact['id']}"

    assert (await client.get("/contacts", headers=user_header)).json() == [contact]
    assert (await client.get(path, headers=user_header)).json() == contact

    changes = {"name": "Bia", "responsible_user_id": await my_id(client, admin_header)}
    updated = await client.patch(path, headers=user_header, json=changes)
    assert updated.status_code == 200
    assert updated.json() == {**contact, **changes}
    assert (await client.get(path, headers=user_header)).json() == updated.json()

    # só o admin exclui
    assert (await client.delete(path, headers=user_header)).status_code == 403
    assert (await client.delete(path, headers=admin_header)).status_code == 204
    assert (await client.get(path, headers=user_header)).status_code == 404


@pytest.mark.asyncio
async def test_only_phone_and_email_are_optional(
    client: AsyncClient, user_header: dict, body: dict
) -> None:
    empty = {"phone": None, "email": None}
    contact = await create_contact(client, user_header, body)
    updated = await client.patch(
        f"/contacts/{contact['id']}", headers=user_header, json=dict.fromkeys(body)
    )
    assert updated.status_code == 200
    assert updated.json() == {**contact, **empty}

    required = {k: v for k, v in body.items() if k not in empty}
    created = await create_contact(client, user_header, required)
    assert created == {**contact, **empty, "id": created["id"], "created_at": created["created_at"]}
    for field in required:
        missing = {k: v for k, v in body.items() if k != field}
        refused = await client.post("/contacts", headers=user_header, json=missing)
        assert refused.status_code == 422, field


@pytest.mark.asyncio
async def test_blank_phone_and_email_are_saved_as_null(
    client: AsyncClient, user_header: dict, body: dict
) -> None:
    empty = {"phone": None, "email": None}
    for blank in ("", "   "):
        contact = await create_contact(client, user_header, body)
        path = f"/contacts/{contact['id']}"
        changes = dict.fromkeys(empty, blank)
        updated = await client.patch(path, headers=user_header, json=changes)
        assert updated.status_code == 200, blank
        assert updated.json() == {**contact, **empty}, blank
        assert (await client.get(path, headers=user_header)).json() == updated.json(), blank

        created = await create_contact(client, user_header, {**body, **changes})
        new = {"id": created["id"], "created_at": created["created_at"]}
        assert created == {**contact, **empty, **new}, blank


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, user_header: dict, body: dict) -> None:
    path = f"/contacts/{(await create_contact(client, user_header, body))['id']}"
    for changes in (
        # coluna obrigatória: no PATCH, vazio não pode passar por "não mudou nada"
        {"responsible_user_id": ""},
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 201},
        {"phone": "9" * 31},
        {"email": "invalido"},
    ):
        created = await client.post("/contacts", headers=user_header, json={**body, **changes})
        assert created.status_code == 422, changes
        updated = await client.patch(path, headers=user_header, json=changes)
        assert updated.status_code == 422, changes


@pytest.mark.asyncio
async def test_email_is_saved_in_lowercase(
    client: AsyncClient, user_header: dict, body: dict
) -> None:
    contact = await create_contact(client, user_header, {**body, "email": "Ana@Example.com"})
    assert contact["email"] == "ana@example.com"
    updated = await client.patch(
        f"/contacts/{contact['id']}", headers=user_header, json={"email": "BIA@Example.com"}
    )
    assert updated.json() == {**contact, "email": "bia@example.com"}


@pytest.mark.asyncio
async def test_email_is_unique_within_company(
    client: AsyncClient,
    superadmin_header: dict,
    user_header: dict,
    other_company: dict,
    outsider_id: int,
    body: dict,
) -> None:
    await create_contact(client, user_header, body)
    repeated = await client.post(
        "/contacts", headers=user_header, json={**body, "email": "ANA@example.com"}
    )
    assert repeated.status_code == 409
    assert repeated.json() == {"detail": "Já existe um contato com esse e-mail"}

    # contato sem e-mail não repete ninguém
    for empty in (None, None, "", ""):
        other = await create_contact(client, user_header, {**body, "email": empty})
    updated = await client.patch(
        f"/contacts/{other['id']}", headers=user_header, json={"email": body["email"]}
    )
    assert updated.status_code == 409

    outside = {"company_id": other_company["id"], "responsible_user_id": outsider_id}
    await create_contact(client, superadmin_header, {**body, **outside})


@pytest.mark.asyncio
async def test_list_is_newest_first(client: AsyncClient, user_header: dict, body: dict) -> None:
    old, middle, new = [
        await create_contact(client, user_header, {**body, "email": email})
        for email in ("c@example.com", "a@example.com", "b@example.com")
    ]
    listed = await client.get("/contacts", headers=user_header)
    assert listed.json() == [new, middle, old]


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    other_company: dict,
    outsider_id: int,
    body: dict,
) -> None:
    own = await create_contact(client, user_header, body)
    outside_body = {
        **body,
        "company_id": other_company["id"],
        "responsible_user_id": outsider_id,
    }
    outside = await create_contact(client, superadmin_header, outside_body)
    path = f"/contacts/{outside['id']}"

    assert (await client.get("/contacts", headers=user_header)).json() == [own]
    for method, url, payload in (
        ("GET", f"/contacts?company_id={other_company['id']}", None),
        ("POST", "/contacts", outside_body),
        ("GET", path, None),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=admin_header, json=payload)
        assert response.status_code == 404, (method, url)

    without_company = await client.post("/contacts", headers=superadmin_header, json=body)
    assert without_company.status_code == 400


@pytest.mark.asyncio
async def test_responsible_is_from_the_company_of_the_contact(
    client: AsyncClient,
    superadmin_header: dict,
    user_header: dict,
    test_company: dict,
    outsider_id: int,
    body: dict,
) -> None:
    path = f"/contacts/{(await create_contact(client, user_header, body))['id']}"
    # nem o superadmin, que alcança todas as empresas, passa de uma para a outra
    for headers in (user_header, superadmin_header):
        for responsible in (outsider_id, await my_id(client, superadmin_header), 999):
            changes = {"responsible_user_id": responsible}
            created = await client.post(
                "/contacts",
                headers=headers,
                json={**body, **changes, "company_id": test_company["id"]},
            )
            assert created.status_code == 404, responsible
            updated = await client.patch(path, headers=headers, json=changes)
            assert updated.status_code == 404, responsible


@pytest.mark.asyncio
async def test_deactivated_responsible_is_refused(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    body: dict,
) -> None:
    off = {"responsible_user_id": await my_id(client, admin_header)}
    before = await create_contact(client, user_header, {**body, **off, "email": None})
    path = f"/contacts/{(await create_contact(client, user_header, body))['id']}"
    deactivated = await client.patch(
        f"/users/{off['responsible_user_id']}", headers=superadmin_header, json={"is_active": False}
    )
    assert deactivated.status_code == 200

    for method, url in (("POST", "/contacts"), ("PATCH", path)):
        refused = await client.request(method, url, headers=user_header, json={**body, **off})
        assert refused.status_code == 400, method
        assert refused.json() == {"detail": "O responsável está desativado, escolha outro usuário"}

    # o contato que já era dele continua com ele e pode ser editado
    renamed = await client.patch(
        f"/contacts/{before['id']}", headers=user_header, json={"name": "Bia"}
    )
    assert renamed.json() == {**before, "name": "Bia"}


@pytest.mark.asyncio
async def test_responsible_deleted_by_another_request(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    body: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = f"/contacts/{(await create_contact(client, user_header, body))['id']}"
    admin_id = await my_id(client, admin_header)
    commit = Session.commit

    def commit_with_rival(db: Session) -> None:
        # texto puro: a Session não fica sabendo, como se fosse outro pedido
        assert db.execute(text(f"DELETE FROM users WHERE id = {admin_id}")).rowcount == 1
        commit(db)

    monkeypatch.setattr(Session, "commit", commit_with_rival)
    for method, url in (("POST", "/contacts"), ("PATCH", path)):
        response = await client.request(
            method,
            url,
            headers=user_header,
            json={**body, "email": None, "responsible_user_id": admin_id},
        )
        assert response.status_code == 409, method


@pytest.mark.asyncio
async def test_delete_with_dependents(
    client: AsyncClient, admin_header: dict, user_header: dict, body: dict
) -> None:
    # criado pelo admin: autor de evento também não é excluído, e aqui a causa é o responsável
    contact = await create_contact(client, admin_header, body)
    responsible = body["responsible_user_id"]
    in_use = await client.delete(f"/users/{responsible}", headers=admin_header)
    assert in_use.status_code == 409

    task = {
        "contact_id": contact["id"],
        "responsible_user_id": responsible,
        "type": "call",
        "text": "Ligar",
        "due_at": "2026-12-31T15:00:00Z",
    }
    assert (await client.post("/tasks", headers=user_header, json=task)).status_code == 201
    # as tarefas do contato vão junto
    deleted = await client.delete(f"/contacts/{contact['id']}", headers=admin_header)
    assert deleted.status_code == 204
    assert (await client.get("/tasks", headers=user_header)).json() == []


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient, body: dict) -> None:
    for method, url in (
        ("GET", "/contacts"),
        ("POST", "/contacts"),
        ("GET", "/contacts/1"),
        ("PATCH", "/contacts/1"),
        ("DELETE", "/contacts/1"),
    ):
        assert (await client.request(method, url, json=body)).status_code == 401, (method, url)
