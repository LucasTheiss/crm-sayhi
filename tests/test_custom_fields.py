# Excluir campo e tirar opção limpam os valores com funções de jsonb que o SQLite não tem: esses
# testes estão em test_postgres.py
import json

import pytest
from httpx import AsyncClient, Response

FIELD = {"entity_type": "lead", "name": "Origem", "type": "text", "required": False}
SELECT = {"type": "select", "options": ["Indicação", "Google", "Evento"]}
NOT_FOUND = {"detail": "Registro não encontrado"}


async def create_field(client: AsyncClient, headers: dict, **fields) -> dict:
    created = await client.post("/custom_fields", headers=headers, json={**FIELD, **fields})
    assert created.status_code == 201, created.text
    return created.json()


async def listed_ids(client: AsyncClient, headers: dict, query: str = "") -> list[int]:
    listed = await client.get(f"/custom_fields{query}", headers=headers)
    return [row["id"] for row in listed.json()]


@pytest.mark.asyncio
async def test_crud(client: AsyncClient, admin_header: dict, test_company: dict) -> None:
    field = await create_field(client, admin_header)
    assert field == {
        "id": field["id"],
        "company_id": test_company["id"],
        **FIELD,
        "options": [],
        "sort": 1,
    }
    path = f"/custom_fields/{field['id']}"
    assert (await client.get("/custom_fields", headers=admin_header)).json() == [field]
    assert (await client.get(path, headers=admin_header)).json() == field

    # tipo e entidade não mudam: no PATCH, são campo desconhecido
    changes = {"name": "Canal", "required": True}
    fixed = {"type": "number", "entity_type": "contact"}
    updated = await client.patch(path, headers=admin_header, json={**changes, **fixed})
    assert updated.status_code == 200
    assert updated.json() == {**field, **changes}
    for empty in ({}, {"name": None, "options": None, "required": None}):
        kept = await client.patch(path, headers=admin_header, json=empty)
        assert kept.json() == updated.json(), empty
    assert (await client.get(path, headers=admin_header)).json() == updated.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("type", ["select", "multiselect"])
async def test_options_keep_their_ids(client: AsyncClient, admin_header: dict, type: str) -> None:
    names = [" Indicação ", "Google", "Evento"]
    field = await create_field(client, admin_header, type=type, options=names)
    assert [option["name"] for option in field["options"]] == ["Indicação", "Google", "Evento"]
    a, b, c = field["options"]
    assert len({option["id"] for option in field["options"]}) == 3
    path = f"/custom_fields/{field['id']}"

    # outra ordem, um nome novo e uma opção nova
    options = [c, {**a, "name": "Amigo"}, {"name": "Site"}, b]
    updated = await client.patch(path, headers=admin_header, json={"options": options})
    assert updated.status_code == 200
    new = updated.json()["options"][2]
    assert updated.json() == {**field, "options": [c, {**a, "name": "Amigo"}, new, b]}
    assert new["name"] == "Site"
    assert new["id"] not in {a["id"], b["id"], c["id"]}
    assert (await client.get(path, headers=admin_header)).json() == updated.json()


@pytest.mark.asyncio
async def test_option_id_must_be_of_the_field_and_come_once(
    client: AsyncClient, admin_header: dict
) -> None:
    field, other = [
        await create_field(client, admin_header, name=name, **SELECT) for name in ("A", "B")
    ]
    path = f"/custom_fields/{field['id']}"
    for id in (other["options"][0]["id"], 0, field["options"][0]["id"]):
        options = [*field["options"], {"id": id, "name": "x"}]
        refused = await client.patch(path, headers=admin_header, json={"options": options})
        assert refused.status_code == 400, id
        assert refused.json() == {
            "detail": "As opções mudaram, recarregue a página e edite de novo"
        }
    assert (await client.get(path, headers=admin_header)).json() == field

    text = await create_field(client, admin_header)
    refused = await client.patch(
        f"/custom_fields/{text['id']}", headers=admin_header, json={"options": [{"name": "x"}]}
    )
    assert refused.status_code == 400
    assert refused.json() == {"detail": "Só select e multiselect têm opções"}


