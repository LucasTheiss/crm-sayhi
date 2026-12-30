from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

NOT_FOUND = {"detail": "Registro não encontrado"}


async def my_id(client: AsyncClient, headers: dict) -> int:
    return (await client.get("/users/me", headers=headers)).json()["id"]


async def create(client: AsyncClient, headers: dict, path: str, **body) -> dict:
    created = await client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


async def create_targets(client: AsyncClient, headers: dict, **fields) -> SimpleNamespace:
    record = {"name": "Ana", **fields}
    pipeline = await create(client, headers, "/pipelines", **record)
    lead = await create(client, headers, "/leads", **record, pipeline_id=pipeline["id"])
    contact = await create(client, headers, "/contacts", **record)
    return SimpleNamespace(lead_id=lead["id"], contact_id=contact["id"])


@pytest.fixture
async def own(client: AsyncClient, admin_header: dict, user_header: dict) -> SimpleNamespace:
    responsible = await my_id(client, user_header)
    return await create_targets(client, admin_header, responsible_user_id=responsible)


@pytest.fixture
async def body(client: AsyncClient, user_header: dict, own: SimpleNamespace) -> dict:
    return {
        "lead_id": own.lead_id,
        "responsible_user_id": await my_id(client, user_header),
        "type": "call",
        "text": "Ligar",
        "due_at": "2026-12-31T15:00:00Z",
    }


@pytest.mark.asyncio
async def test_crud(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    test_company: dict,
    own: SimpleNamespace,
    body: dict,
) -> None:
    task = await create(client, user_header, "/tasks", **body)
    assert task == {
        "id": task["id"],
        "company_id": test_company["id"],
        "contact_id": None,
        **body,
        "is_completed": False,
        "result": None,
    }
    path = f"/tasks/{task['id']}"

    listed = {**task, "lead_name": "Ana", "contact_name": None}
    assert (await client.get("/tasks", headers=user_header)).json() == [listed]
    assert (await client.get(path, headers=user_header)).json() == task

    changes = {
        "contact_id": own.contact_id,
        "responsible_user_id": await my_id(client, admin_header),
        "type": "follow_up",
        "text": "Enviar proposta",
        "due_at": "2027-01-05T12:00:00Z",
        "is_completed": True,
        "result": "Proposta enviada",
    }
    updated = await client.patch(path, headers=admin_header, json=changes)
    assert updated.status_code == 200
    assert updated.json() == {**task, **changes, "lead_id": None}
    assert (await client.get(path, headers=user_header)).json() == updated.json()

    assert (await client.delete(path, headers=admin_header)).status_code == 204
    assert (await client.get(path, headers=user_header)).status_code == 404


@pytest.mark.asyncio
async def test_task_is_born_open_and_completing_does_not_ask_for_a_result(
    client: AsyncClient, admin_header: dict, body: dict
) -> None:
    task = await create(client, admin_header, "/tasks", **body, is_completed=True, result="Feito")
    assert (task["is_completed"], task["result"]) == (False, None)
    path = f"/tasks/{task['id']}"
    for changes, is_completed, result in (
        ({"is_completed": True}, True, None),
        ({"result": "Fechou"}, True, "Fechou"),
        ({"is_completed": False}, False, "Fechou"),
        ({"result": None}, False, None),
    ):
        updated = await client.patch(path, headers=admin_header, json=changes)
        assert updated.status_code == 200, changes
        expected = {**task, "is_completed": is_completed, "result": result}
        assert updated.json() == expected, changes


