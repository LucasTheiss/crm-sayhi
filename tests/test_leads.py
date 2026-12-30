from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.modules import Lead

NOT_FOUND = {"detail": "Registro não encontrado"}


async def my_id(client: AsyncClient, headers: dict) -> int:
    return (await client.get("/users/me", headers=headers)).json()["id"]


async def create(client: AsyncClient, headers: dict, path: str, **body) -> dict:
    created = await client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


# ids do funil e das etapas dele, com duas abertas: new e contacted
async def create_pipeline(client: AsyncClient, headers: dict, **fields) -> SimpleNamespace:
    pipeline = (await create(client, headers, "/pipelines", name="Vendas", **fields))["id"]
    stage = {"pipeline_id": pipeline, "name": "Contato", "color": "#f59e0b"}
    await create(client, headers, "/pipeline_stages", **stage)
    listed = await client.get(f"/pipeline_stages?pipeline_id={pipeline}", headers=headers)
    new, contacted, won, lost = [row["id"] for row in listed.json()]
    return SimpleNamespace(id=pipeline, new=new, contacted=contacted, won=won, lost=lost)


@pytest.fixture
async def sales(client: AsyncClient, admin_header: dict) -> SimpleNamespace:
    return await create_pipeline(client, admin_header)


@pytest.fixture
async def reason_id(client: AsyncClient, admin_header: dict) -> int:
    return (await create(client, admin_header, "/loss_reasons", name="Preço"))["id"]


@pytest.fixture
async def body(client: AsyncClient, user_header: dict, sales: SimpleNamespace) -> dict:
    return {
        "responsible_user_id": await my_id(client, user_header),
        "stage_id": sales.new,
        "name": "Site novo",
    }


@pytest.fixture
async def contact_id(client: AsyncClient, user_header: dict, body: dict) -> int:
    contact = {"name": "Ana", "responsible_user_id": body["responsible_user_id"]}
    return (await create(client, user_header, "/contacts", **contact))["id"]


@pytest.mark.asyncio
async def test_crud(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    test_company: dict,
    sales: SimpleNamespace,
    contact_id: int,
    body: dict,
) -> None:
    lead = await create(client, user_header, "/leads", **body)
    assert lead == {
        "id": lead["id"],
        "company_id": test_company["id"],
        "pipeline_id": sales.id,
        **body,
        "contact_id": None,
        "loss_reason_id": None,
        "price": None,
        "custom_fields": {},
        "closed_at": None,
        "created_at": lead["created_at"],
        "updated_at": lead["created_at"],
    }
    path = f"/leads/{lead['id']}"

    listed = {**lead, "contact_name": None}
    assert (await client.get("/leads", headers=user_header)).json() == [listed]
    assert (await client.get(path, headers=user_header)).json() == lead

    # etapa de outro funil: o funil do lead acompanha
    other = await create_pipeline(client, admin_header)
    changes = {
        "responsible_user_id": await my_id(client, admin_header),
        "stage_id": other.contacted,
        "contact_id": contact_id,
        "name": "Loja nova",
        "price": "1500.50",
    }
    updated = await client.patch(path, headers=user_header, json=changes)
    assert updated.status_code == 200
    assert updated.json() == {
        **lead,
        **changes,
        "pipeline_id": other.id,
        "updated_at": updated.json()["updated_at"],
    }
    assert (await client.get(path, headers=user_header)).json() == updated.json()

    # só o admin exclui
    assert (await client.delete(path, headers=user_header)).status_code == 403
    assert (await client.delete(path, headers=admin_header)).status_code == 204
    assert (await client.get(path, headers=user_header)).status_code == 404


@pytest.mark.asyncio
async def test_updated_at_changes_on_edit(
    client: AsyncClient, db: Session, user_header: dict, body: dict
) -> None:
    path = f"/leads/{(await create(client, user_header, '/leads', **body))['id']}"
    old = datetime(2026, 1, 1, tzinfo=UTC)
    db.execute(update(Lead).values(created_at=old, updated_at=old))
    db.commit()
    before = (await client.get(path, headers=user_header)).json()
    updated = (await client.patch(path, headers=user_header, json={"name": "Loja"})).json()
    assert updated["updated_at"] > before["updated_at"]
    assert updated == {**before, "name": "Loja", "updated_at": updated["updated_at"]}
    assert (await client.get(path, headers=user_header)).json() == updated