@pytest.mark.asyncio
async def test_validation(client: AsyncClient, admin_header: dict) -> None:
    body = {**FIELD, **SELECT}
    path = f"/custom_fields/{(await create_field(client, admin_header, **SELECT))['id']}"
    for changes in (
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 101},
        {"required": "talvez"},
        {"options": []},
        {"options": [str(n) for n in range(101)]},
        {"options": ["  "]},
        {"options": ["x" * 101]},
        {"options": ["Google", "x", " GOOGLE "]},
    ):
        created = await client.post(
            "/custom_fields", headers=admin_header, json={**body, **changes}
        )
        assert created.status_code == 422, changes
        if "options" in changes:
            changes = {"options": [{"name": name} for name in changes["options"]]}
        updated = await client.patch(path, headers=admin_header, json=changes)
        assert updated.status_code == 422, changes

    for changes in (
        {"type": "email"},
        {"entity_type": "task"},
        {"type": "text"},
        {"options": None},
    ):
        created = await client.post(
            "/custom_fields", headers=admin_header, json={**body, **changes}
        )
        assert created.status_code == 422, changes
    for field in ("entity_type", "name", "type", "options"):
        missing = {k: v for k, v in body.items() if k != field}
        created = await client.post("/custom_fields", headers=admin_header, json=missing)
        assert created.status_code == 422, field
    # no limite entra
    options = [f"{n:0100}" for n in range(100)]
    await create_field(client, admin_header, name="x" * 100, type="select", options=options)