# quem não é admin só faz o que deixa rastro no histórico, na tarefa dele e na do colega
@pytest.mark.asyncio
@pytest.mark.parametrize("own_task", [True, False])
async def test_common_user_only_changes_the_due_date_and_completes(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    own: SimpleNamespace,
    body: dict,
    own_task: bool,
) -> None:
    user_id, admin_id = body["responsible_user_id"], await my_id(client, admin_header)
    body["responsible_user_id"], colleague = (
        (user_id, admin_id) if own_task else (admin_id, user_id)
    )
    other = await create_targets(client, admin_header, responsible_user_id=admin_id)
    refusal = {
        "detail": "Você só pode mudar o prazo da tarefa e concluí-la, e o resultado entra ao "
        "concluir. Peça o resto a um admin"
    }
    later, done = {"due_at": "2027-01-05T12:00:00Z"}, {"is_completed": True}
    for start, changes, as_user in (
        ({}, later, 200),
        ({}, done, 200),
        ({}, {**later, **done, "result": "Fechou"}, 200),
        (done, later, 200),
        (done, done, 200),  # clique duplo não muda nada
        ({}, {"text": "Enviar proposta"}, 403),
        ({}, {"type": "meeting"}, 403),
        ({}, {"responsible_user_id": colleague}, 403),
        ({}, {"lead_id": other.lead_id}, 403),
        ({}, {"lead_id": None, "contact_id": own.contact_id}, 403),
        (done, {"is_completed": False}, 403),
        ({}, {"result": "Fechou"}, 403),
        (done, {**done, "result": "Fechou"}, 403),
        ({**done, "result": "Ligou"}, {"result": None}, 403),
        # recusado inteiro: o permitido não entra junto com o proibido
        ({}, {**later, "text": "Enviar proposta"}, 403),
        ({}, {**done, "type": "meeting"}, 403),
    ):
        for headers, status in ((user_header, as_user), (admin_header, 200)):
            path = f"/tasks/{(await create(client, headers, '/tasks', **body))['id']}"
            before = (await client.patch(path, headers=admin_header, json=start)).json()
            answer = await client.patch(path, headers=headers, json=changes)
            assert answer.status_code == status, (start, changes)
            assert status == 200 or answer.json() == refusal, (start, changes)
            after = {**before, **changes} if status == 200 else before
            assert (await client.get(path, headers=headers)).json() == after, (start, changes)

    task = await create(client, user_header, "/tasks", **body)
    path = f"/tasks/{task['id']}"
    refused = await client.delete(path, headers=user_header)
    assert (refused.status_code, refused.json()) == (403, refusal)
    assert (await client.get(path, headers=user_header)).json() == task
    assert (await client.delete(path, headers=admin_header)).status_code == 204


@pytest.mark.asyncio
async def test_null_clears_only_the_result(
    client: AsyncClient, admin_header: dict, body: dict
) -> None:
    path = f"/tasks/{(await create(client, admin_header, '/tasks', **body))['id']}"
    done = {"is_completed": True, "result": "Fechou"}
    before = (await client.patch(path, headers=admin_header, json=done)).json()
    updated = await client.patch(path, headers=admin_header, json=dict.fromkeys(before))
    assert updated.status_code == 200
    assert updated.json() == {**before, "result": None}


@pytest.mark.asyncio
async def test_task_always_has_a_lead_or_a_contact(
    client: AsyncClient, admin_header: dict, own: SimpleNamespace, body: dict
) -> None:
    responsible = body["responsible_user_id"]
    other = await create_targets(client, admin_header, responsible_user_id=responsible)
    path = f"/tasks/{(await create(client, admin_header, '/tasks', **body))['id']}"
    for changes, target in (
        ({"contact_id": own.contact_id}, (None, own.contact_id)),
        ({"contact_id": None}, (None, own.contact_id)),
        ({"lead_id": None, "contact_id": other.contact_id}, (None, other.contact_id)),
        ({"lead_id": own.lead_id, "contact_id": None}, (own.lead_id, None)),
        ({"lead_id": other.lead_id}, (other.lead_id, None)),
        ({"lead_id": None, "contact_id": None}, (other.lead_id, None)),
    ):
        updated = await client.patch(path, headers=admin_header, json=changes)
        assert updated.status_code == 200, changes
        assert (updated.json()["lead_id"], updated.json()["contact_id"]) == target, changes

    both = {"lead_id": own.lead_id, "contact_id": own.contact_id}
    for method, url, wrong in (
        ("POST", "/tasks", both),
        ("POST", "/tasks", {"lead_id": None}),
        ("PATCH", path, both),
    ):
        refused = await client.request(method, url, headers=admin_header, json={**body, **wrong})
        assert refused.status_code == 422, (method, wrong)


@pytest.mark.asyncio
async def test_blank_is_the_same_as_null(
    client: AsyncClient, admin_header: dict, own: SimpleNamespace, body: dict
) -> None:
    task = await create(client, admin_header, "/tasks", **body)
    path = f"/tasks/{task['id']}"
    on_contact = {"lead_id": None, "contact_id": own.contact_id}
    moved = {**on_contact, "result": "Fechou"}
    for blank in ("", "   "):
        for sent, saved in (
            ({"contact_id": blank}, {}),
            ({"lead_id": blank, "contact_id": own.contact_id}, on_contact),
        ):
            created = await create(client, admin_header, "/tasks", **{**body, **sent})
            assert created == {**task, **saved, "id": created["id"]}, sent
        nobody = {**body, "lead_id": blank, "contact_id": blank}
        refused = await client.post("/tasks", headers=admin_header, json=nobody)
        assert refused.status_code == 422, blank
        assert "Informe lead_id ou contact_id, só um dos dois" in refused.text

        for changes, saved in (
            ({**moved, "lead_id": blank}, moved),
            ({"lead_id": blank, "contact_id": blank}, moved),
            ({"lead_id": own.lead_id, "contact_id": blank, "result": blank}, {}),
        ):
            updated = await client.patch(path, headers=admin_header, json=changes)
            assert updated.status_code == 200, changes
            assert updated.json() == {**task, **saved}, changes
            assert (await client.get(path, headers=admin_header)).json() == updated.json(), changes


