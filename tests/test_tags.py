import pytest
from httpx import AsyncClient

TAG = {"name": "Quente", "color": "#ff0000"}


async def create_tag(client: AsyncClient, headers: dict, **fields) -> dict:
    created = await client.post("/tags", headers=headers, json={**TAG, **fields})
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_crud(client: AsyncClient, admin_header: dict, test_company: dict) -> None:
    tag = await create_tag(client, admin_header)
    assert tag == {"id": tag["id"], "company_id": test_company["id"], **TAG}
    path = f"/tags/{tag['id']}"

    assert (await client.get("/tags", headers=admin_header)).json() == [tag]
    assert (await client.get(path, headers=admin_header)).json() == tag

    updated = await client.patch(path, headers=admin_header, json={"name": "Frio", "color": None})
    assert updated.status_code == 200
    assert updated.json() == {**tag, "name": "Frio"}

    assert (await client.delete(path, headers=admin_header)).status_code == 204
    assert (await client.get(path, headers=admin_header)).status_code == 404


@pytest.mark.asyncio
async def test_user_can_read_but_not_write(
    client: AsyncClient, admin_header: dict, user_header: dict
) -> None:
    tag = await create_tag(client, admin_header)
    path = f"/tags/{tag['id']}"

    assert (await client.get("/tags", headers=user_header)).json() == [tag]
    assert (await client.get(path, headers=user_header)).json() == tag
    assert (await client.post("/tags", headers=user_header, json=TAG)).status_code == 403
    assert (await client.patch(path, headers=user_header, json={"name": "x"})).status_code == 403
    assert (await client.delete(path, headers=user_header)).status_code == 403


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, admin_header: dict) -> None:
    path = f"/tags/{(await create_tag(client, admin_header))['id']}"
    for changes in ({"name": ""}, {"name": "   "}, {"name": "x" * 101}, {"color": "vermelho"}):
        created = await client.post("/tags", headers=admin_header, json={**TAG, **changes})
        assert created.status_code == 422, changes
        updated = await client.patch(path, headers=admin_header, json=changes)
        assert updated.status_code == 422, changes


@pytest.mark.asyncio
async def test_name_is_unique_within_company(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    tag = await create_tag(client, admin_header)
    other = await create_tag(client, admin_header, name="Frio")
    for body in (TAG, {**TAG, "name": "QUENTE"}):
        created = await client.post("/tags", headers=admin_header, json=body)
        assert created.status_code == 409, body
        renamed = await client.patch(f"/tags/{other['id']}", headers=admin_header, json=body)
        assert renamed.status_code == 409, body

    # mudar só a maiúscula do próprio nome não é duplicado
    path = f"/tags/{tag['id']}"
    renamed = await client.patch(path, headers=admin_header, json={"name": "QUENTE"})
    assert renamed.json() == {**tag, "name": "QUENTE"}
    await create_tag(client, superadmin_header, company_id=other_company["id"])


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    own = await create_tag(client, admin_header)
    outside = await create_tag(client, superadmin_header, company_id=other_company["id"])
    path = f"/tags/{outside['id']}"

    assert (await client.get("/tags", headers=admin_header)).json() == [own]
    for method, url, body in (
        ("GET", f"/tags?company_id={other_company['id']}", None),
        ("POST", "/tags", {**TAG, "company_id": other_company["id"]}),
        ("GET", path, None),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=admin_header, json=body)
        assert response.status_code == 404, (method, url)

    for company, status in (({}, 400), ({"company_id": 999}, 404)):
        refused = await client.post("/tags", headers=superadmin_header, json={**TAG, **company})
        assert refused.status_code == status, company


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient) -> None:
    for method, url in (
        ("GET", "/tags"),
        ("POST", "/tags"),
        ("GET", "/tags/1"),
        ("PATCH", "/tags/1"),
        ("DELETE", "/tags/1"),
    ):
        assert (await client.request(method, url, json=TAG)).status_code == 401, (method, url)
