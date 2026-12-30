from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

NOT_FOUND = {"detail": "Registro não encontrado"}


async def create(client: AsyncClient, headers: dict, path: str, **body) -> dict:
    created = await client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


# ids de uma tag, um lead e um contato da mesma empresa
async def create_records(client: AsyncClient, headers: dict, **fields) -> SimpleNamespace:
    # um body só para todos: cada rota ignora o campo que não é dela
    body = {"name": "Ana", "color": "#ff0000", **fields}
    body["pipeline_id"] = (await create(client, headers, "/pipelines", **body))["id"]
    tag, lead, contact = [
        (await create(client, headers, path, **body))["id"]
        for path in ("/tags", "/leads", "/contacts")
    ]
    return SimpleNamespace(tag_id=tag, lead_id=lead, contact_id=contact)


@pytest.fixture
async def admin_id(client: AsyncClient, admin_header: dict) -> int:
    return (await client.get("/users/me", headers=admin_header)).json()["id"]


@pytest.fixture
async def own(client: AsyncClient, admin_header: dict, admin_id: int) -> SimpleNamespace:
    return await create_records(client, admin_header, responsible_user_id=admin_id)


@pytest.fixture
async def outside(
    client: AsyncClient, superadmin_header: dict, other_company: dict
) -> SimpleNamespace:
    company = {"company_id": other_company["id"]}
    user = {"name": "Bia", "email": "bia@example.com", "password": "secret123", **company}
    responsible = (await create(client, superadmin_header, "/users", **user))["id"]
    return await create_records(
        client, superadmin_header, responsible_user_id=responsible, **company
    )


@pytest.mark.asyncio
async def test_crud(client: AsyncClient, user_header: dict, own: SimpleNamespace) -> None:
    on_lead = {"tag_id": own.tag_id, "lead_id": own.lead_id, "contact_id": None}
    on_contact = {"tag_id": own.tag_id, "lead_id": None, "contact_id": own.contact_id}
    links = [await create(client, user_header, "/taggings", **on) for on in (on_lead, on_contact)]
    assert links == [{"id": links[0]["id"], **on_lead}, {"id": links[1]["id"], **on_contact}]

    for target, link in zip(("lead_id", "contact_id"), links, strict=True):
        url = f"/taggings?{target}={link[target]}"
        assert (await client.get(url, headers=user_header)).json() == [link]
        path = f"/taggings/{link['id']}"
        assert (await client.delete(path, headers=user_header)).status_code == 204
        assert (await client.get(url, headers=user_header)).json() == []
        assert (await client.delete(path, headers=user_header)).status_code == 404


@pytest.mark.asyncio
async def test_list_is_in_the_order_the_tags_were_put(
    client: AsyncClient, admin_header: dict, user_header: dict, own: SimpleNamespace
) -> None:
    hot, cold = [
        (await create(client, admin_header, "/tags", name=name, color="#ff0000"))["id"]
        for name in ("Quente", "Frio")
    ]
    tags = [cold, own.tag_id, hot]
    for tag_id in tags:
        await create(client, user_header, "/taggings", tag_id=tag_id, lead_id=own.lead_id)
    for page, expected in (("", tags), ("&limit=1&offset=1", tags[1:2]), ("&offset=3", [])):
        url = f"/taggings?lead_id={own.lead_id}{page}"
        listed = await client.get(url, headers=user_header)
        assert [row["tag_id"] for row in listed.json()] == expected, page


@pytest.mark.asyncio
async def test_same_tag_twice_is_refused(
    client: AsyncClient, admin_header: dict, user_header: dict, own: SimpleNamespace
) -> None:
    other = await create(client, admin_header, "/tags", name="Quente", color="#ff0000")
    for target in ("lead_id", "contact_id"):
        body = {"tag_id": own.tag_id, target: getattr(own, target)}
        await create(client, user_header, "/taggings", **body)
        repeated = await client.post("/taggings", headers=user_header, json=body)
        assert repeated.status_code == 409, target
        assert repeated.json() == {"detail": "Esse negócio ou contato já tem essa tag"}, target
        await create(client, user_header, "/taggings", **{**body, "tag_id": other["id"]})