@pytest.mark.asyncio
async def test_new_lead_goes_to_the_stage_or_to_the_first_open_one_of_the_pipeline(
    client: AsyncClient,
    db: Session,
    admin_header: dict,
    user_header: dict,
    sales: SimpleNamespace,
    body: dict,
) -> None:
    by_stage = await create(client, user_header, "/leads", **{**body, "stage_id": sales.contacted})
    assert (by_stage["pipeline_id"], by_stage["stage_id"]) == (sales.id, sales.contacted)

    by_pipeline = {**body, "stage_id": None, "pipeline_id": sales.id}
    for order in ([sales.contacted, sales.new], [sales.new, sales.contacted]):
        stages = {"pipeline_id": sales.id, "stage_ids": order}
        await client.put("/pipeline_stages/order", headers=admin_header, json=stages)
        lead = await create(client, user_header, "/leads", **by_pipeline)
        assert (lead["pipeline_id"], lead["stage_id"]) == (sales.id, order[0])

    for wrong in ({"stage_id": sales.new}, {"pipeline_id": None}):
        refused = await client.post("/leads", headers=user_header, json={**by_pipeline, **wrong})
        assert refused.status_code == 422, wrong

    # a API não deixa sobrar funil assim, só quem grava por fora dela
    empty = await create_pipeline(client, admin_header)
    db.execute(text(f"DELETE FROM pipeline_stages WHERE id IN ({empty.new}, {empty.contacted})"))
    db.commit()
    refused = await client.post(
        "/leads", headers=user_header, json={**by_pipeline, "pipeline_id": empty.id}
    )
    assert refused.status_code == 400
    assert refused.json() == {
        "detail": "O funil não tem etapa aberta, crie uma antes de cadastrar o negócio"
    }


@pytest.mark.asyncio
async def test_list_is_newest_first_and_filters_add_up(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    sales: SimpleNamespace,
    contact_id: int,
    body: dict,
) -> None:
    other = await create_pipeline(client, admin_header)
    admin_id = await my_id(client, admin_header)
    a, b, c = [
        (await create(client, user_header, "/leads", **{**body, **fields}))["id"]
        for fields in (
            {"contact_id": contact_id},
            {"stage_id": sales.contacted, "responsible_user_id": admin_id},
            {"stage_id": other.new, "contact_id": contact_id, "responsible_user_id": admin_id},
        )
    ]
    for query, expected in (
        ("", [c, b, a]),
        ("limit=1&offset=1", [b]),
        (f"pipeline_id={sales.id}", [b, a]),
        (f"stage_id={sales.new}", [a]),
        (f"contact_id={contact_id}", [c, a]),
        (f"responsible_user_id={admin_id}", [c, b]),
        (f"contact_id={contact_id}&responsible_user_id={admin_id}", [c]),
        (f"pipeline_id={sales.id}&stage_id={other.new}", []),
    ):
        listed = await client.get(f"/leads?{query}", headers=user_header)
        assert [row["id"] for row in listed.json()] == expected, query


# os cards da etapa, de cima para baixo
def cards(db: Session, stage_id: int) -> list[int]:
    query = select(Lead.id).where(Lead.stage_id == stage_id)
    return list(db.scalars(query.order_by(Lead.sort.desc(), Lead.id.desc())))


