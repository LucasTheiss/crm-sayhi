from functools import partial
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import text, update
from sqlalchemy.orm import Session

from app.modules import Lead

PIPELINE = {"name": "Vendas", "is_pinned": False}


async def create(client: AsyncClient, headers: dict, path: str, **body) -> dict:
    created = await client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


async def create_pipeline(client: AsyncClient, headers: dict, **fields) -> dict:
    return await create(client, headers, "/pipelines", **{**PIPELINE, **fields})


async def listed_ids(client: AsyncClient, headers: dict) -> list[int]:
    return [row["id"] for row in (await client.get("/pipelines", headers=headers)).json()]


@pytest.mark.asyncio
async def test_crud(client: AsyncClient, admin_header: dict, test_company: dict) -> None:
    pipeline = await create_pipeline(client, admin_header)
    assert pipeline == {
        "id": pipeline["id"],
        "company_id": test_company["id"],
        **PIPELINE,
        "sort": 1,
    }
    path = f"/pipelines/{pipeline['id']}"

    assert (await client.get("/pipelines", headers=admin_header)).json() == [pipeline]
    assert (await client.get(path, headers=admin_header)).json() == pipeline

    for changes in ({"name": "Pós-venda", "is_pinned": None}, {"name": None, "is_pinned": True}):
        updated = await client.patch(path, headers=admin_header, json=changes)
        assert updated.status_code == 200, changes
        pipeline |= {k: v for k, v in changes.items() if v is not None}
        assert updated.json() == pipeline, changes

    assert (await client.delete(path, headers=admin_header)).status_code == 204
    assert (await client.get(path, headers=admin_header)).status_code == 404


@pytest.mark.asyncio
async def test_stages_are_created_and_deleted_with_the_pipeline(
    client: AsyncClient, admin_header: dict
) -> None:
    async def stages(pipeline: dict) -> list[dict]:
        path = f"/pipeline_stages?pipeline_id={pipeline['id']}"
        return (await client.get(path, headers=admin_header)).json()

    kept, deleted = [await create_pipeline(client, admin_header) for _ in range(2)]
    before = await stages(kept)
    assert [(s["name"], s["color"], s["type"]) for s in before] == [
        ("Novo", "#3b82f6", "open"),
        ("Ganho", "#16a34a", "won"),
        ("Perdido", "#dc2626", "lost"),
    ]

    gone = await stages(deleted)
    path = f"/pipelines/{deleted['id']}"
    assert (await client.delete(path, headers=admin_header)).status_code == 204
    for stage in gone:
        missing = await client.get(f"/pipeline_stages/{stage['id']}", headers=admin_header)
        assert missing.status_code == 404, stage
    assert await stages(kept) == before


@pytest.mark.asyncio
async def test_user_can_read_but_not_write(
    client: AsyncClient, admin_header: dict, user_header: dict
) -> None:
    pipeline = await create_pipeline(client, admin_header)
    path = f"/pipelines/{pipeline['id']}"

    assert (await client.get("/pipelines", headers=user_header)).json() == [pipeline]
    assert (await client.get(path, headers=user_header)).json() == pipeline
    for method, url, body in (
        ("POST", "/pipelines", PIPELINE),
        ("PUT", "/pipelines/order", {"pipeline_ids": [pipeline["id"]]}),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=user_header, json=body)
        assert response.status_code == 403, (method, url)


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, admin_header: dict) -> None:
    path = f"/pipelines/{(await create_pipeline(client, admin_header))['id']}"
    for changes in ({"name": ""}, {"name": "   "}, {"name": "x" * 101}, {"is_pinned": "talvez"}):
        created = await client.post(
            "/pipelines", headers=admin_header, json={**PIPELINE, **changes}
        )
        assert created.status_code == 422, changes
        updated = await client.patch(path, headers=admin_header, json=changes)
        assert updated.status_code == 422, changes


@pytest.mark.asyncio
async def test_order(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, test_company: dict
) -> None:
    a, b, c = [(await create_pipeline(client, admin_header))["id"] for _ in range(3)]
    assert await listed_ids(client, admin_header) == [a, b, c]

    moved = await client.put(
        "/pipelines/order", headers=admin_header, json={"pipeline_ids": [c, a, b]}
    )
    assert moved.status_code == 204
    assert await listed_ids(client, admin_header) == [c, a, b]

    # fixado vai para o topo; solto, volta para o lugar dele
    for is_pinned, expected in ((True, [b, c, a]), (False, [c, a, b])):
        await client.patch(f"/pipelines/{b}", headers=admin_header, json={"is_pinned": is_pinned})
        assert await listed_ids(client, admin_header) == expected, is_pinned

    # sem os dois primeiros, o novo ainda entra depois do que sobrou
    for gone in (c, a):
        await client.delete(f"/pipelines/{gone}", headers=admin_header)
    d = (await create_pipeline(client, admin_header))["id"]
    assert await listed_ids(client, admin_header) == [b, d]

    # o superadmin diz de qual empresa é a ordem
    body = {"pipeline_ids": [d, b]}
    refused = await client.put("/pipelines/order", headers=superadmin_header, json=body)
    assert refused.status_code == 400
    assert refused.json() == {"detail": "Informe company_id"}
    body["company_id"] = test_company["id"]
    moved = await client.put("/pipelines/order", headers=superadmin_header, json=body)
    assert moved.status_code == 204
    assert await listed_ids(client, admin_header) == [d, b]


