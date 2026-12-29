import pytest
from httpx import AsyncClient

REASON = {"name": "Preço alto"}


async def create_reason(client: AsyncClient, headers: dict, **fields) -> dict:
    created = await client.post("/loss_reasons", headers=headers, json={**REASON, **fields})
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_crud(client: AsyncClient, admin_header: dict, test_company: dict) -> None:
    reason = await create_reason(client, admin_header)
    assert reason == {"id": reason["id"], "company_id": test_company["id"], **REASON}
    path = f"/loss_reasons/{reason['id']}"

    assert (await client.get("/loss_reasons", headers=admin_header)).json() == [reason]
    assert (await client.get(path, headers=admin_header)).json() == reason

    updated = await client.patch(path, headers=admin_header, json={"name": "Concorrente"})
    assert updated.status_code == 200
    assert updated.json() == {**reason, "name": "Concorrente"}

    assert (await client.delete(path, headers=admin_header)).status_code == 204
    assert (await client.get(path, headers=admin_header)).status_code == 404


@pytest.mark.asyncio
async def test_user_can_read_but_not_write(
    client: AsyncClient, admin_header: dict, user_header: dict
) -> None:
    reason = await create_reason(client, admin_header)
    path = f"/loss_reasons/{reason['id']}"

    assert (await client.get("/loss_reasons", headers=user_header)).json() == [reason]
    assert (await client.get(path, headers=user_header)).json() == reason
    assert (await client.post("/loss_reasons", headers=user_header, json=REASON)).status_code == 403
    assert (await client.patch(path, headers=user_header, json={"name": "x"})).status_code == 403
    assert (await client.delete(path, headers=user_header)).status_code == 403


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, admin_header: dict) -> None:
    path = f"/loss_reasons/{(await create_reason(client, admin_header))['id']}"
    for changes in ({"name": ""}, {"name": "   "}, {"name": "x" * 101}):
        created = await client.post(
            "/loss_reasons", headers=admin_header, json={**REASON, **changes}
        )
        assert created.status_code == 422, changes
        updated = await client.patch(path, headers=admin_header, json=changes)
        assert updated.status_code == 422, changes


@pytest.mark.asyncio
async def test_name_is_unique_within_company(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    # sem acento, que é provado em test_postgres.py: o lower do SQLite só conhece ASCII
    reason = await create_reason(client, admin_header, name="Prazo")
    other = await create_reason(client, admin_header)
    for body in ({"name": "Prazo"}, {"name": "PRAZO"}):
        created = await client.post("/loss_reasons", headers=admin_header, json=body)
        assert created.status_code == 409, body
        path = f"/loss_reasons/{other['id']}"
        renamed = await client.patch(path, headers=admin_header, json=body)
        assert renamed.status_code == 409, body

    # mudar só a maiúscula do próprio nome não é duplicado
    path = f"/loss_reasons/{reason['id']}"
    renamed = await client.patch(path, headers=admin_header, json={"name": "PRAZO"})
    assert renamed.json() == {**reason, "name": "PRAZO"}
    await create_reason(client, superadmin_header, name="Prazo", company_id=other_company["id"])


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    own = await create_reason(client, admin_header)
    outside = await create_reason(client, superadmin_header, company_id=other_company["id"])
    path = f"/loss_reasons/{outside['id']}"

    assert (await client.get("/loss_reasons", headers=admin_header)).json() == [own]
    for method, url, body in (
        ("GET", f"/loss_reasons?company_id={other_company['id']}", None),
        ("POST", "/loss_reasons", {**REASON, "company_id": other_company["id"]}),
        ("GET", path, None),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=admin_header, json=body)
        assert response.status_code == 404, (method, url)

    without_company = await client.post("/loss_reasons", headers=superadmin_header, json=REASON)
    assert without_company.status_code == 400


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient) -> None:
    for method, url in (
        ("GET", "/loss_reasons"),
        ("POST", "/loss_reasons"),
        ("GET", "/loss_reasons/1"),
        ("PATCH", "/loss_reasons/1"),
        ("DELETE", "/loss_reasons/1"),
    ):
        response = await client.request(method, url, json=REASON)
        assert response.status_code == 401, (method, url)