# a API recusa antes; o CHECK protege de quem grava por fora dela
@pytest.mark.asyncio
async def test_database_refuses_task_without_one_target(
    client: AsyncClient, db: Session, user_header: dict, own: SimpleNamespace, body: dict
) -> None:
    await create(client, user_header, "/tasks", **{**body, "type": "follow_up"})
    for change in ("lead_id = NULL", f"contact_id = {own.contact_id}"):
        with pytest.raises(IntegrityError, match="ck_tasks_target"):
            db.execute(text(f"UPDATE tasks SET {change}"))
        db.rollback()
    assert db.scalars(text("SELECT type FROM tasks")).all() == ["follow_up"]


@pytest.mark.asyncio
async def test_list_is_nearest_first_and_filters_add_up(
    client: AsyncClient, admin_header: dict, user_header: dict, own: SimpleNamespace, body: dict
) -> None:
    admin_id = await my_id(client, admin_header)
    contact = {"lead_id": None, "contact_id": own.contact_id}
    a, b, c, late = [
        (await create(client, user_header, "/tasks", **{**body, **fields}))["id"]
        for fields in (
            # são 2h do dia 1 em UTC: vence depois das duas seguintes
            {"due_at": "2026-12-31T23:00:00-03:00"},
            {"due_at": "2027-01-01T01:00:00Z", "responsible_user_id": admin_id},
            {"due_at": "2027-01-01T01:00:00Z", **contact},
            {"due_at": "2020-01-01T00:00:00Z", **contact, "responsible_user_id": admin_id},
        )
    ]
    done = await client.patch(f"/tasks/{late}", headers=user_header, json={"is_completed": True})
    assert done.status_code == 200
    for query, expected in (
        ("", [late, b, c, a]),
        ("limit=2&offset=1", [b, c]),
        (f"lead_id={own.lead_id}", [b, a]),
        (f"contact_id={own.contact_id}", [late, c]),
        (f"responsible_user_id={admin_id}", [late, b]),
        ("is_completed=true", [late]),
        ("is_completed=false", [b, c, a]),
        (f"responsible_user_id={admin_id}&is_completed=false", [b]),
        (f"lead_id={own.lead_id}&contact_id={own.contact_id}", []),
    ):
        listed = await client.get(f"/tasks?{query}", headers=user_header)
        assert [row["id"] for row in listed.json()] == expected, query


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, user_header: dict, body: dict) -> None:
    path = f"/tasks/{(await create(client, user_header, '/tasks', **body))['id']}"
    for changes in (
        # coluna obrigatória: no PATCH, vazio não pode passar por "não mudou nada"
        {"responsible_user_id": ""},
        {"type": ""},
        {"due_at": ""},
        {"text": ""},
        {"text": "   "},
        {"text": "x" * 256},
        {"type": "email"},
        {"due_at": "2026-12-31T15:00:00"},
        # lido como segundos desde 1970, viraria 23/08/1970
        {"due_at": "20261231"},
        {"due_at": 20261231},
        # em UTC é o ano 10000: o Postgres grava, mas depois nenhuma lista consegue ler
        {"due_at": "9999-12-31T23:59:59-03:00"},
    ):
        created = await client.post("/tasks", headers=user_header, json={**body, **changes})
        assert created.status_code == 422, changes
        updated = await client.patch(path, headers=user_header, json=changes)
        assert updated.status_code == 422, changes

    for changes in ({"is_completed": ""}, {"result": "x" * 256}):
        refused = await client.patch(path, headers=user_header, json=changes)
        assert refused.status_code == 422, changes

    for field in ("responsible_user_id", "type", "text", "due_at"):
        missing = {k: v for k, v in body.items() if k != field}
        refused = await client.post("/tasks", headers=user_header, json=missing)
        assert refused.status_code == 422, field


