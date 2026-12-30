from functools import partial
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base
from app.modules import Company, History, Tag, Tagging, User, UserToken
from app.modules.history.service import EVENTS

NOT_FOUND = {"detail": "Registro não encontrado"}


async def create(client: AsyncClient, headers: dict, path: str, **body) -> dict:
    created = await client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


async def edit(client: AsyncClient, headers: dict, path: str, **changes) -> dict:
    updated = await client.patch(path, headers=headers, json=changes)
    assert updated.status_code == 200, updated.text
    return updated.json()


async def get_stages(client: AsyncClient, headers: dict, pipeline: dict) -> list[dict]:
    path = f"/pipeline_stages?pipeline_id={pipeline['id']}"
    return (await client.get(path, headers=headers)).json()


# do mais antigo para o mais novo, sem o que só o banco sabe: id e data
async def history(client: AsyncClient, headers: dict, query: str) -> list[dict]:
    listed = (await client.get(f"/history{query}", headers=headers)).json()
    ids = [row.pop("id") for row in listed]
    assert ids == sorted(ids, reverse=True)
    assert all(row.pop("created_at") for row in listed)
    return listed[::-1]


def named(row: dict) -> dict:
    return {"id": row["id"], "name": row["name"]}


# a linha inteira do evento, menos o id e a data
def line(author: dict, type: str, before: dict, after: dict, **fields) -> dict:
    payload = {"before": before, "after": after}
    if "record" in fields:
        payload["record"] = fields.pop("record")
    return {
        "company_id": author["company_id"],
        "lead_id": None,
        "contact_id": None,
        "author_id": author["id"],
        "author_name": author["name"],
        "type": type,
        "payload": payload,
        **fields,
    }


@pytest.fixture
async def admin(client: AsyncClient, admin_header: dict) -> dict:
    return (await client.get("/users/me", headers=admin_header)).json()


@pytest.fixture
async def user(client: AsyncClient, user_header: dict) -> dict:
    return (await client.get("/users/me", headers=user_header)).json()


# ids de um funil, um lead nele e um contato
async def create_records(client: AsyncClient, headers: dict, **fields) -> SimpleNamespace:
    # um body só para todos: cada rota ignora o campo que não é dela
    body = {"name": "Ana", **fields}
    body["pipeline_id"] = (await create(client, headers, "/pipelines", **body))["id"]
    lead, contact = [
        (await create(client, headers, path, **body))["id"] for path in ("/leads", "/contacts")
    ]
    return SimpleNamespace(pipeline_id=body["pipeline_id"], lead_id=lead, contact_id=contact)


@pytest.fixture
async def own(client: AsyncClient, admin_header: dict, admin: dict) -> SimpleNamespace:
    return await create_records(client, admin_header, responsible_user_id=admin["id"])


@pytest.fixture
async def outside(
    client: AsyncClient, superadmin_header: dict, other_company: dict
) -> SimpleNamespace:
    company = {"company_id": other_company["id"]}
    bia = {"name": "Bia", "email": "bia@example.com", "password": "secret123", **company}
    responsible = (await create(client, superadmin_header, "/users", **bia))["id"]
    records = await create_records(
        client, superadmin_header, responsible_user_id=responsible, **company
    )
    return SimpleNamespace(**vars(records), **company, user_id=responsible)


# model novo entra em EVENTS ou aqui: sem isso, a mudança dele não deixaria rastro
def test_every_model_is_tracked_or_left_out_on_purpose() -> None:
    left_out = {Company, History, Tagging, UserToken}
    assert {mapper.class_ for mapper in Base.registry.mappers} == EVENTS.keys() ^ left_out


