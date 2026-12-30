import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.orm import Session

STAGE = {"name": "Contato", "color": "#f59e0b"}


async def create_pipeline(client: AsyncClient, headers: dict, **fields) -> int:
    created = await client.post("/pipelines", headers=headers, json={"name": "Vendas", **fields})
    assert created.status_code == 201, created.text
    return created.json()["id"]


async def create_stage(client: AsyncClient, headers: dict, pipeline_id: int, **fields) -> dict:
    body = {**STAGE, "pipeline_id": pipeline_id, **fields}
    created = await client.post("/pipeline_stages", headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


async def list_stages(client: AsyncClient, headers: dict, pipeline_id: int) -> list[dict]:
    path = f"/pipeline_stages?pipeline_id={pipeline_id}"
    return (await client.get(path, headers=headers)).json()


@pytest.fixture
async def pipeline_id(client: AsyncClient, admin_header: dict) -> int:
    return await create_pipeline(client, admin_header)


@pytest.mark.asyncio
async def test_crud(client: AsyncClient, admin_header: dict, pipeline_id: int) -> None:
    # a posição é contada no próprio funil: outro com mais etapas não muda a conta
    await create_stage(client, admin_header, await create_pipeline(client, admin_header))
    new, won, lost = await list_stages(client, admin_header, pipeline_id)
    stage = await create_stage(client, admin_header, pipeline_id)
    assert stage == {
        "id": stage["id"],
        "pipeline_id": pipeline_id,
        **STAGE,
        "sort": 2,
        "type": "open",
    }
    path = f"/pipeline_stages/{stage['id']}"

    # nasce no fim das abertas, antes de ganho e perdido
    assert await list_stages(client, admin_header, pipeline_id) == [new, stage, won, lost]
    assert (await client.get(path, headers=admin_header)).json() == stage

    updated = await client.patch(path, headers=admin_header, json={"name": "Visita", "color": None})
    assert updated.status_code == 200
    assert updated.json() == {**stage, "name": "Visita"}

    assert (await client.delete(path, headers=admin_header)).status_code == 204
    assert (await client.get(path, headers=admin_header)).status_code == 404
    assert await list_stages(client, admin_header, pipeline_id) == [new, won, lost]


@pytest.mark.asyncio
async def test_list_is_of_one_pipeline_and_paginated(
    client: AsyncClient, admin_header: dict, pipeline_id: int
) -> None:
    await create_pipeline(client, admin_header)
    stages = await list_stages(client, admin_header, pipeline_id)
    assert [s["pipeline_id"] for s in stages] == [pipeline_id] * 3
    page = await client.get(
        f"/pipeline_stages?pipeline_id={pipeline_id}&limit=1&offset=1", headers=admin_header
    )
    assert page.json() == stages[1:2]
    assert (await client.get("/pipeline_stages", headers=admin_header)).status_code == 422


@pytest.mark.asyncio
async def test_type_sort_and_pipeline_do_not_change(
    client: AsyncClient, admin_header: dict, pipeline_id: int
) -> None:
    fixed = {"type": "won", "sort": 0, "pipeline_id": await create_pipeline(client, admin_header)}
    stage = await create_stage(client, admin_header, pipeline_id, type="won", sort=0)
    assert (stage["type"], stage["sort"]) == ("open", 2)
    # ganho e perdido também mudam de nome e de cor
    for before in await list_stages(client, admin_header, pipeline_id):
        updated = await client.patch(
            f"/pipeline_stages/{before['id']}", headers=admin_header, json={**STAGE, **fixed}
        )
        assert updated.status_code == 200, before
        assert updated.json() == {**before, **STAGE}


@pytest.mark.asyncio
async def test_user_can_read_but_not_write(
    client: AsyncClient, admin_header: dict, user_header: dict, pipeline_id: int
) -> None:
    stages = await list_stages(client, admin_header, pipeline_id)
    stage = stages[0]
    path = f"/pipeline_stages/{stage['id']}"

    assert await list_stages(client, user_header, pipeline_id) == stages
    assert (await client.get(path, headers=user_header)).json() == stage
    for method, url, body in (
        ("POST", "/pipeline_stages", {**STAGE, "pipeline_id": pipeline_id}),
        (
            "PUT",
            "/pipeline_stages/order",
            {"pipeline_id": pipeline_id, "stage_ids": [stage["id"]]},
        ),
        ("PATCH", path, STAGE),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=user_header, json=body)
        assert response.status_code == 403, (method, url)


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, admin_header: dict, pipeline_id: int) -> None:
    path = f"/pipeline_stages/{(await create_stage(client, admin_header, pipeline_id))['id']}"
    for changes in ({"name": ""}, {"name": "   "}, {"name": "x" * 101}, {"color": "vermelho"}):
        created = await client.post(
            "/pipeline_stages",
            headers=admin_header,
            json={**STAGE, "pipeline_id": pipeline_id, **changes},
        )
        assert created.status_code == 422, changes
        updated = await client.patch(path, headers=admin_header, json=changes)
        assert updated.status_code == 422, changes


