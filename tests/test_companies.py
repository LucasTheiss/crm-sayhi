import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_company(client: AsyncClient, superadmin_header: dict) -> None:
    created = await client.post(
        "/companies", headers=superadmin_header, json={"name": "Nova Empresa"}
    )
    assert created.status_code == 201
    body = created.json()
    assert set(body) == {"id", "name", "created_at"}
    assert body["name"] == "Nova Empresa"

    fetched = await client.get(f"/companies/{body['id']}", headers=superadmin_header)
    assert fetched.status_code == 200
    assert fetched.json() == body


@pytest.mark.asyncio
async def test_name_validation(
    client: AsyncClient, superadmin_header: dict, test_company: dict
) -> None:
    path = f"/companies/{test_company['id']}"

    for payload in ({"name": ""}, {"name": "   "}, {"name": "x" * 256}):
        created = await client.post("/companies", headers=superadmin_header, json=payload)
        assert created.status_code == 422, payload
        updated = await client.patch(path, headers=superadmin_header, json=payload)
        assert updated.status_code == 422, payload

    # sem nome: obrigatório ao criar, mantém o atual ao editar
    for payload in ({}, {"name": None}):
        created = await client.post("/companies", headers=superadmin_header, json=payload)
        assert created.status_code == 422, payload
        updated = await client.patch(path, headers=superadmin_header, json=payload)
        assert updated.status_code == 200, payload
        assert updated.json() == test_company

    longest = await client.post("/companies", headers=superadmin_header, json={"name": "x" * 255})
    assert longest.status_code == 201

    padded = await client.patch(path, headers=superadmin_header, json={"name": " Empresa "})
    assert padded.json() == test_company


@pytest.mark.asyncio
async def test_duplicate_name(
    client: AsyncClient, superadmin_header: dict, test_company: dict, other_company: dict
) -> None:
    for name in (test_company["name"], test_company["name"].upper()):
        created = await client.post("/companies", headers=superadmin_header, json={"name": name})
        updated = await client.patch(
            f"/companies/{other_company['id']}", headers=superadmin_header, json={"name": name}
        )
        for refused in (created, updated):
            assert refused.status_code == 409, name
            assert refused.json() == {"detail": "Já existe uma empresa com esse nome"}

    listed = await client.get("/companies", headers=superadmin_header)
    assert {c["name"] for c in listed.json()} == {test_company["name"], other_company["name"]}

    # mudar só a maiúscula do próprio nome não é duplicado
    renamed = await client.patch(
        f"/companies/{test_company['id']}", headers=superadmin_header, json={"name": "EMPRESA"}
    )
    assert renamed.json() == {**test_company, "name": "EMPRESA"}


@pytest.mark.asyncio
async def test_list_and_get_are_company_scoped(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    test_company: dict,
    other_company: dict,
) -> None:
    # superadmin vê todas as empresas e pode filtrar
    listed = await client.get("/companies", headers=superadmin_header)
    assert listed.status_code == 200
    assert {c["id"] for c in listed.json()} == {test_company["id"], other_company["id"]}

    for company in (test_company, other_company):
        fetched = await client.get(f"/companies/{company['id']}", headers=superadmin_header)
        assert fetched.json() == company
        filtered = await client.get(
            f"/companies?company_id={company['id']}", headers=superadmin_header
        )
        assert filtered.json() == [company]
    assert (await client.get("/companies/999", headers=superadmin_header)).status_code == 404

    # admin e user só veem a própria empresa
    for headers in (admin_header, user_header):
        listed = await client.get("/companies", headers=headers)
        assert listed.status_code == 200
        assert listed.json() == [test_company]
        filtered = await client.get(f"/companies?company_id={test_company['id']}", headers=headers)
        assert filtered.json() == [test_company]

        fetched = await client.get(f"/companies/{test_company['id']}", headers=headers)
        assert fetched.status_code == 200
        assert fetched.json() == test_company

        for outside in (other_company["id"], 999):
            for path in (f"/companies/{outside}", f"/companies?company_id={outside}"):
                assert (await client.get(path, headers=headers)).status_code == 404, path


@pytest.mark.asyncio
async def test_update_company(
    client: AsyncClient, superadmin_header: dict, test_company: dict
) -> None:
    path = f"/companies/{test_company['id']}"

    updated = await client.patch(path, headers=superadmin_header, json={"name": "Novo Nome"})
    assert updated.status_code == 200
    assert updated.json() == {**test_company, "name": "Novo Nome"}
    assert (await client.get(path, headers=superadmin_header)).json() == updated.json()

    unknown = await client.patch(
        "/companies/999", headers=superadmin_header, json={"name": "Novo Nome"}
    )
    assert unknown.status_code == 404


@pytest.mark.asyncio
async def test_delete_company(
    client: AsyncClient,
    superadmin_header: dict,
    user_header: dict,
    test_company: dict,
    other_company: dict,
) -> None:
    # user_header cria um usuário em test_company, que então não pode ser excluída
    in_use = await client.delete(f"/companies/{test_company['id']}", headers=superadmin_header)
    assert in_use.status_code == 409
    assert in_use.json() == {
        "detail": "Empresa com usuário, registro ou histórico não pode ser excluída"
    }
    assert (await client.get("/users/me", headers=user_header)).status_code == 200

    path = f"/companies/{other_company['id']}"
    assert (await client.delete(path, headers=superadmin_header)).status_code == 204
    assert (await client.get(path, headers=superadmin_header)).status_code == 404
    assert (await client.delete(path, headers=superadmin_header)).status_code == 404


@pytest.mark.asyncio
async def test_authorizations(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    test_company: dict,
) -> None:
    path = f"/companies/{test_company['id']}"
    reads = (("GET", "/companies"), ("GET", path))
    writes = (("POST", "/companies"), ("PATCH", path), ("DELETE", path))

    for method, url in reads + writes:
        response = await client.request(method, url, json={"name": "qualquer"})
        assert response.status_code == 401, (method, url)

    # criar, editar e excluir é só do superadmin, mesmo na própria empresa
    for headers in (admin_header, user_header):
        for method, url in writes:
            response = await client.request(method, url, headers=headers, json={"name": "qualquer"})
            assert response.status_code == 403, (method, url)

    listed = await client.get("/companies", headers=superadmin_header)
    assert listed.json() == [test_company]