@pytest.mark.asyncio
async def test_name_is_unique_within_company_and_entity(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    field = await create_field(client, admin_header)
    other = await create_field(client, admin_header, name="Canal")
    for name in ("Origem", " ORIGEM "):
        body = {**FIELD, "name": name}
        for refused in (
            await client.post("/custom_fields", headers=admin_header, json=body),
            await client.patch(f"/custom_fields/{other['id']}", headers=admin_header, json=body),
        ):
            assert refused.status_code == 409, name
            assert refused.json() == {"detail": "Já existe um campo com esse nome"}, name

    # mudar só a maiúscula do próprio nome não é duplicado
    path = f"/custom_fields/{field['id']}"
    renamed = await client.patch(path, headers=admin_header, json={"name": "ORIGEM"})
    assert renamed.json() == {**field, "name": "ORIGEM"}
    await create_field(client, admin_header, entity_type="contact")
    await create_field(client, superadmin_header, company_id=other_company["id"])


@pytest.mark.asyncio
async def test_order_is_by_entity(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, test_company: dict
) -> None:
    a, b, c = [(await create_field(client, admin_header, name=name))["id"] for name in "abc"]
    contact = await create_field(client, admin_header, entity_type="contact")
    assert contact["sort"] == 1
    assert await listed_ids(client, admin_header) == [contact["id"], a, b, c]
    assert await listed_ids(client, admin_header, "?entity_type=contact") == [contact["id"]]

    body = {"entity_type": "lead", "custom_field_ids": [c, a, b]}
    moved = await client.put("/custom_fields/order", headers=admin_header, json=body)
    assert moved.status_code == 204
    assert await listed_ids(client, admin_header, "?entity_type=lead") == [c, a, b]
    d = (await create_field(client, admin_header, name="d"))["id"]
    assert await listed_ids(client, admin_header) == [contact["id"], c, a, b, d]

    for ids in ([], [a, b, c], [a, b, c, d, contact["id"]], [a, b, c, d, d]):
        refused = await client.put(
            "/custom_fields/order", headers=admin_header, json={**body, "custom_field_ids": ids}
        )
        assert refused.status_code == 400, ids
        assert refused.json() == {"detail": "A lista mudou, recarregue a página e ordene de novo"}

    # o superadmin diz de qual empresa é a ordem
    body["custom_field_ids"] = [d, c, b, a]
    refused = await client.put("/custom_fields/order", headers=superadmin_header, json=body)
    assert (refused.status_code, refused.json()) == (400, {"detail": "Informe company_id"})
    body["company_id"] = test_company["id"]
    moved = await client.put("/custom_fields/order", headers=superadmin_header, json=body)
    assert moved.status_code == 204
    assert await listed_ids(client, admin_header, "?entity_type=lead") == [d, c, b, a]

    refused = await client.get("/custom_fields?entity_type=task", headers=admin_header)
    assert refused.status_code == 422


@pytest.mark.asyncio
async def test_user_can_read_but_not_write(
    client: AsyncClient, admin_header: dict, user_header: dict
) -> None:
    field = await create_field(client, admin_header)
    path = f"/custom_fields/{field['id']}"
    assert (await client.get("/custom_fields", headers=user_header)).json() == [field]
    assert (await client.get(path, headers=user_header)).json() == field
    for method, url, body in (
        ("POST", "/custom_fields", FIELD),
        ("PUT", "/custom_fields/order", {"entity_type": "lead", "custom_field_ids": [field["id"]]}),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        refused = await client.request(method, url, headers=user_header, json=body)
        assert refused.status_code == 403, (method, url)


@pytest.mark.asyncio
async def test_company_scope(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, other_company: dict
) -> None:
    company = {"company_id": other_company["id"]}
    outside = await create_field(client, superadmin_header, **company)
    own = await create_field(client, admin_header)
    assert (outside["sort"], own["sort"]) == (1, 1)
    path = f"/custom_fields/{outside['id']}"
    order = {"entity_type": "lead", "custom_field_ids": [outside["id"]]}

    assert (await client.get("/custom_fields", headers=admin_header)).json() == [own]
    for method, url, body in (
        ("GET", f"/custom_fields?company_id={other_company['id']}", None),
        ("POST", "/custom_fields", {**FIELD, **company}),
        ("PUT", "/custom_fields/order", {**order, **company}),
        ("GET", path, None),
        ("PATCH", path, {"name": "x"}),
        ("DELETE", path, None),
    ):
        refused = await client.request(method, url, headers=admin_header, json=body)
        assert (refused.status_code, refused.json()) == (404, NOT_FOUND), (method, url)

    without_company = await client.post("/custom_fields", headers=superadmin_header, json=FIELD)
    assert without_company.status_code == 400


@pytest.mark.asyncio
async def test_requires_login(client: AsyncClient) -> None:
    for method, url in (
        ("GET", "/custom_fields"),
        ("POST", "/custom_fields"),
        ("PUT", "/custom_fields/order"),
        ("GET", "/custom_fields/1"),
        ("PATCH", "/custom_fields/1"),
        ("DELETE", "/custom_fields/1"),
    ):
        assert (await client.request(method, url, json=FIELD)).status_code == 401, (method, url)


# daqui para baixo, os valores: a regra é uma só, provada em lead e em contato


@pytest.fixture(params=["lead", "contact"])
def entity(request: pytest.FixtureRequest) -> str:
    return request.param


# um body só para os dois: cada rota ignora o campo que não é dela
@pytest.fixture
async def body(client: AsyncClient, admin_header: dict, user_header: dict) -> dict:
    me = (await client.get("/users/me", headers=user_header)).json()["id"]
    pipeline = await client.post("/pipelines", headers=admin_header, json={"name": "Vendas"})
    return {"name": "Ana", "responsible_user_id": me, "pipeline_id": pipeline.json()["id"]}


class Records:
    def __init__(self, client: AsyncClient, headers: dict, entity: str, body: dict) -> None:
        self.client, self.headers, self.url, self.body = client, headers, f"/{entity}s", body

    async def post(self, values: dict) -> Response:
        body = {**self.body, "custom_fields": values}
        return await self.client.post(self.url, headers=self.headers, json=body)

    async def patch(self, target: int, **changes) -> Response:
        path = f"{self.url}/{target}"
        return await self.client.patch(path, headers=self.headers, json=changes)

    async def values(self, target: int) -> dict:
        read = await self.client.get(f"{self.url}/{target}", headers=self.headers)
        return read.json()["custom_fields"]


# qualquer usuário da empresa preenche
@pytest.fixture
def records(client: AsyncClient, user_header: dict, entity: str, body: dict) -> Records:
    return Records(client, user_header, entity, body)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("type", "hint", "accepted", "refused"),
    [
        (
            "text",
            "informe um texto de até 255 caracteres",
            [("Google", "Google"), (" a b ", "a b"), ("x" * 255, "x" * 255)],
            ["x" * 256, 5, True, ["a"], {"a": 1}],
        ),
        (
            "textarea",
            "informe um texto de até 5000 caracteres",
            [("linha 1\nlinha 2", "linha 1\nlinha 2"), ("x" * 5000, "x" * 5000)],
            ["x" * 5001, 5],
        ),
        (
            "number",
            "informe um número",
            [(0, 0), (-1.5, -1.5), (10**20, 10**20)],
            ["5", True, 10**400, [1]],
        ),
        (
            "date",
            "informe uma data, como em 2026-12-31",
            [("2026-12-31", "2026-12-31"), ("0001-01-01", "0001-01-01")],
            ["2026-02-30", "31/12/2026", "2026-12-31T00:00:00", "20261231", "0", 0, True],
        ),
        (
            "checkbox",
            "informe true ou false",
            [(False, False), (True, True)],
            ["true", 0, 1, []],
        ),
        (
            "url",
            "informe um endereço http:// ou https:// de até 2083 caracteres",
            [
                ("https://example.com", "https://example.com/"),
                (" HTTP://example.com/a?b=1#c ", "http://example.com/a?b=1#c"),
            ],
            [
                "javascript:alert(1)",
                "java\nscript:alert(1)",
                "data:text/html,x",
                "ftp://example.com",
                "www.example.com",
                "https://",
                "https://example.com/" + "x" * 2083,
                5,
            ],
        ),
    ],
)
async def test_value_by_type(
    client: AsyncClient,
    admin_header: dict,
    records: Records,
    entity: str,
    type: str,
    hint: str,
    accepted: list,
    refused: list,
) -> None:
    field = await create_field(client, admin_header, entity_type=entity, type=type)
    key = str(field["id"])
    target = (await records.post({})).json()["id"]
    for value, saved in accepted:
        created = await records.post({key: value})
        assert created.status_code == 201, value
        updated = await records.patch(target, custom_fields={key: value})
        assert updated.status_code == 200, value
        for answer in (created.json(), updated.json()):
            # 1 == True em Python: o texto também diz se o tipo voltou igual
            assert repr(answer["custom_fields"]) == repr({key: saved}), value
            assert await records.values(answer["id"]) == {key: saved}, value

    for value in refused:
        for answer in (
            await records.post({key: value}),
            await records.patch(target, custom_fields={key: value}),
        ):
            assert answer.status_code == 422, value
            assert answer.json() == {"detail": f'Campo "Origem": {hint}'}, value
    assert await records.values(target) == {key: accepted[-1][1]}


# json.loads aceita NaN e Infinity, que nem são JSON
@pytest.mark.asyncio
async def test_number_is_finite(
    client: AsyncClient, admin_header: dict, records: Records, entity: str
) -> None:
    field = await create_field(client, admin_header, entity_type=entity, type="number")
    target = (await records.post({})).json()["id"]
    for value in ("NaN", "Infinity", "-Infinity", "1e400"):
        answer = await client.patch(
            f"{records.url}/{target}",
            headers={**records.headers, "Content-Type": "application/json"},
            content=f'{{"custom_fields": {{"{field["id"]}": {value}}}}}',
        )
        assert answer.status_code == 422, value
        assert answer.json() == {"detail": 'Campo "Origem": informe um número'}, value


@pytest.mark.asyncio
async def test_value_of_select_is_the_id_of_an_option(
    client: AsyncClient, admin_header: dict, records: Records, entity: str
) -> None:
    single = await create_field(client, admin_header, entity_type=entity, **SELECT)
    multiple = await create_field(
        client,
        admin_header,
        **{**SELECT, "entity_type": entity, "type": "multiselect", "name": "B"},
    )
    one, many = str(single["id"]), str(multiple["id"])
    a, _, c = [option["id"] for option in single["options"]]
    x, y, z = [option["id"] for option in multiple["options"]]
    target = (await records.post({one: a, many: [z, x]})).json()["id"]
    assert await records.values(target) == {one: a, many: [z, x]}
    updated = await records.patch(target, custom_fields={one: c, many: [y]})
    assert updated.json()["custom_fields"] == {one: c, many: [y]}

    # o id de uma opção não serve em outro campo, e true não é 1
    hints = (
        (
            one,
            'Campo "Origem": escolha uma das opções atuais dele',
            [x, 0, "Google", str(a), True, [a], []],
        ),
        (
            many,
            'Campo "B": escolha entre as opções atuais dele, sem repetir',
            [[a], [x, a], [x, x], [0], ["Google"], [True], [[x]], x, "Google"],
        ),
    )
    for key, detail, values in hints:
        for value in values:
            for answer in (
                await records.post({key: value}),
                await records.patch(target, custom_fields={key: value}),
            ):
                assert answer.status_code == 422, value
                assert answer.json() == {"detail": detail}, value
    assert await records.values(target) == {one: c, many: [y]}


@pytest.mark.asyncio
async def test_patch_changes_only_what_came(
    client: AsyncClient, admin_header: dict, records: Records, entity: str
) -> None:
    fields = [
        await create_field(client, admin_header, entity_type=entity, name=name, **extra)
        for name, extra in (
            ("a", {}),
            ("b", {}),
            ("c", {}),
            ("many", {**SELECT, "type": "multiselect"}),
        )
    ]
    a, b, c, many = [str(field["id"]) for field in fields]
    chosen = [fields[-1]["options"][0]["id"]]
    created = (await records.post({a: "1", b: "2", c: None, many: chosen})).json()
    assert created["custom_fields"] == {a: "1", b: "2", many: chosen}

    # lista vazia é o mesmo que nulo
    for changes, expected in (
        ({"custom_fields": {c: "3"}}, {a: "1", b: "2", c: "3", many: chosen}),
        ({"custom_fields": {a: None, b: "4"}}, {b: "4", c: "3", many: chosen}),
        ({"custom_fields": {many: []}}, {b: "4", c: "3"}),
        ({"custom_fields": {a: None, many: []}}, {b: "4", c: "3"}),
        ({"custom_fields": {}}, {b: "4", c: "3"}),
        ({"custom_fields": None}, {b: "4", c: "3"}),
        ({"name": "Bia"}, {b: "4", c: "3"}),
    ):
        updated = await records.patch(created["id"], **changes)
        assert updated.status_code == 200, changes
        assert updated.json()["custom_fields"] == expected, changes
        assert await records.values(created["id"]) == expected, changes

    # um valor errado não deixa entrar nem os outros do mesmo pedido
    refused = await records.patch(created["id"], name="Carla", custom_fields={b: "5", c: 5})
    assert refused.status_code == 422
    assert await records.values(created["id"]) == {b: "4", c: "3"}


@pytest.mark.asyncio
async def test_blank_is_the_same_as_null_in_every_type(
    client: AsyncClient, admin_header: dict, records: Records, entity: str
) -> None:
    filled = {}
    for type, value in (
        ("text", "Google"),
        ("textarea", "Google"),
        ("number", 0),
        ("date", "2026-12-31"),
        ("checkbox", False),
        ("url", "https://example.com/"),
    ):
        field = await create_field(client, admin_header, entity_type=entity, name=type, type=type)
        filled[str(field["id"])] = value
    for type in ("select", "multiselect"):
        field = await create_field(
            client, admin_header, **{**SELECT, "entity_type": entity, "name": type, "type": type}
        )
        chosen = field["options"][0]["id"]
        filled[str(field["id"])] = chosen if type == "select" else [chosen]

    record = (await records.post(filled)).json()
    assert record["custom_fields"] == filled
    for blank in ("", "   "):
        empty = dict.fromkeys(filled, blank)
        await records.patch(record["id"], custom_fields=filled)
        for answer, status in (
            (await records.post(empty), 201),
            (await records.patch(record["id"], custom_fields=empty), 200),
        ):
            assert answer.status_code == status, blank
            saved = answer.json()
            # só o lead tem updated_at
            new = {k: saved[k] for k in ("id", "created_at", "updated_at") if k in record}
            assert saved == {**record, **new, "custom_fields": {}}, (blank, status)
            assert await records.values(saved["id"]) == {}, (blank, status)


@pytest.mark.asyncio
async def test_required(
    client: AsyncClient, admin_header: dict, records: Records, entity: str
) -> None:
    older = (await records.post({})).json()["id"]
    fields = [
        await create_field(client, admin_header, entity_type=entity, required=True, **extra)
        for extra in ({"type": "number"}, {**SELECT, "type": "multiselect", "name": "Interesses"})
    ]
    amount, many = [str(field["id"]) for field in fields]
    chosen = [fields[1]["options"][0]["id"]]
    missing_amount = {"detail": 'O campo "Origem" é obrigatório, informe um valor'}
    missing_many = {"detail": 'O campo "Interesses" é obrigatório, informe um valor'}
    for values, detail in (
        ({}, missing_amount),
        ({amount: None, many: chosen}, missing_amount),
        ({amount: "", many: chosen}, missing_amount),
        ({amount: 0}, missing_many),
        ({amount: 0, many: []}, missing_many),
        ({amount: 0, many: "   "}, missing_many),
    ):
        refused = await records.post(values)
        assert (refused.status_code, refused.json()) == (400, detail), values
    without = await client.post(records.url, headers=records.headers, json=records.body)
    assert (without.status_code, without.json()) == (400, missing_amount)

    # zero é valor
    created = await records.post({amount: 0, many: chosen})
    assert created.status_code == 201
    target = created.json()["id"]
    for values, detail in (
        ({amount: None}, missing_amount),
        ({amount: "   "}, missing_amount),
        ({many: []}, missing_many),
        ({many: ""}, missing_many),
    ):
        refused = await records.patch(target, custom_fields=values)
        assert (refused.status_code, refused.json()) == (400, detail), values
    assert await records.values(target) == {amount: 0, many: chosen}

    # registro anterior ao campo: a tela manda o formulário inteiro, com o que ele não tem em nulo
    for changes in (
        {"name": "Bia"},
        {"custom_fields": {amount: None, many: []}},
        {"custom_fields": {amount: "", many: ""}},
    ):
        assert (await records.patch(older, **changes)).status_code == 200, changes
    filled = await records.patch(older, custom_fields={amount: 5})
    assert filled.json()["custom_fields"] == {amount: 5}
    refused = await records.patch(older, custom_fields={amount: None})
    assert (refused.status_code, refused.json()) == (400, missing_amount)


@pytest.mark.asyncio
async def test_unknown_field_is_ignored(
    client: AsyncClient,
    superadmin_header: dict,
    admin_header: dict,
    records: Records,
    entity: str,
    other_company: dict,
) -> None:
    own = str((await create_field(client, admin_header, entity_type=entity))["id"])
    another = {"lead": "contact", "contact": "lead"}[entity]
    # nem o obrigatório de outra empresa ou da outra entidade é cobrado
    outside = [
        await create_field(client, headers, entity_type=type, required=True, **company)
        for headers, type, company in (
            (admin_header, another, {}),
            (superadmin_header, entity, {"company_id": other_company["id"]}),
        )
    ]
    keys = [*(str(field["id"]) for field in outside), "999", "cpf", "", f"0{own}", f" {own}", "1.0"]
    # um valor que nenhum tipo aceita: chave ignorada nem é validada
    unknown = dict.fromkeys(keys, {"a": 1})
    created = await records.post({**unknown, own: "Google"})
    assert created.status_code == 201
    assert created.json()["custom_fields"] == {own: "Google"}
    updated = await records.patch(created.json()["id"], custom_fields=unknown)
    assert updated.status_code == 200
    assert updated.json() == created.json()

    # cada chave vira um parâmetro da consulta: acima do teto, o Postgres recusaria
    too_many = await records.post(dict.fromkeys(map(str, range(1001))))
    assert too_many.status_code == 422


# "\ud800" é JSON válido, mas não vira UTF-8 para ir ao banco
@pytest.mark.asyncio
async def test_key_that_is_not_utf8_is_ignored(client: AsyncClient, records: Records) -> None:
    created = await client.post(
        records.url,
        headers={**records.headers, "Content-Type": "application/json"},
        content=json.dumps({**records.body, "custom_fields": {"\ud800": 1}}),
    )
    assert created.status_code == 201
    assert created.json()["custom_fields"] == {}


# o superadmin não tem empresa: vale a definição da empresa do registro
@pytest.mark.asyncio
async def test_superadmin_uses_the_fields_of_the_company(
    client: AsyncClient, superadmin_header: dict, admin_header: dict, entity: str, body: dict
) -> None:
    field = await create_field(client, admin_header, entity_type=entity, required=True)
    key = str(field["id"])
    records = Records(
        client, superadmin_header, entity, {**body, "company_id": field["company_id"]}
    )
    assert (await records.post({})).status_code == 400
    created = await records.post({key: "Google"})
    updated = await records.patch(created.json()["id"], custom_fields={key: "Evento"})
    assert updated.json()["custom_fields"] == {key: "Evento"}


# só as mudanças de `history/service.py` viram evento, e valor de campo não é uma delas
@pytest.mark.asyncio
async def test_value_leaves_no_event(
    client: AsyncClient, admin_header: dict, records: Records, entity: str
) -> None:
    key = str((await create_field(client, admin_header, entity_type=entity))["id"])
    target = (await records.post({key: "Google"})).json()["id"]
    await records.patch(target, custom_fields={key: "Evento"})
    timeline = await client.get(f"/history?{entity}_id={target}", headers=records.headers)
    assert [row["type"] for row in timeline.json()] == ["created"]