@pytest.mark.asyncio
async def test_order(client: AsyncClient, admin_header: dict, pipeline_id: int) -> None:
    async def put(ids: list[int]) -> int:
        body = {"pipeline_id": pipeline_id, "stage_ids": ids}
        return (
            await client.put("/pipeline_stages/order", headers=admin_header, json=body)
        ).status_code

    async def listed() -> list[int]:
        return [s["id"] for s in await list_stages(client, admin_header, pipeline_id)]

    a, won, lost = await listed()
    b, c = [(await create_stage(client, admin_header, pipeline_id))["id"] for _ in range(2)]
    assert await put([c, a, b]) == 204
    assert await listed() == [c, a, b, won, lost]

    # os outros erros de lista são de `reorder`, já testado em test_pipelines.py
    other = await create_pipeline(client, admin_header)
    outside = (await list_stages(client, admin_header, other))[0]["id"]
    for extra in (won, lost, outside):
        assert await put([a, b, c, extra]) == 400, extra
    assert await listed() == [c, a, b, won, lost]


@pytest.mark.asyncio
async def test_pipeline_keeps_one_open_one_won_and_one_lost(
    client: AsyncClient, admin_header: dict, pipeline_id: int
) -> None:
    async def delete(stage: dict) -> int:
        path = f"/pipeline_stages/{stage['id']}"
        return (await client.delete(path, headers=admin_header)).status_code

    # a etapa aberta de outro funil não conta
    await create_pipeline(client, admin_header)
    new, won, lost = await list_stages(client, admin_header, pipeline_id)
    assert await delete(new) == 400

    # com outra aberta a primeira pode sair; ganho e perdido, nunca
    stage = await create_stage(client, admin_header, pipeline_id)
    assert [await delete(s) for s in (won, lost, new)] == [400, 400, 204]
    assert await list_stages(client, admin_header, pipeline_id) == [stage, won, lost]


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    outside = await create_pipeline(client, superadmin_header, company_id=other_company["id"])
    stage = await create_stage(client, superadmin_header, outside)
    path = f"/pipeline_stages/{stage['id']}"
    for method, url, body in (
        ("GET", f"/pipeline_stages?pipeline_id={outside}", None),
        ("POST", "/pipeline_stages", {**STAGE, "pipeline_id": outside}),
        ("PUT", "/pipeline_stages/order", {"pipeline_id": outside, "stage_ids": [stage["id"]]}),
        ("GET", path, None),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=admin_header, json=body)
        assert response.status_code == 404, (method, url)


@pytest.mark.asyncio
async def test_pipeline_deleted_by_another_request(
    client: AsyncClient, admin_header: dict, pipeline_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    commit = Session.commit

    def commit_with_rival(db: Session) -> None:
        # texto puro: a Session não fica sabendo, como se fosse outro pedido
        db.execute(text(f"DELETE FROM pipelines WHERE id = {pipeline_id}"))
        commit(db)

    monkeypatch.setattr(Session, "commit", commit_with_rival)
    body = {**STAGE, "pipeline_id": pipeline_id}
    refused = await client.post("/pipeline_stages", headers=admin_header, json=body)
    assert refused.status_code == 409, refused.text


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient) -> None:
    for method, url in (
        ("GET", "/pipeline_stages?pipeline_id=1"),
        ("POST", "/pipeline_stages"),
        ("PUT", "/pipeline_stages/order"),
        ("GET", "/pipeline_stages/1"),
        ("PATCH", "/pipeline_stages/1"),
        ("DELETE", "/pipeline_stages/1"),
    ):
        response = await client.request(method, url, json=STAGE)
        assert response.status_code == 401, (method, url)