@pytest.mark.asyncio
async def test_lead_timeline(
    client: AsyncClient, admin_header: dict, user_header: dict, admin: dict, user: dict
) -> None:
    post = partial(create, client, admin_header)
    ana, bia = [
        await post("/contacts", name=name, responsible_user_id=admin["id"])
        for name in ("Ana", "Bia")
    ]
    cost, delay = [await post("/loss_reasons", name=name) for name in ("Preço", "Prazo")]
    sales, support = [await post("/pipelines", name=name) for name in ("Vendas", "Suporte")]
    new, won, lost = await get_stages(client, admin_header, sales)
    entry, *_ = await get_stages(client, admin_header, support)

    body = {"name": "Site", "stage_id": new["id"], "contact_id": ana["id"], "price": "1500"}
    lead = await post("/leads", **body, responsible_user_id=admin["id"])
    patch = partial(edit, client, admin_header, f"/leads/{lead['id']}")
    await patch(price="2000")
    await patch(responsible_user_id=user["id"])
    await patch(contact_id=bia["id"])
    lost_at = (await patch(stage_id=lost["id"], loss_reason_id=cost["id"]))["closed_at"]
    await patch(loss_reason_id=delay["id"])
    await patch(stage_id=entry["id"])
    # nada disso muda o que vira evento
    same = {"price": "2000.0", "responsible_user_id": user["id"], "contact_id": bia["id"]}
    for changes in ({}, {"name": "Loja"}, {**same, "stage_id": entry["id"]}):
        await patch(**changes)
    # um pedido, quatro eventos
    changes = {"price": None, "contact_id": None, "responsible_user_id": admin["id"]}
    won_at = (await patch(**changes, stage_id=won["id"]))["closed_at"]

    def at(pipeline: dict, stage: dict, reason: dict | None, closed_at: str | None) -> dict:
        return {
            "pipeline": named(pipeline),
            "stage": named(stage),
            "loss_reason": reason and named(reason),
            "closed_at": closed_at,
        }

    start = {"price": "1500.00", "contact": named(ana), "responsible_user": named(admin)}
    assert await history(client, user_header, f"?lead_id={lead['id']}") == [
        line(admin, type, before, after, lead_id=lead["id"])
        for type, before, after in (
            ("created", {}, {**start, "pipeline": named(sales), "stage": named(new)}),
            ("price_changed", {"price": "1500.00"}, {"price": "2000.00"}),
            (
                "responsible_changed",
                {"responsible_user": named(admin)},
                {"responsible_user": named(user)},
            ),
            ("contact_changed", {"contact": named(ana)}, {"contact": named(bia)}),
            ("stage_changed", at(sales, new, None, None), at(sales, lost, cost, lost_at)),
            ("stage_changed", at(sales, lost, cost, lost_at), at(sales, lost, delay, lost_at)),
            ("stage_changed", at(sales, lost, delay, lost_at), at(support, entry, None, None)),
            ("stage_changed", at(support, entry, None, None), at(sales, won, None, won_at)),
            ("price_changed", {"price": "2000.00"}, {"price": None}),
            (
                "responsible_changed",
                {"responsible_user": named(user)},
                {"responsible_user": named(admin)},
            ),
            ("contact_changed", {"contact": named(bia)}, {"contact": None}),
        )
    ]


@pytest.mark.asyncio
async def test_contact_timeline(
    client: AsyncClient, admin_header: dict, user_header: dict, admin: dict, user: dict
) -> None:
    person = {"name": "Ana", "phone": "11999990000", "email": "ana@example.com"}
    responsible = {"responsible_user_id": user["id"]}
    contact = await create(client, user_header, "/contacts", **person, **responsible)
    patch = partial(edit, client, admin_header, f"/contacts/{contact['id']}")
    await patch(name="Bia", phone=None, email="bia@example.com", **responsible)
    await patch(responsible_user_id=admin["id"])

    before, after = {"responsible_user": named(user)}, {"responsible_user": named(admin)}
    assert await history(client, user_header, f"?contact_id={contact['id']}") == [
        line(user, "created", {}, before, contact_id=contact["id"]),
        line(admin, "responsible_changed", before, after, contact_id=contact["id"]),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["lead_id", "contact_id"])