@pytest.fixture
async def outside(client: AsyncClient, superadmin_header: dict, other_company: dict) -> dict:
    company = {"company_id": other_company["id"]}
    user = {"name": "Bia", "email": "bia@example.com", "password": "secret123", **company}
    record = {
        "responsible_user_id": (await create(client, superadmin_header, "/users", **user))["id"],
        **company,
    }
    return {**record, **vars(await create_targets(client, superadmin_header, **record))}


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient, superadmin_header: dict, user_header: dict, outside: dict, body: dict
) -> None:
    mine = await create(client, user_header, "/tasks", **body)
    foreign_body = {**body, **outside, "contact_id": None}
    foreign = await create(client, superadmin_header, "/tasks", **foreign_body)
    path = f"/tasks/{foreign['id']}"

    listed = {**mine, "lead_name": "Ana", "contact_name": None}
    assert (await client.get("/tasks", headers=user_header)).json() == [listed]
    # filtrar por id de outra empresa não mostra a tarefa nem conta que o id existe
    filtered = await client.get(f"/tasks?lead_id={outside['lead_id']}", headers=user_header)
    assert (filtered.status_code, filtered.json()) == (200, [])
    for method, url, payload in (
        ("GET", f"/tasks?company_id={outside['company_id']}", None),
        ("POST", "/tasks", foreign_body),
        ("GET", path, None),
        ("PATCH", path, {"text": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=user_header, json=payload)
        assert response.status_code == 404, (method, url)
        assert response.json() == NOT_FOUND, (method, url)

    without_company = await client.post("/tasks", headers=superadmin_header, json=body)
    assert without_company.status_code == 400


@pytest.mark.asyncio
async def test_ids_are_from_the_company_of_the_task(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    test_company: dict,
    outside: dict,
    body: dict,
) -> None:
    path = f"/tasks/{(await create(client, admin_header, '/tasks', **body))['id']}"
    body["company_id"] = test_company["id"]
    # nem o superadmin, que alcança todas as empresas, passa de uma para a outra
    for headers in (admin_header, superadmin_header):
        for changes in (
            {"lead_id": outside["lead_id"]},
            {"lead_id": None, "contact_id": outside["contact_id"]},
            {"responsible_user_id": outside["responsible_user_id"]},
        ):
            for method, url in (("POST", "/tasks"), ("PATCH", path)):
                payload = {**body, **changes}
                refused = await client.request(method, url, headers=headers, json=payload)
                assert refused.status_code == 404, (method, changes)
                assert refused.json() == NOT_FOUND, (method, changes)


@pytest.mark.asyncio
async def test_deactivated_responsible_is_refused(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, user_header: dict, body: dict
) -> None:
    off = {"responsible_user_id": await my_id(client, admin_header)}
    before = await create(client, user_header, "/tasks", **{**body, **off})
    path = f"/tasks/{(await create(client, user_header, '/tasks', **body))['id']}"
    await client.patch(
        f"/users/{off['responsible_user_id']}", headers=superadmin_header, json={"is_active": False}
    )
    for method, url, headers in (
        ("POST", "/tasks", user_header),
        ("PATCH", path, superadmin_header),
    ):
        refused = await client.request(method, url, headers=headers, json={**body, **off})
        assert refused.status_code == 400, method
        assert refused.json() == {"detail": "O responsável está desativado, escolha outro usuário"}

    # a tarefa que já era dele continua com ele e pode ser concluída
    done = await client.patch(
        f"/tasks/{before['id']}", headers=user_header, json={"is_completed": True}
    )
    assert done.json() == {**before, "is_completed": True}


@pytest.mark.asyncio
@pytest.mark.parametrize("table", ["leads", "contacts", "users"])
async def test_related_record_deleted_by_another_request(
    client: AsyncClient,
    admin_header: dict,
    body: dict,
    monkeypatch: pytest.MonkeyPatch,
    table: str,
) -> None:
    path = f"/tasks/{(await create(client, admin_header, '/tasks', **body))['id']}"
    responsible = body["responsible_user_id"]
    other = await create_targets(client, admin_header, responsible_user_id=responsible)
    # não fez nada: quem é autor de evento no histórico não é excluído
    idle = {"name": "Bia", "email": "bia@example.com", "password": "secret123"}
    idle_id = (await create(client, admin_header, "/users", **idle))["id"]
    target, changes = {
        "leads": (other.lead_id, {"lead_id": other.lead_id}),
        "contacts": (other.contact_id, {"lead_id": None, "contact_id": other.contact_id}),
        "users": (idle_id, {"responsible_user_id": idle_id}),
    }[table]
    commit = Session.commit

    def commit_with_rival(db: Session) -> None:
        # texto puro: a Session não fica sabendo, como se fosse outro pedido
        assert db.execute(text(f"DELETE FROM {table} WHERE id = {target}")).rowcount == 1
        commit(db)

    monkeypatch.setattr(Session, "commit", commit_with_rival)
    for method, url in (("POST", "/tasks"), ("PATCH", path)):
        refused = await client.request(method, url, headers=admin_header, json={**body, **changes})
        assert refused.status_code == 409, method
        assert refused.json() == {
            "detail": "Não foi possível salvar a tarefa, recarregue a página e tente de novo"
        }


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient, body: dict) -> None:
    for method, url in (
        ("GET", "/tasks"),
        ("POST", "/tasks"),
        ("GET", "/tasks/1"),
        ("PATCH", "/tasks/1"),
        ("DELETE", "/tasks/1"),
    ):
        assert (await client.request(method, url, json=body)).status_code == 401, (method, url)