@pytest.mark.asyncio
async def test_card_stays_where_it_is_dropped(
    client: AsyncClient, db: Session, user_header: dict, sales: SimpleNamespace, body: dict
) -> None:
    async def drop(lead_id: int, **changes) -> None:
        moved = await client.patch(f"/leads/{lead_id}", headers=user_header, json=changes)
        assert moved.status_code == 200, moved.text

    a, b, c, d = [(await create(client, user_header, "/leads", **body))["id"] for _ in range(4)]
    assert cards(db, sales.new) == [d, c, b, a]
    for lead_id, after, expected in (
        (a, d, [d, a, c, b]),
        (d, c, [a, c, d, b]),
        (a, b, [c, d, b, a]),
        (b, None, [b, c, d, a]),
        (b, None, [b, c, d, a]),
        (d, c, [b, c, d, a]),
    ):
        await drop(lead_id, after_lead_id=after)
        assert cards(db, sales.new) == expected, (lead_id, after)
    # repetido, o pedido grava o mesmo número: senão cada repetição gastaria um pouco do vão
    positions = select(Lead.id, Lead.sort).order_by(Lead.id)
    before = db.execute(positions).all()
    await drop(d, after_lead_id=c)
    assert db.execute(positions).all() == before

    # em outra etapa: no lugar que veio ou, sem ele, no topo
    for lead_id, changes, expected in (
        (d, {}, [d]),
        (b, {"after_lead_id": d}, [d, b]),
        (c, {"after_lead_id": d}, [d, c, b]),
        (a, {}, [a, d, c, b]),
    ):
        await drop(lead_id, stage_id=sales.contacted, **changes)
        assert cards(db, sales.contacted) == expected, (lead_id, changes)

    # sem lugar, a mesma etapa é pedido repetido ou formulário salvo: o card fica onde está
    for changes in ({"stage_id": sales.contacted}, {"stage_id": None}, {"name": "Loja"}):
        await drop(c, **changes)
        assert cards(db, sales.contacted) == [a, d, c, b], changes
    new = await create(client, user_header, "/leads", **{**body, "stage_id": sales.contacted})
    assert cards(db, sales.contacted) == [new["id"], a, d, c, b]

    # a lista não acompanha: segue do mais novo para o mais antigo
    listed = (await client.get("/leads", headers=user_header)).json()
    assert [row["id"] for row in listed] == [new["id"], d, c, b, a]


@pytest.mark.asyncio
async def test_changing_only_the_order_is_not_an_edit(
    client: AsyncClient, db: Session, user_header: dict, sales: SimpleNamespace, body: dict
) -> None:
    a, b = [await create(client, user_header, "/leads", **body) for _ in range(2)]
    path, timeline = f"/leads/{b['id']}", f"/history?lead_id={b['id']}"
    db.execute(update(Lead).values(updated_at=datetime(2026, 1, 1, tzinfo=UTC)))
    db.commit()
    before = (await client.get(path, headers=user_header)).json()
    events = (await client.get(timeline, headers=user_header)).json()
    for changes in (
        {"after_lead_id": a["id"]},
        {"after_lead_id": None},
        {"after_lead_id": a["id"], "stage_id": sales.new, "name": b["name"]},
    ):
        moved = await client.patch(path, headers=user_header, json=changes)
        assert (moved.status_code, moved.json()) == (200, before), changes
        assert (await client.get(path, headers=user_header)).json() == before, changes
        assert (await client.get(timeline, headers=user_header)).json() == events, changes
    assert cards(db, sales.new) == [a["id"], b["id"]]

    # junto com outra mudança, é edição como sempre foi
    changes = {"after_lead_id": None, "name": "Loja"}
    edited = (await client.patch(path, headers=user_header, json=changes)).json()
    assert edited == {**before, "name": "Loja", "updated_at": edited["updated_at"]}
    assert edited["updated_at"] > before["updated_at"]


@pytest.mark.asyncio
async def test_card_above_is_in_the_stage(
    client: AsyncClient,
    db: Session,
    superadmin_header: dict,
    user_header: dict,
    sales: SimpleNamespace,
    outside: SimpleNamespace,
    body: dict,
) -> None:
    a, b = [(await create(client, user_header, "/leads", **body))["id"] for _ in range(2)]
    foreign = (await create(client, superadmin_header, "/leads", **outside.body))["id"]
    contacted = {"stage_id": sales.contacted}
    changed = {"detail": "A etapa mudou, recarregue a página e tente de novo"}
    itself = {"detail": "O negócio não pode ficar abaixo dele mesmo"}
    for changes, status, answer in (
        ({"after_lead_id": foreign}, 404, NOT_FOUND),
        ({"after_lead_id": 999}, 404, NOT_FOUND),
        ({"after_lead_id": b, **contacted}, 400, changed),
        ({"after_lead_id": a, **contacted}, 400, itself),
        ({"after_lead_id": a}, 400, itself),
    ):
        for headers in (user_header, superadmin_header):
            refused = await client.patch(f"/leads/{a}", headers=headers, json=changes)
            assert (refused.status_code, refused.json()) == (status, answer), changes
    refused = await client.patch(f"/leads/{a}", headers=user_header, json={"after_lead_id": ""})
    assert refused.status_code == 422  # vazio não pode passar por "topo"
    assert (cards(db, sales.new), cards(db, sales.contacted)) == ([b, a], [])