async def test_task_timeline(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    admin: dict,
    user: dict,
    own: SimpleNamespace,
    target: str,
) -> None:
    place = {target: getattr(own, target)}
    timeline = partial(history, client, user_header, f"?{target}={place[target]}")
    body = {"type": "call", "text": "Ligar", "due_at": "2027-01-01T12:00:00Z", **place}
    events = await timeline()
    task = await create(client, user_header, "/tasks", **body, responsible_user_id=user["id"])
    path = f"/tasks/{task['id']}"
    record = {"table": "tasks", "id": task["id"], "name": "Ligar cedo"}
    of_user, of_admin = [{"responsible_user": named(person)} for person in (user, admin)]

    for changes, expected in (
        # sem rastro de propósito, e o valor que já estava
        ({"text": "Ligar cedo"}, []),
        ({"type": "meeting"}, []),
        ({"responsible_user_id": user["id"], **place}, []),
        ({"due_at": "2027-01-01T09:00:00-03:00"}, []),
        (
            {"due_at": "2027-01-02T12:00:00Z"},
            [
                (
                    "task_changed",
                    {"due_at": "2027-01-01T12:00:00Z"},
                    {"due_at": "2027-01-02T12:00:00Z"},
                )
            ],
        ),
        ({"responsible_user_id": admin["id"]}, [("task_changed", of_user, of_admin)]),
        ({"is_completed": True}, [("task_completed", {}, {"type": "meeting", "result": None})]),
        # também sem rastro: resultado escrito depois, e reabrir
        ({"is_completed": True, "result": "Atendeu"}, []),
        ({"is_completed": False}, []),
        # um pedido só: um evento com tudo o que mudou, e o da conclusão
        (
            {
                "due_at": "2027-01-03T12:00:00Z",
                "responsible_user_id": user["id"],
                "is_completed": True,
                "result": "Fechou",
            },
            [
                (
                    "task_changed",
                    {"due_at": "2027-01-02T12:00:00Z", **of_admin},
                    {"due_at": "2027-01-03T12:00:00Z", **of_user},
                ),
                ("task_completed", {}, {"type": "meeting", "result": "Fechou"}),
            ],
        ),
    ):
        await edit(client, admin_header, path, **changes)
        events += [
            line(admin, type, before, after, record=record, **place)
            for type, before, after in expected
        ]
        assert await timeline() == events, changes

    assert (await client.delete(path, headers=admin_header)).status_code == 204
    before = {"type": "meeting", "text": "Ligar cedo", "due_at": "2027-01-03T12:00:00Z", **of_user}
    before |= {"is_completed": True, "result": "Fechou"}
    events.append(line(admin, "task_deleted", before, {}, record=record, **place))
    assert await timeline() == events


@pytest.mark.asyncio
@pytest.mark.parametrize("old", ["lead", "contact"])
@pytest.mark.parametrize("new", ["lead", "contact"])
async def test_moved_task_is_in_both_timelines(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    admin: dict,
    user: dict,
    own: SimpleNamespace,
    old: str,
    new: str,
) -> None:
    other = await create_records(client, admin_header, name="Bia", responsible_user_id=user["id"])
    source = {f"{old}_id": getattr(own, f"{old}_id")}
    target = {f"{new}_id": getattr(other, f"{new}_id")}
    body = {"type": "call", "text": "Ligar", "due_at": "2026-12-31T15:00:00Z", **source}
    task = await create(client, user_header, "/tasks", **body, responsible_user_id=user["id"])
    await edit(client, admin_header, f"/tasks/{task['id']}", **target, is_completed=True)

    record = {"table": "tasks", "id": task["id"], "name": "Ligar"}
    both = {} if old == new else {old: None, new: None}
    before = {**both, old: {"id": source[f"{old}_id"], "name": "Ana"}}
    after = {**both, new: {"id": target[f"{new}_id"], "name": "Bia"}}
    moved = ("task_changed", before, after)
    # concluída já no lugar novo: o antigo só mostra para onde ela foi
    completed = ("task_completed", {}, {"type": "call", "result": None})
    for place, expected in ((source, [moved]), (target, [moved, completed])):
        [(column, target_id)] = place.items()
        created, *events = await history(client, user_header, f"?{column}={target_id}")
        assert created["type"] == "created"
        assert events == [
            line(admin, type, before, after, record=record, **place)
            for type, before, after in expected
        ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("table", "values", "changes"),
    [
        ("pipelines", {"name": "Nova", "sort": 2, "is_pinned": False}, {"is_pinned": True}),
        (
            "pipeline_stages",
            {"name": "Nova", "color": "#ff0000", "sort": 2, "type": "open"},
            {"color": "#00ff00"},
        ),
        ("tags", {"name": "Nova", "color": "#ff0000"}, {"color": "#00ff00"}),
        ("loss_reasons", {"name": "Nova"}, {}),
    ],
)
async def test_configuration(
    client: AsyncClient,
    admin_header: dict,
    admin: dict,
    table: str,
    values: dict,
    changes: dict,
) -> None:
    pipeline = await create(client, admin_header, "/pipelines", name="Vendas")
    body = {"name": "Nova", "color": "#ff0000", "pipeline_id": pipeline["id"]}
    created = await create(client, admin_header, f"/{table}", **body)
    path = f"/{table}/{created['id']}"
    await edit(client, admin_header, path, name="Outra")
    for _ in range(2):  # a segunda vez não muda nada
        await edit(client, admin_header, path, name="Outra", **changes)
    assert (await client.delete(path, headers=admin_header)).status_code == 204

    record = {"table": table, "id": created["id"], "name": "Outra"}
    if table == "pipeline_stages":
        record["pipeline"] = named(pipeline)
    listed = await history(client, admin_header, "/company")
    before = {field: values[field] for field in changes}
    assert [
        row
        for row in listed
        if (row["payload"]["record"]["table"], row["payload"]["record"]["id"])
        == (table, created["id"])
    ] == [
        line(admin, "created", {}, values, record={**record, "name": "Nova"}),
        line(admin, "updated", {"name": "Nova"}, {"name": "Outra"}, record=record),
        *([line(admin, "updated", before, changes, record=record)] if changes else []),
        line(admin, "deleted", {**values, "name": "Outra", **changes}, {}, record=record),
    ]


