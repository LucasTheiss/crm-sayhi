import pytest
from httpx import AsyncClient

TAG = {"name": "Quente", "color": "#ff0000"}


async def create_tag(client: AsyncClient, headers: dict, **fields) -> dict:
    created = await client.post("/tags", headers=headers, json={**TAG, **fields})
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_crud(client: AsyncClient, user_header: dict, test_company: dict) -> None:
    tag = await create_tag(client, user_header)
    assert tag == {"id": tag["id"], "company_id": test_company["id"], **TAG}
    path = f"/tags/{tag['id']}"

    assert (await client.get("/tags", headers=user_header)).json() == [tag]
    assert (await client.get(path, headers=user_header)).json() == tag

    updated = await client.patch(path, headers=user_header, json={"name": "Frio", "color": None})
    assert updated.status_code == 200
    assert updated.json() == {**tag, "name": "Frio"}

    assert (await client.delete(path, headers=user_header)).status_code == 204
    assert (await client.get(path, headers=user_header)).status_code == 404


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, user_header: dict) -> None:
    path = f"/tags/{(await create_tag(client, user_header))['id']}"
    for changes in ({"name": ""}, {"name": "   "}, {"name": "x" * 101}, {"color": "vermelho"}):
        created = await client.post("/tags", headers=user_header, json={**TAG, **changes})
        assert created.status_code == 422, changes
        updated = await client.patch(path, headers=user_header, json=changes)
        assert updated.status_code == 422, changes


@pytest.mark.asyncio
async def test_name_is_unique_within_company(
    client: AsyncClient, superadmin_header: dict, user_header: dict, other_company: dict
) -> None:
    await create_tag(client, user_header)
    assert (await client.post("/tags", headers=user_header, json=TAG)).status_code == 409
    path = f"/tags/{(await create_tag(client, user_header, name='Frio'))['id']}"
    renamed = await client.patch(path, headers=user_header, json={"name": TAG["name"]})
    assert renamed.status_code == 409
    await create_tag(client, superadmin_header, company_id=other_company["id"])


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient, superadmin_header: dict, user_header: dict, other_company: dict
) -> None:
    own = await create_tag(client, user_header)
    outside = await create_tag(client, superadmin_header, company_id=other_company["id"])
    path = f"/tags/{outside['id']}"

    assert (await client.get("/tags", headers=user_header)).json() == [own]
    for method, url, body in (
        ("GET", f"/tags?company_id={other_company['id']}", None),
        ("POST", "/tags", {**TAG, "company_id": other_company["id"]}),
        ("GET", path, None),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=user_header, json=body)
        assert response.status_code == 404, (method, url)

    without_company = await client.post("/tags", headers=superadmin_header, json=TAG)
    assert without_company.status_code == 400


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