@pytest.mark.asyncio
async def test_closing_and_reopening(
    client: AsyncClient,
    db: Session,
    admin_header: dict,
    user_header: dict,
    sales: SimpleNamespace,
    reason_id: int,
    body: dict,
) -> None:
    other = await create_pipeline(client, admin_header)
    deadline = (await create(client, admin_header, "/loss_reasons", name="Prazo"))["id"]
    path = f"/leads/{(await create(client, user_header, '/leads', **body))['id']}"

    async def edit(**changes) -> tuple[str | None, int | None]:
        updated = await client.patch(path, headers=user_header, json=changes)
        assert updated.status_code == 200, updated.text
        lead = updated.json()
        # a API calcula closed_at: a resposta tem de ser igual ao que ficou no banco
        assert (await client.get(path, headers=user_header)).json() == lead
        return lead["closed_at"], lead["loss_reason_id"]

    # joga o fechamento para trás: data igual depois disso é data que não foi mexida
    async def closed_long_ago() -> str | None:
        db.execute(update(Lead).values(closed_at=datetime(2026, 1, 1, tzinfo=UTC)))
        db.commit()
        return (await client.get(path, headers=user_header)).json()["closed_at"]

    assert await edit(stage_id=sales.contacted) == (None, None)
    closed_at, reason = await edit(stage_id=sales.lost, loss_reason_id=reason_id)
    assert closed_at is not None
    assert reason == reason_id

    lost_at = await closed_long_ago()
    assert await edit(name="Loja") == (lost_at, reason_id)
    assert await edit(loss_reason_id=deadline) == (lost_at, deadline)
    assert await edit(stage_id=other.lost) == (lost_at, deadline)

    closed_at, reason = await edit(stage_id=other.won)
    assert closed_at not in (None, lost_at)
    assert reason is None
    won_at = await closed_long_ago()
    assert await edit(stage_id=sales.won) == (won_at, None)

    closed_at, reason = await edit(stage_id=sales.lost, loss_reason_id=reason_id)
    assert closed_at not in (None, won_at)
    assert await edit(stage_id=sales.new) == (None, None)


@pytest.mark.asyncio
async def test_lost_needs_a_reason_and_only_lost_has_one(
    client: AsyncClient, user_header: dict, sales: SimpleNamespace, reason_id: int, body: dict
) -> None:
    missing = {"detail": "Informe o motivo da perda"}
    extra = {"detail": "Só negócio perdido tem motivo da perda, tire o motivo ou mude a etapa"}
    # aberto, ganho e reaberto: nenhum tem motivo guardado para reaproveitar
    lost = {"stage_id": sales.lost, "loss_reason_id": reason_id}
    leads = [
        await create(client, user_header, "/leads", **{**body, **fields})
        for fields in ({}, {"stage_id": sales.won}, lost)
    ]
    assert [(lead["closed_at"] is None, lead["loss_reason_id"]) for lead in leads] == [
        (True, None),
        (False, None),
        (False, reason_id),
    ]
    paths = [f"/leads/{lead['id']}" for lead in leads]
    reopened = await client.patch(paths[2], headers=user_header, json={"stage_id": sales.new})
    assert reopened.status_code == 200

    for changes, detail in (
        ({"stage_id": sales.lost}, missing),
        ({"stage_id": sales.lost, "loss_reason_id": None}, missing),
        ({"stage_id": sales.lost, "loss_reason_id": ""}, missing),
        ({"stage_id": sales.won, "loss_reason_id": reason_id}, extra),
        ({"loss_reason_id": reason_id}, extra),
    ):
        for method, url in (("POST", "/leads"), *(("PATCH", path) for path in paths)):
            payload = {**body, **changes} if method == "POST" else changes
            refused = await client.request(method, url, headers=user_header, json=payload)
            assert refused.status_code == 400, (method, url, changes)
            assert refused.json() == detail