@pytest.mark.asyncio
async def test_pipeline_is_recorded_with_its_stages(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    admin: dict,
    outside: SimpleNamespace,
) -> None:
    before = await history(client, admin_header, "/company")
    other_company = f"/company?company_id={outside.company_id}"
    untouched = await history(client, superadmin_header, other_company)
    pipeline = await create(client, admin_header, "/pipelines", name="Vendas")
    stages = await get_stages(client, admin_header, pipeline)
    deleted = await client.delete(f"/pipelines/{pipeline['id']}", headers=admin_header)
    assert deleted.status_code == 204

    records = [({"table": "pipelines", **named(pipeline)}, pipeline)]
    records += [
        ({"table": "pipeline_stages", **named(stage), "pipeline": named(pipeline)}, stage)
        for stage in stages
    ]
    # tudo, menos os ids: company_id e pipeline_id já estão na linha
    events = [
        (record, {field: value for field, value in row.items() if not field.endswith("id")})
        for record, row in records
    ]
    assert await history(client, admin_header, "/company") == [
        *before,
        *(line(admin, "created", {}, values, record=record) for record, values in events),
        *(line(admin, "deleted", values, {}, record=record) for record, values in events),
    ]
    assert await history(client, superadmin_header, other_company) == untouched


@pytest.mark.asyncio
async def test_user_events(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, admin: dict
) -> None:
    superadmin = (await client.get("/users/me", headers=superadmin_header)).json()
    superadmin["company_id"] = admin["company_id"]  # o evento é da empresa do usuário, não dele
    body = {"name": "Ana", "email": "ana@example.com", "password": "secret123"}
    ana = await create(client, admin_header, "/users", **body)
    path, common = f"/users/{ana['id']}", {"role": "user", "is_active": True}

    def record(user: dict) -> dict:
        return {"table": "users", **named(user)}

    events = [
        line(superadmin, "created", {}, {**common, "role": "admin"}, record=record(admin)),
        line(admin, "created", {}, common, record=record(ana)),  # sem `role` no pedido
    ]
    for changes, before, after in (
        # sem rastro de propósito, e o valor que já estava
        ({"name": "Bia"}, {}, {}),
        ({"email": "bia@example.com"}, {}, {}),
        ({"password": "nova12345"}, {}, {}),
        (common, {}, {}),
        ({"role": "admin"}, {"role": "user"}, {"role": "admin"}),
        ({"is_active": False}, {"is_active": True}, {"is_active": False}),
        # tudo num pedido só: o e-mail e o hash da senha não podem ir junto
        ({**body, **common}, {"role": "admin", "is_active": False}, common),
    ):
        ana = await edit(client, superadmin_header, path, **changes)
        if after:
            events.append(line(superadmin, "updated", before, after, record=record(ana)))
        assert await history(client, admin_header, "/company") == events, changes

    assert (await client.delete(path, headers=admin_header)).status_code == 204
    events.append(line(admin, "deleted", common, {}, record=record(ana)))
    assert await history(client, admin_header, "/company") == events