@pytest.mark.asyncio
async def test_blank_lead_or_contact_is_the_same_as_null(
    client: AsyncClient, user_header: dict, own: SimpleNamespace
) -> None:
    for blank in ("", "   "):
        for target, other in (("lead_id", "contact_id"), ("contact_id", "lead_id")):
            on = {"tag_id": own.tag_id, target: getattr(own, target)}
            link = await create(client, user_header, "/taggings", **on, **{other: blank})
            assert link == {"id": link["id"], **on, other: None}, (target, blank)
            # na volta seguinte, a mesma tag entra de novo
            await client.delete(f"/taggings/{link['id']}", headers=user_header)
        nobody = {"tag_id": own.tag_id, "lead_id": blank, "contact_id": blank}
        refused = await client.post("/taggings", headers=user_header, json=nobody)
        assert refused.status_code == 422, blank
        assert "Informe lead_id ou contact_id, só um dos dois" in refused.text


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, user_header: dict, own: SimpleNamespace) -> None:
    lead, contact = {"lead_id": own.lead_id}, {"contact_id": own.contact_id}
    for body in (
        {"tag_id": own.tag_id},
        {"tag_id": own.tag_id, **lead, **contact},
        {**lead},
        {"tag_id": None, **lead},
        {"tag_id": "", **lead},
    ):
        refused = await client.post("/taggings", headers=user_header, json=body)
        assert refused.status_code == 422, body
    for params in (
        {},
        {**lead, **contact},
        {**lead, "limit": 201},
        {"lead_id": "x"},
        {**lead, "contact_id": ""},  # na URL, vazio não conta como ausente
    ):
        refused = await client.get("/taggings", headers=user_header, params=params)
        assert refused.status_code == 422, params


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient,
    superadmin_header: dict,
    user_header: dict,
    own: SimpleNamespace,
    outside: SimpleNamespace,
) -> None:
    body = {"tag_id": outside.tag_id, "lead_id": outside.lead_id}
    foreign = await create(client, superadmin_header, "/taggings", **body)
    missing = SimpleNamespace(tag_id=999, lead_id=999, contact_id=999)
    for wrong, wrong_id in ((outside, foreign["id"]), (missing, 999)):
        for method, url, payload in (
            ("GET", f"/taggings?lead_id={wrong.lead_id}", None),
            ("GET", f"/taggings?contact_id={wrong.contact_id}", None),
            ("POST", "/taggings", vars(wrong) | {"contact_id": None}),
            ("DELETE", f"/taggings/{wrong_id}", None),
        ):
            refused = await client.request(method, url, headers=user_header, json=payload)
            assert refused.status_code == 404, (method, url)
            assert refused.json() == NOT_FOUND, (method, url)

        # nem o superadmin, que alcança todas as empresas, põe tag de uma em registro de outra
        for headers in (user_header, superadmin_header):
            for mixed in (
                {"tag_id": wrong.tag_id, "lead_id": own.lead_id},
                {"tag_id": own.tag_id, "lead_id": wrong.lead_id},
                {"tag_id": own.tag_id, "contact_id": wrong.contact_id},
            ):
                refused = await client.post("/taggings", headers=headers, json=mixed)
                assert refused.status_code == 404, mixed
                assert refused.json() == NOT_FOUND, mixed

    url = f"/taggings?lead_id={outside.lead_id}"
    assert (await client.get(url, headers=superadmin_header)).json() == [foreign]


@pytest.mark.asyncio
@pytest.mark.parametrize("parent", ["tag", "lead", "contact"])
async def test_deleting_tag_lead_or_contact_takes_the_links(
    client: AsyncClient, admin_header: dict, admin_id: int, own: SimpleNamespace, parent: str
) -> None:
    other = await create_records(client, admin_header, name="Bia", responsible_user_id=admin_id)
    links = [
        await create(client, admin_header, "/taggings", tag_id=tag_id, **{target: target_id})
        for tag_id in (own.tag_id, other.tag_id)
        for target in ("lead_id", "contact_id")
        for target_id in (getattr(own, target), getattr(other, target))
    ]
    column = f"{parent}_id"
    gone = getattr(own, column)
    deleted = await client.delete(f"/{parent}s/{gone}", headers=admin_header)
    assert deleted.status_code == 204
    # os vínculos dos outros continuam lá
    for link in links:
        removed = await client.delete(f"/taggings/{link['id']}", headers=admin_header)
        assert removed.status_code == (404 if link[column] == gone else 204), link


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("rival", "target"),
    [
        ("DELETE FROM tags WHERE id = {tag_id}", "lead_id"),
        ("DELETE FROM leads WHERE id = {lead_id}", "lead_id"),
        ("DELETE FROM contacts WHERE id = {contact_id}", "contact_id"),
        ("INSERT INTO taggings (tag_id, lead_id) VALUES ({tag_id}, {lead_id})", "lead_id"),
        ("INSERT INTO taggings (tag_id, contact_id) VALUES ({tag_id}, {contact_id})", "contact_id"),
    ],
)
async def test_another_request_changes_the_records_first(
    client: AsyncClient,
    user_header: dict,
    own: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    rival: str,
    target: str,
) -> None:
    commit = Session.commit

    def commit_with_rival(db: Session) -> None:
        # texto puro: a Session não fica sabendo, como se fosse outro pedido
        assert db.execute(text(rival.format(**vars(own)))).rowcount == 1
        commit(db)

    monkeypatch.setattr(Session, "commit", commit_with_rival)
    body = {"tag_id": own.tag_id, target: getattr(own, target)}
    refused = await client.post("/taggings", headers=user_header, json=body)
    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "Não foi possível pôr ou tirar a tag, recarregue a página e tente de novo"
    }


# a API recusa antes; o CHECK protege de quem grava por fora dela
@pytest.mark.asyncio
async def test_database_refuses_tagging_without_one_target(
    client: AsyncClient, db: Session, user_header: dict, own: SimpleNamespace
) -> None:
    await create(client, user_header, "/taggings", tag_id=own.tag_id, lead_id=own.lead_id)
    for change in ("lead_id = NULL", f"contact_id = {own.contact_id}"):
        with pytest.raises(IntegrityError, match="ck_taggings_target"):
            db.execute(text(f"UPDATE taggings SET {change}"))
        db.rollback()


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient) -> None:
    for method, url in (("GET", "/taggings"), ("POST", "/taggings"), ("DELETE", "/taggings/1")):
        assert (await client.request(method, url, json={})).status_code == 401, (method, url)