@pytest.mark.asyncio
async def test_null_clears_only_contact_and_price(
    client: AsyncClient,
    user_header: dict,
    sales: SimpleNamespace,
    reason_id: int,
    contact_id: int,
    body: dict,
) -> None:
    body |= {"stage_id": sales.lost, "loss_reason_id": reason_id}
    body |= {"contact_id": contact_id, "price": "10.00"}
    path = f"/leads/{(await create(client, user_header, '/leads', **body))['id']}"
    before = (await client.get(path, headers=user_header)).json()
    updated = await client.patch(path, headers=user_header, json=dict.fromkeys(body))
    assert updated.status_code == 200
    cleared = {"contact_id": None, "price": None, "updated_at": updated.json()["updated_at"]}
    assert updated.json() == {**before, **cleared}


@pytest.mark.asyncio
async def test_blank_is_the_same_as_null(
    client: AsyncClient,
    user_header: dict,
    sales: SimpleNamespace,
    reason_id: int,
    contact_id: int,
    body: dict,
) -> None:
    lead = await create(client, user_header, "/leads", **body)
    path = f"/leads/{lead['id']}"
    filled = {"contact_id": contact_id, "price": "10.00"}
    filled |= {"stage_id": sales.lost, "loss_reason_id": reason_id}
    for blank in ("", "   "):
        optional = dict.fromkeys(("contact_id", "price", "loss_reason_id"), blank)
        for place in (
            {"stage_id": sales.new, "pipeline_id": blank},
            {"stage_id": blank, "pipeline_id": sales.id},
        ):
            created = await create(client, user_header, "/leads", **{**body, **optional, **place})
            new = {field: created[field] for field in ("id", "created_at", "updated_at")}
            assert created == {**lead, **new}, place
        nowhere = {**body, "stage_id": blank, "pipeline_id": blank}
        refused = await client.post("/leads", headers=user_header, json=nowhere)
        assert refused.status_code == 422, blank
        assert "Informe stage_id ou pipeline_id, só um dos dois" in refused.text

        # o motivo da perda fica, como com nulo
        before = (await client.patch(path, headers=user_header, json=filled)).json()
        updated = await client.patch(path, headers=user_header, json=optional)
        assert updated.status_code == 200, blank
        cleared = {"contact_id": None, "price": None, "updated_at": updated.json()["updated_at"]}
        assert updated.json() == {**before, **cleared}, blank
        assert (await client.get(path, headers=user_header)).json() == updated.json(), blank


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, user_header: dict, body: dict) -> None:
    path = f"/leads/{(await create(client, user_header, '/leads', **body))['id']}"
    for changes in (
        # coluna obrigatória: no PATCH, vazio não pode passar por "não mudou nada"
        {"stage_id": ""},
        {"responsible_user_id": ""},
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 201},
        {"price": -0.01},
        {"price": "0.001"},
        {"price": "10000000000"},
        {"price": "NaN"},
    ):
        created = await client.post("/leads", headers=user_header, json={**body, **changes})
        assert created.status_code == 422, changes
        updated = await client.patch(path, headers=user_header, json=changes)
        assert updated.status_code == 422, changes

    for field in ("name", "responsible_user_id"):
        missing = {k: v for k, v in body.items() if k != field}
        refused = await client.post("/leads", headers=user_header, json=missing)
        assert refused.status_code == 422, field


@pytest.mark.asyncio
async def test_price_has_two_decimals_in_every_answer(
    client: AsyncClient, user_header: dict, body: dict
) -> None:
    # -0.001 arredondado no JavaScript chega como "-0.00"
    for price, saved in (
        (0, "0.00"),
        ("-0.00", "0.00"),
        (1500, "1500.00"),
        ("9999999999.99", "9999999999.99"),
    ):
        lead = await create(client, user_header, "/leads", **body, price=price)
        assert lead["price"] == saved
        path = f"/leads/{lead['id']}"
        updated = await client.patch(path, headers=user_header, json={"price": price})
        assert updated.json()["price"] == saved
        assert (await client.get(path, headers=user_header)).json()["price"] == saved