# a conta não é de empresa nenhuma, e o evento precisa de uma: sem o desvio, daria erro
@pytest.mark.asyncio
async def test_superadmin_account_leaves_no_event(
    client: AsyncClient, db: Session, superadmin_header: dict
) -> None:
    other = User(name="Bia", email="bia@example.com", password="secret123", role="admin")
    db.add(other)
    db.commit()
    path = f"/users/{other.id}"
    await edit(client, superadmin_header, path, is_active=False)
    assert (await client.delete(path, headers=superadmin_header)).status_code == 204
    assert db.query(History).count() == 0


@pytest.mark.asyncio
async def test_new_order_records_each_one_that_moved(
    client: AsyncClient, admin_header: dict, admin: dict
) -> None:
    async def moved(path: str, **body) -> list[dict]:
        before = await history(client, admin_header, "/company")
        put = await client.put(path, headers=admin_header, json=body)
        assert put.status_code == 204, path
        after = await history(client, admin_header, "/company")
        assert after[: len(before)] == before
        # os eventos de um pedido só não têm ordem certa entre si
        return sorted(after[len(before) :], key=lambda row: row["payload"]["record"]["id"])

    a, b, c = [await create(client, admin_header, "/pipelines", name=name) for name in "ABC"]
    assert await moved("/pipelines/order", pipeline_ids=[b["id"], a["id"], c["id"]]) == [
        line(admin, "updated", {"sort": 1}, {"sort": 2}, record={"table": "pipelines", **named(a)}),
        line(admin, "updated", {"sort": 2}, {"sort": 1}, record={"table": "pipelines", **named(b)}),
    ]

    stage = {"pipeline_id": a["id"], "name": "Contato", "color": "#ff0000"}
    contacted = await create(client, admin_header, "/pipeline_stages", **stage)
    new, *_ = await get_stages(client, admin_header, a)
    order = {"pipeline_id": a["id"], "stage_ids": [contacted["id"], new["id"]]}
    record = {"table": "pipeline_stages", "pipeline": named(a)}
    assert await moved("/pipeline_stages/order", **order) == [
        line(admin, "updated", {"sort": 1}, {"sort": 2}, record={**record, **named(new)}),
        line(admin, "updated", {"sort": 2}, {"sort": 1}, record={**record, **named(contacted)}),
    ]


@pytest.mark.asyncio
async def test_deleted_lead_and_contact_stay_in_the_company_list(
    client: AsyncClient, db: Session, admin_header: dict, admin: dict, own: SimpleNamespace
) -> None:
    await edit(client, admin_header, f"/leads/{own.lead_id}", price="1500")
    await create(client, admin_header, "/history", lead_id=own.lead_id, text="Oi")
    task = {"type": "call", "text": "Ligar", "due_at": "2026-12-31T15:00:00Z"}
    for target in ({"lead_id": own.lead_id}, {"contact_id": own.contact_id}):
        body = {**task, **target, "responsible_user_id": admin["id"]}
        await create(client, admin_header, "/tasks", **body)
    before = await history(client, admin_header, "/company")
    for path in (f"/leads/{own.lead_id}", f"/contacts/{own.contact_id}"):
        assert (await client.delete(path, headers=admin_header)).status_code == 204, path

    lead = {"table": "leads", "id": own.lead_id, "name": "Ana"}
    contact = {"table": "contacts", "id": own.contact_id, "name": "Ana"}
    after = await history(client, admin_header, "/company")
    assert after == [
        *before,
        line(admin, "deleted", {"name": "Ana", "price": "1500.00"}, {}, record=lead),
        line(admin, "deleted", {"name": "Ana"}, {}, record=contact),
    ]
    # a linha do tempo foi junto, e as tarefas saíram sem deixar evento
    assert db.query(History).count() == len(after)