@pytest.mark.asyncio
async def test_order_needs_every_pipeline_once(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    outside = await create_pipeline(client, superadmin_header, company_id=other_company["id"])
    a, b = [(await create_pipeline(client, admin_header))["id"] for _ in range(2)]
    for ids in ([], [b], [b, a, outside["id"]], [b, outside["id"]], [b, a, a], [b, b]):
        refused = await client.put(
            "/pipelines/order", headers=admin_header, json={"pipeline_ids": ids}
        )
        assert refused.status_code == 400, ids
        assert refused.json() == {"detail": "A lista mudou, recarregue a página e ordene de novo"}
    assert await listed_ids(client, admin_header) == [a, b]


# ids do funil, das etapas dele, com duas abertas, e de quem é responsável pelos leads
@pytest.fixture
async def sales(client: AsyncClient, admin_header: dict, user_header: dict) -> SimpleNamespace:
    pipeline_id = (await create_pipeline(client, admin_header))["id"]
    stage = {"pipeline_id": pipeline_id, "name": "Contato", "color": "#f59e0b"}
    await create(client, admin_header, "/pipeline_stages", **stage)
    listed = await client.get(f"/pipeline_stages?pipeline_id={pipeline_id}", headers=admin_header)
    new, contacted, won, lost = [row["id"] for row in listed.json()]
    admin, user = [
        (await client.get("/users/me", headers=headers)).json()["id"]
        for headers in (admin_header, user_header)
    ]
    return SimpleNamespace(
        id=pipeline_id,
        board=f"/pipelines/{pipeline_id}/board",
        new=new,
        contacted=contacted,
        won=won,
        lost=lost,
        admin=admin,
        user=user,
    )


async def create_lead(client: AsyncClient, headers: dict, sales: SimpleNamespace, **fields) -> int:
    body = {"name": "Site", "stage_id": sales.new, "responsible_user_id": sales.user, **fields}
    return (await create(client, headers, "/leads", **body))["id"]


@pytest.mark.asyncio
async def test_board_has_every_stage_with_its_totals_and_cards(
    client: AsyncClient, admin_header: dict, user_header: dict, sales: SimpleNamespace
) -> None:
    lead = partial(create_lead, client, user_header, sales)
    mine = {"responsible_user_id": sales.user}
    contact = await create(client, user_header, "/contacts", name="Ana", **mine)
    cold, hot = [
        await create(client, admin_header, "/tags", name=name, color="#ff0000")
        for name in ("frio", "quente")
    ]
    bare = await lead()
    full = await lead(name="Reforma da Ana", price="1500.5", contact_id=contact["id"])
    moved = await lead(responsible_user_id=sales.admin, stage_id=sales.contacted)
    outside = (await create_pipeline(client, admin_header))["id"]
    await create(client, user_header, "/leads", name="Fora", pipeline_id=outside, **mine)
    for tag in (hot, cold):
        await create(client, user_header, "/taggings", tag_id=tag["id"], lead_id=full)
    task = {"lead_id": full, "type": "call", "text": "Ligar", **mine}
    _, first, done = [
        await create(client, user_header, "/tasks", due_at=f"{day}T15:00:00Z", **task)
        for day in ("2027-01-02", "2026-12-31", "2026-12-01")
    ]
    await client.patch(f"/tasks/{done['id']}", headers=user_header, json={"is_completed": True})

    board = await client.get(sales.board, headers=user_header)
    assert board.status_code == 200, board.text
    blank = {"name": "Site", "price": None, "contact": None, "tags": [], "next_task": None}
    empty = {"lead_count": 0, "price_sum": "0.00", "leads": []}
    assert board.json() == [
        {
            "id": sales.new,
            "name": "Novo",
            "color": "#3b82f6",
            "type": "open",
            "lead_count": 2,
            "price_sum": "1500.50",
            "leads": [
                {
                    "id": full,
                    "name": "Reforma da Ana",
                    "price": "1500.50",
                    "contact": {"id": contact["id"], "name": "Ana"},
                    "responsible_user": {"id": sales.user, "name": "user"},
                    # na ordem em que foram postas, como em /taggings
                    "tags": [
                        {"id": hot["id"], "name": "quente", "color": "#ff0000"},
                        {"id": cold["id"], "name": "frio", "color": "#ff0000"},
                    ],
                    "next_task": {
                        "id": first["id"],
                        "type": "call",
                        "text": "Ligar",
                        "due_at": "2026-12-31T15:00:00Z",
                    },
                },
                {"id": bare, "responsible_user": {"id": sales.user, "name": "user"}, **blank},
            ],
        },
        {
            "id": sales.contacted,
            "name": "Contato",
            "color": "#f59e0b",
            "type": "open",
            "lead_count": 1,
            "price_sum": "0.00",
            "leads": [
                {"id": moved, "responsible_user": {"id": sales.admin, "name": "admin"}, **blank}
            ],
        },
        {"id": sales.won, "name": "Ganho", "color": "#16a34a", "type": "won", **empty},
        {"id": sales.lost, "name": "Perdido", "color": "#dc2626", "type": "lost", **empty},
    ]


@pytest.mark.asyncio
async def test_board_filters_change_the_totals(
    client: AsyncClient, admin_header: dict, user_header: dict, sales: SimpleNamespace
) -> None:
    lead = partial(create_lead, client, user_header, sales)
    tag_id = (await create(client, admin_header, "/tags", name="quente", color="#ff0000"))["id"]
    a = await lead(price="1")
    b = await lead(price="10", responsible_user_id=sales.admin)
    c = await lead(price="100", responsible_user_id=sales.admin, stage_id=sales.contacted)
    d = await lead(price="1000")
    for lead_id in (a, b, c):
        await create(client, user_header, "/taggings", tag_id=tag_id, lead_id=lead_id)

    none = ([], "0.00")
    for query, new, contacted in (
        ("", ([d, b, a], "1011.00"), ([c], "100.00")),
        (f"responsible_user_id={sales.user}", ([d, a], "1001.00"), none),
        (f"tag_id={tag_id}", ([b, a], "11.00"), ([c], "100.00")),
        (f"tag_id={tag_id}&responsible_user_id={sales.admin}", ([b], "10.00"), ([c], "100.00")),
        ("tag_id=999", none, none),
    ):
        board = await client.get(f"{sales.board}?{query}", headers=user_header)
        assert [
            ([card["id"] for card in stage["leads"]], stage["lead_count"], stage["price_sum"])
            for stage in board.json()
        ] == [(ids, len(ids), price_sum) for ids, price_sum in (new, contacted, none, none)], query


@pytest.mark.asyncio
async def test_board_shows_20_cards_and_goes_on_after_the_last_one(
    client: AsyncClient, db: Session, user_header: dict, sales: SimpleNamespace
) -> None:
    async def column(**cursor) -> list[int]:
        params = {"stage_id": sales.new, **cursor}
        listed = await client.get(sales.board, headers=user_header, params=params)
        [stage] = listed.json()
        # os totais são da coluna inteira, em qualquer ponto dela
        assert (stage["id"], stage["lead_count"], stage["price_sum"]) == (sales.new, 25, "25.00")
        return [card["id"] for card in stage["leads"]]

    ids = [await create_lead(client, user_header, sales, price="1") for _ in range(25)]
    # o mais velho vai para o topo: a página segue a ordem dos cards, não a dos ids
    await client.patch(f"/leads/{ids[0]}", headers=user_header, json={"after_lead_id": None})
    order = [ids[0], *reversed(ids[1:])]
    assert await column() == order[:20]
    assert await column(after_lead_id=order[19]) == order[20:]
    assert await column(after_lead_id=order[24]) == []

    # empatados, o mais novo vem primeiro, e a rolagem não pula nenhum
    db.execute(update(Lead).values(sort=1))
    db.commit()
    order = ids[::-1]
    assert await column() == order[:20]
    assert await column(after_lead_id=order[19]) == order[20:]


@pytest.mark.asyncio
async def test_board_refuses_what_is_not_in_the_column(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    other_company: dict,
    sales: SimpleNamespace,
) -> None:
    moved = await create_lead(client, user_header, sales, stage_id=sales.contacted)
    outside = (await create_pipeline(client, admin_header))["id"]
    listed = await client.get(f"/pipeline_stages?pipeline_id={outside}", headers=admin_header)
    other_stage = listed.json()[0]["id"]
    record = {"name": "Bia", "company_id": other_company["id"]}
    user = {**record, "email": "bia@example.com", "password": "secret123"}
    bia = await create(client, superadmin_header, "/users", **user)
    pipeline = await create_pipeline(client, superadmin_header, **record)
    record |= {"pipeline_id": pipeline["id"], "responsible_user_id": bia["id"]}
    foreign = (await create(client, superadmin_header, "/leads", **record))["id"]

    missing = {"detail": "Registro não encontrado"}
    changed = {"detail": "A etapa mudou, recarregue a página e tente de novo"}
    for query, status, answer in (
        (f"stage_id={other_stage}", 404, missing),
        ("stage_id=999", 404, missing),
        (f"stage_id={sales.new}&after_lead_id={foreign}", 404, missing),
        (f"stage_id={sales.new}&after_lead_id=999", 404, missing),
        (f"stage_id={sales.new}&after_lead_id={moved}", 400, changed),
    ):
        for headers in (user_header, superadmin_header):
            refused = await client.get(f"{sales.board}?{query}", headers=headers)
            assert (refused.status_code, refused.json()) == (status, answer), query
    for query in (f"after_lead_id={moved}", f"stage_id={sales.new}&after_lead_id="):
        refused = await client.get(f"{sales.board}?{query}", headers=user_header)
        assert refused.status_code == 422, query


@pytest.mark.asyncio
async def test_board_takes_the_same_queries_for_any_size(
    client: AsyncClient,
    queries: list[str],
    admin_header: dict,
    user_header: dict,
    sales: SimpleNamespace,
) -> None:
    async def count_queries() -> int:
        queries.clear()
        assert (await client.get(sales.board, headers=user_header)).status_code == 200
        return len(queries)

    empty = await count_queries()
    tag_id = (await create(client, admin_header, "/tags", name="quente", color="#ff0000"))["id"]
    record = {"name": "Ana", "responsible_user_id": sales.user}
    task = {"type": "call", "text": "Ligar", "due_at": "2026-12-31T15:00:00Z", **record}
    stage = {"name": "Contato", "color": "#f59e0b", "pipeline_id": sales.id}
    for _ in range(3):
        stage_id = (await create(client, admin_header, "/pipeline_stages", **stage))["id"]
        for _ in range(3):
            contact_id = (await create(client, user_header, "/contacts", **record))["id"]
            fields = {"stage_id": stage_id, "contact_id": contact_id}
            lead_id = await create_lead(client, user_header, sales, **fields)
            await create(client, user_header, "/taggings", tag_id=tag_id, lead_id=lead_id)
            await create(client, user_header, "/tasks", **task, lead_id=lead_id)
    assert await count_queries() == empty


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    # a ordem de uma empresa não conta os funis da outra
    outside = await create_pipeline(client, superadmin_header, company_id=other_company["id"])
    own = await create_pipeline(client, admin_header)
    assert (outside["sort"], own["sort"]) == (1, 1)
    path = f"/pipelines/{outside['id']}"

    assert (await client.get("/pipelines", headers=admin_header)).json() == [own]
    for method, url, body in (
        ("GET", f"/pipelines?company_id={other_company['id']}", None),
        ("POST", "/pipelines", {**PIPELINE, "company_id": other_company["id"]}),
        (
            "PUT",
            "/pipelines/order",
            {"company_id": other_company["id"], "pipeline_ids": [outside["id"]]},
        ),
        ("GET", path, None),
        ("GET", f"{path}/board", None),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=admin_header, json=body)
        assert response.status_code == 404, (method, url)

    without_company = await client.post("/pipelines", headers=superadmin_header, json=PIPELINE)
    assert without_company.status_code == 400


@pytest.mark.asyncio
async def test_company_deleted_by_another_request(
    client: AsyncClient,
    superadmin_header: dict,
    other_company: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commit = Session.commit

    def commit_with_rival(db: Session) -> None:
        # texto puro: a Session não fica sabendo, como se fosse outro pedido
        db.execute(text(f"DELETE FROM companies WHERE id = {other_company['id']}"))
        commit(db)

    monkeypatch.setattr(Session, "commit", commit_with_rival)
    body = {**PIPELINE, "company_id": other_company["id"]}
    refused = await client.post("/pipelines", headers=superadmin_header, json=body)
    assert refused.status_code == 409, refused.text


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient) -> None:
    for method, url in (
        ("GET", "/pipelines"),
        ("POST", "/pipelines"),
        ("PUT", "/pipelines/order"),
        ("GET", "/pipelines/1"),
        ("GET", "/pipelines/1/board"),
        ("PATCH", "/pipelines/1"),
        ("DELETE", "/pipelines/1"),
    ):
        response = await client.request(method, url, json=PIPELINE)
        assert response.status_code == 401, (method, url)