@pytest.fixture
async def outside(
    client: AsyncClient, superadmin_header: dict, other_company: dict
) -> SimpleNamespace:
    company = {"company_id": other_company["id"]}
    user = {"name": "Bia", "email": "bia@example.com", "password": "secret123", **company}
    responsible = (await create(client, superadmin_header, "/users", **user))["id"]
    pipeline = await create_pipeline(client, superadmin_header, **company)
    contact = {"name": "Bia", "responsible_user_id": responsible, **company}
    return SimpleNamespace(
        body={**contact, "stage_id": pipeline.new},
        pipeline_id=pipeline.id,
        contact_id=(await create(client, superadmin_header, "/contacts", **contact))["id"],
        reason_id=(await create(client, superadmin_header, "/loss_reasons", **contact))["id"],
    )


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    user_header: dict,
    outside: SimpleNamespace,
    body: dict,
) -> None:
    own = await create(client, user_header, "/leads", **body)
    foreign = await create(client, superadmin_header, "/leads", **outside.body)
    path = f"/leads/{foreign['id']}"

    listed = {**own, "contact_name": None}
    assert (await client.get("/leads", headers=user_header)).json() == [listed]
    # filtrar por id de outra empresa não mostra o lead nem conta que o id existe
    filtered = await client.get(f"/leads?stage_id={foreign['stage_id']}", headers=user_header)
    assert (filtered.status_code, filtered.json()) == (200, [])
    for method, url, payload in (
        ("GET", f"/leads?company_id={foreign['company_id']}", None),
        ("POST", "/leads", outside.body),
        ("GET", path, None),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        response = await client.request(method, url, headers=admin_header, json=payload)
        assert response.status_code == 404, (method, url)
        assert response.json() == NOT_FOUND, (method, url)

    without_company = await client.post("/leads", headers=superadmin_header, json=body)
    assert without_company.status_code == 400


@pytest.mark.asyncio
async def test_ids_are_from_the_company_of_the_lead(
    client: AsyncClient,
    superadmin_header: dict,
    user_header: dict,
    test_company: dict,
    sales: SimpleNamespace,
    contact_id: int,
    outside: SimpleNamespace,
    body: dict,
) -> None:
    path = f"/leads/{(await create(client, user_header, '/leads', **body))['id']}"
    body["company_id"] = test_company["id"]
    # nem o superadmin, que alcança todas as empresas, passa de uma para a outra
    for headers in (user_header, superadmin_header):
        for changes in (
            {"stage_id": outside.body["stage_id"]},
            {"stage_id": None, "pipeline_id": outside.pipeline_id},
            {"stage_id": sales.lost, "loss_reason_id": outside.reason_id},
            {"contact_id": outside.contact_id},
            {"responsible_user_id": outside.body["responsible_user_id"]},
        ):
            answers = [await client.post("/leads", headers=headers, json={**body, **changes})]
            if "pipeline_id" not in changes:  # no PATCH o funil só muda pela etapa
                answers.append(await client.patch(path, headers=headers, json=changes))
            for refused in answers:
                assert refused.status_code == 404, changes
                assert refused.json() == NOT_FOUND, changes

    changes = {"stage_id": sales.contacted, "contact_id": contact_id}
    accepted = await client.patch(path, headers=superadmin_header, json=changes)
    assert accepted.status_code == 200


@pytest.mark.asyncio
async def test_deactivated_responsible_is_refused(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, user_header: dict, body: dict
) -> None:
    off = {"responsible_user_id": await my_id(client, admin_header)}
    before = await create(client, user_header, "/leads", **{**body, **off})
    path = f"/leads/{(await create(client, user_header, '/leads', **body))['id']}"
    await client.patch(
        f"/users/{off['responsible_user_id']}", headers=superadmin_header, json={"is_active": False}
    )
    for method, url in (("POST", "/leads"), ("PATCH", path)):
        refused = await client.request(method, url, headers=user_header, json={**body, **off})
        assert refused.status_code == 400, method
        assert refused.json() == {"detail": "O responsável está desativado, escolha outro usuário"}

    # o lead que já era dele continua com ele e pode ser editado
    renamed = await client.patch(
        f"/leads/{before['id']}", headers=user_header, json={"name": "Loja"}
    )
    assert renamed.status_code == 200
    after = renamed.json()
    assert after == {**before, "name": "Loja", "updated_at": after["updated_at"]}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "table", ["pipelines", "pipeline_stages", "contacts", "loss_reasons", "users"]
)
async def test_related_record_deleted_by_another_request(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    sales: SimpleNamespace,
    reason_id: int,
    contact_id: int,
    body: dict,
    monkeypatch: pytest.MonkeyPatch,
    table: str,
) -> None:
    path = f"/leads/{(await create(client, user_header, '/leads', **body))['id']}"
    other = await create_pipeline(client, admin_header)
    # não fez nada: quem é autor de evento no histórico não é excluído
    idle = {"name": "Bia", "email": "bia@example.com", "password": "secret123"}
    idle_id = (await create(client, admin_header, "/users", **idle))["id"]
    target, changes = {
        "pipelines": (other.id, {"stage_id": other.new}),
        "pipeline_stages": (other.new, {"stage_id": other.new}),
        "contacts": (contact_id, {"contact_id": contact_id}),
        "loss_reasons": (reason_id, {"stage_id": sales.lost, "loss_reason_id": reason_id}),
        "users": (idle_id, {"responsible_user_id": idle_id}),
    }[table]
    commit = Session.commit

    def commit_with_rival(db: Session) -> None:
        # texto puro: a Session não fica sabendo, como se fosse outro pedido
        assert db.execute(text(f"DELETE FROM {table} WHERE id = {target}")).rowcount == 1
        commit(db)

    monkeypatch.setattr(Session, "commit", commit_with_rival)
    for method, url in (("POST", "/leads"), ("PATCH", path)):
        refused = await client.request(method, url, headers=user_header, json={**body, **changes})
        assert refused.status_code == 409, method
        assert refused.json() == {
            "detail": "Não foi possível salvar o negócio, recarregue a página e tente de novo"
        }