@pytest.mark.asyncio
async def test_refused_request_leaves_no_event(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    admin: dict,
    user: dict,
    own: SimpleNamespace,
    outside: SimpleNamespace,
) -> None:
    _, cold = [
        await create(client, admin_header, "/tags", name=name, color="#ff0000")
        for name in ("Quente", "Frio")
    ]
    repeated = {"name": "Quente", "color": "#ff0000"}
    body = {"type": "call", "text": "Ligar", "due_at": "2026-12-31T15:00:00Z"}
    task, foreign = [
        f"/tasks/{(await create(client, superadmin_header, '/tasks', **body, **fields))['id']}"
        for fields in (
            {
                "company_id": admin["company_id"],
                "lead_id": own.lead_id,
                "responsible_user_id": user["id"],
            },
            {
                "company_id": outside.company_id,
                "lead_id": outside.lead_id,
                "responsible_user_id": outside.user_id,
            },
        )
    ]
    await edit(client, admin_header, f"/users/{user['id']}", is_active=False)
    postponed = {"due_at": "2027-01-01T15:00:00Z"}
    ana = {"name": "Ana", "email": "ana@example.com", "password": "secret123"}

    async def events() -> list[list[dict]]:
        return [
            await history(client, superadmin_header, query)
            for query in (
                f"/company?company_id={admin['company_id']}",
                f"/company?company_id={outside.company_id}",
                f"?lead_id={own.lead_id}",
                f"?lead_id={outside.lead_id}",
            )
        ]

    before = await events()
    for method, path, changes, status in (
        ("POST", "/tags", repeated, 409),
        ("PATCH", f"/tags/{cold['id']}", repeated, 409),
        ("DELETE", f"/pipelines/{own.pipeline_id}", None, 409),  # tem negócio nele
        ("PATCH", task, {**postponed, "responsible_user_id": user["id"]}, 400),
        ("PATCH", task, {**postponed, "lead_id": outside.lead_id}, 404),
        ("PATCH", foreign, postponed, 404),
        ("DELETE", foreign, None, 404),
        ("POST", "/users", {**ana, "email": user["email"]}, 409),
        ("POST", "/users", {**ana, "role": "admin"}, 403),
        ("PATCH", f"/users/{user['id']}", {"role": "admin"}, 403),
        ("PATCH", f"/users/{outside.user_id}", {"is_active": False}, 404),
        ("DELETE", f"/users/{outside.user_id}", None, 404),
        ("DELETE", f"/users/{admin['id']}", None, 400),
        ("DELETE", f"/users/{user['id']}", None, 409),  # responde pela tarefa
    ):
        refused = await client.request(method, path, headers=admin_header, json=changes)
        assert refused.status_code == status, (method, path, changes)
        assert await events() == before, (method, path, changes)


@pytest.mark.asyncio
async def test_change_made_by_a_script(
    client: AsyncClient, db: Session, admin_header: dict, admin: dict
) -> None:
    tag = Tag(company_id=admin["company_id"], name="Quente", color="#ff0000")
    db.add(tag)
    db.commit()
    _, event = await history(client, admin_header, "/company")  # o primeiro é o admin criado
    assert (event["author_id"], event["author_name"]) == (None, None)

    # a sessão padrão esquece os valores no commit: o evento diria que o antigo já era o novo
    db.expire(tag)
    tag.name = "Frio"
    with pytest.raises(ValueError, match="not enough values"):
        db.commit()


@pytest.mark.asyncio
async def test_comments(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    user: dict,
    own: SimpleNamespace,
) -> None:
    for target in ({"lead_id": own.lead_id}, {"contact_id": own.contact_id}):
        [(column, target_id)] = target.items()
        url = f"/history?{column}={target_id}"
        before = (await client.get(url, headers=user_header)).json()
        comment = await create(client, user_header, "/history", **target, text=" Ligou ")
        assert comment == {
            "id": comment["id"],
            "company_id": user["company_id"],
            "lead_id": None,
            "contact_id": None,
            **target,
            "author_id": user["id"],
            "author_name": "user",
            "type": "comment",
            "payload": {"text": "Ligou"},
            "created_at": comment["created_at"],
        }
        assert (await client.get(url, headers=user_header)).json() == [comment, *before]

        # nem quem escreveu nem o admin: só o superadmin corrige
        path = f"/history/{comment['id']}"
        for headers in (user_header, admin_header):
            for method in ("PATCH", "DELETE"):
                refused = await client.request(method, path, headers=headers, json={"text": "x"})
                assert refused.status_code == 403, method

        changed = await edit(client, superadmin_header, path, text="Não ligou")
        assert changed == {**comment, "payload": {"text": "Não ligou"}}
        for empty in ({}, {"text": None}):
            assert await edit(client, superadmin_header, path, **empty) == changed, empty
        assert (await client.get(url, headers=user_header)).json() == [changed, *before]

        assert (await client.delete(path, headers=superadmin_header)).status_code == 204
        assert (await client.get(url, headers=user_header)).json() == before
        for method in ("PATCH", "DELETE"):
            gone = await client.request(method, path, headers=superadmin_header, json={})
            assert (gone.status_code, gone.json()) == (404, NOT_FOUND), method


