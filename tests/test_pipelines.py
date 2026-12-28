import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.orm import Session

PIPELINE = {"name": "Vendas", "is_pinned": False}


async def create_pipeline(client: AsyncClient, headers: dict, **fields) -> dict:
    created = await client.post("/pipelines", headers=headers, json={**PIPELINE, **fields})
    assert created.status_code == 201, created.text
    return created.json()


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
        ("PATCH", "/pipelines/1"),
        ("DELETE", "/pipelines/1"),
    ):
        response = await client.request(method, url, json=PIPELINE)
        assert response.status_code == 401, (method, url)