@pytest.mark.asyncio
async def test_what_a_lead_uses_is_not_deleted(
    client: AsyncClient,
    admin_header: dict,
    user_header: dict,
    sales: SimpleNamespace,
    reason_id: int,
    contact_id: int,
    body: dict,
) -> None:
    await create(client, user_header, "/leads", **body, contact_id=contact_id)
    lost = {"stage_id": sales.lost, "loss_reason_id": reason_id}
    await create(client, user_header, "/leads", **{**body, **lost})
    for path in (
        f"/pipelines/{sales.id}",
        f"/pipeline_stages/{sales.new}",
        f"/contacts/{contact_id}",
        f"/loss_reasons/{reason_id}",
        f"/users/{body['responsible_user_id']}",
    ):
        in_use = await client.delete(path, headers=admin_header)
        assert in_use.status_code == 409, path


@pytest.mark.asyncio
async def test_delete_takes_the_tasks(
    client: AsyncClient, admin_header: dict, user_header: dict, body: dict
) -> None:
    lead = await create(client, user_header, "/leads", **body)
    task = {
        "lead_id": lead["id"],
        "responsible_user_id": body["responsible_user_id"],
        "type": "call",
        "text": "Ligar",
        "due_at": "2026-12-31T15:00:00Z",
    }
    await create(client, user_header, "/tasks", **task)
    deleted = await client.delete(f"/leads/{lead['id']}", headers=admin_header)
    assert deleted.status_code == 204
    assert (await client.get("/tasks", headers=user_header)).json() == []


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient, body: dict) -> None:
    for method, url in (
        ("GET", "/leads"),
        ("POST", "/leads"),
        ("GET", "/leads/1"),
        ("PATCH", "/leads/1"),
        ("DELETE", "/leads/1"),
    ):
        assert (await client.request(method, url, json=body)).status_code == 401, (method, url)