@pytest.mark.asyncio
async def test_blank_lead_or_contact_is_the_same_as_null(
    client: AsyncClient, user_header: dict, own: SimpleNamespace
) -> None:
    for blank in ("", "   "):
        for target, other in (("lead_id", "contact_id"), ("contact_id", "lead_id")):
            body = {target: getattr(own, target), "text": "Oi"}
            plain, comment = [
                await create(client, user_header, "/history", **body, **{other: empty})
                for empty in (None, blank)
            ]
            new = {"id": comment["id"], "created_at": comment["created_at"]}
            assert comment == {**plain, **new}, (target, blank)
        nobody = {"lead_id": blank, "contact_id": blank, "text": "Oi"}
        refused = await client.post("/history", headers=user_header, json=nobody)
        assert refused.status_code == 422, blank
        assert "Informe lead_id ou contact_id, só um dos dois" in refused.text


@pytest.mark.asyncio
async def test_automatic_event_never_changes(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, own: SimpleNamespace
) -> None:
    for url in (f"/history?lead_id={own.lead_id}", "/history/company"):
        before = (await client.get(url, headers=admin_header)).json()
        path = f"/history/{before[0]['id']}"
        for method in ("PATCH", "DELETE"):
            refused = await client.request(
                method, path, headers=superadmin_header, json={"text": "x"}
            )
            assert refused.status_code == 400, method
            assert refused.json() == {"detail": "Só comentário pode ser editado ou excluído"}
        assert (await client.get(url, headers=admin_header)).json() == before


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["lead_id", "contact_id", None])
async def test_cursor_does_not_repeat_or_skip_when_a_new_one_arrives(
    client: AsyncClient,
    db: Session,
    admin_header: dict,
    admin: dict,
    own: SimpleNamespace,
    target: str | None,
) -> None:
    url = f"/history?{target}={getattr(own, target)}&" if target else "/history/company?"
    fields = {target: getattr(own, target), "type": "comment"} if target else {"type": "updated"}

    def add(count: int) -> None:
        rows = (History(company_id=admin["company_id"], payload={}, **fields) for _ in range(count))
        db.add_all(rows)
        db.commit()

    async def ids(query: str) -> list[int]:
        listed = await client.get(url + query, headers=admin_header)
        return [row["id"] for row in listed.json()]

    add(60)
    every = await ids("limit=200")
    assert len(every) > 60
    assert every == sorted(every, reverse=True)
    first = await ids("")
    assert first == every[:50]
    add(1)
    assert await ids(f"before_id={first[-1]}") == every[50:]
    assert await ids(f"before_id={first[-1]}&limit=3") == every[50:53]
    assert await ids(f"before_id={every[-1]}") == []

    for query in ("limit=0", "limit=201", "limit=abc", "before_id=abc"):
        refused = await client.get(url + query, headers=admin_header)
        assert refused.status_code == 422, query


@pytest.mark.asyncio
async def test_validation(
    client: AsyncClient, superadmin_header: dict, user_header: dict, own: SimpleNamespace
) -> None:
    lead, contact = {"lead_id": own.lead_id}, {"contact_id": own.contact_id}
    for body in (
        {"text": "Oi"},
        {"text": "Oi", **lead, **contact},
        {**lead},
        {**lead, "text": None},
        {**lead, "text": "   "},
        {**lead, "text": "a" * 5001},
    ):
        refused = await client.post("/history", headers=user_header, json=body)
        assert refused.status_code == 422, body
    longest = await create(client, user_header, "/history", **lead, text="a" * 5000)
    for changed in ("   ", "a" * 5001):
        refused = await client.patch(
            f"/history/{longest['id']}", headers=superadmin_header, json={"text": changed}
        )
        assert refused.status_code == 422, changed
    for params in (
        {},
        {**lead, **contact},
        {"lead_id": "x"},
        {**lead, "contact_id": ""},  # na URL, vazio não conta como ausente
    ):
        refused = await client.get("/history", headers=user_header, params=params)
        assert refused.status_code == 422, params


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    test_company: dict,
    other_company: dict,
    own: SimpleNamespace,
    outside: SimpleNamespace,
) -> None:
    for wrong in (outside, SimpleNamespace(lead_id=999, contact_id=999)):
        for target in ({"lead_id": wrong.lead_id}, {"contact_id": wrong.contact_id}):
            for headers in (user_header, admin_header):
                read = await client.get("/history", headers=headers, params=target)
                body = {**target, "text": "Oi"}
                wrote = await client.post("/history", headers=headers, json=body)
                for refused in (read, wrote):
                    assert (refused.status_code, refused.json()) == (404, NOT_FOUND), target

    # a lista da empresa: só o admin dela, ou o superadmin dizendo de qual
    refused = await client.get("/history/company", headers=user_header)
    assert (refused.status_code, refused.json()) == (403, {"detail": "Sem permissão"})
    for company_id in (other_company["id"], 999):
        params = {"company_id": company_id}
        refused = await client.get("/history/company", headers=admin_header, params=params)
        assert (refused.status_code, refused.json()) == (404, NOT_FOUND), company_id
    refused = await client.get("/history/company", headers=superadmin_header)
    assert (refused.status_code, refused.json()) == (400, {"detail": "Informe company_id"})
    ours, theirs = [
        await history(client, superadmin_header, f"/company?company_id={company['id']}")
        for company in (test_company, other_company)
    ]
    assert await history(client, admin_header, "/company") == ours
    assert {row["company_id"] for row in ours} == {test_company["id"]}
    assert {row["company_id"] for row in theirs} == {other_company["id"]}

    # GET /users não mostra o superadmin à empresa, mas o nome dele vem na linha
    for target in ({"lead_id": own.lead_id}, {"lead_id": outside.lead_id}):
        comment = await create(client, superadmin_header, "/history", **target, text="Oi")
        assert comment["author_name"] == "superadmin"
    comments = await history(client, user_header, f"?lead_id={own.lead_id}&limit=1")
    assert [row["author_name"] for row in comments] == ["superadmin"]


@pytest.mark.asyncio
async def test_author_and_company_with_history_are_not_deleted(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    user: dict,
    other_company: dict,
    own: SimpleNamespace,
) -> None:
    await create(client, user_header, "/history", lead_id=own.lead_id, text="Oi")
    refused = await client.delete(f"/users/{user['id']}", headers=admin_header)
    assert refused.status_code == 409
    assert refused.json() == {"detail": "Usuário em uso, desative em vez de excluir"}
    await edit(client, admin_header, f"/users/{user['id']}", is_active=False)

    # a tag saiu, e só o histórico dela segura a empresa
    body = {"company_id": other_company["id"], "name": "Quente", "color": "#ff0000"}
    tag = await create(client, superadmin_header, "/tags", **body)
    for path, status in ((f"/tags/{tag['id']}", 204), (f"/companies/{other_company['id']}", 409)):
        deleted = await client.delete(path, headers=superadmin_header)
        assert deleted.status_code == status, path
    assert deleted.json() == {
        "detail": "Empresa com usuário, registro ou histórico não pode ser excluída"
    }


# a API recusa antes; o CHECK protege de quem grava por fora dela
@pytest.mark.asyncio
async def test_database_refuses_event_without_the_right_target(
    client: AsyncClient, db: Session, user_header: dict, own: SimpleNamespace
) -> None:
    await create(client, user_header, "/history", lead_id=own.lead_id, text="Oi")
    for change in ("lead_id = NULL", f"contact_id = {own.contact_id}"):
        with pytest.raises(IntegrityError, match="ck_history_target"):
            db.execute(text(f"UPDATE history SET {change} WHERE type = 'comment'"))
        db.rollback()


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient) -> None:
    for method, url in (
        ("GET", "/history?lead_id=1"),
        ("GET", "/history/company"),
        ("POST", "/history"),
        ("PATCH", "/history/1"),
        ("DELETE", "/history/1"),
    ):
        assert (await client.request(method, url, json={})).status_code == 401, (method, url)
