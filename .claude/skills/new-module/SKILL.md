---
name: new-module
description: Cria ou completa um módulo da API no padrão do CRM, com model, migration, schemas, rotas e testes. Use para implementar contacts, leads, tasks, pipelines, tags, history ou qualquer CRUD, entidade ou tabela nova em app/modules/.
---

# Módulo da API

Entrega: tabela, migration, CRUD isolado por empresa e testes, iguais ao exemplo `tags` abaixo.

## Passos

1. **Setup.** Não existe `resolve_company_id` em `app/core/shared_db.py`? Faça `setup.md` (nesta pasta) antes.
2. **Defina.** Em `docs/database.md`, leia a entidade no diagrama e a seção Regras. Em `docs/decisions.md`, veja quem pode gravar. Campo ou regra que não está lá: pergunte, não invente. Módulo na tabela "Módulos parados" espera a decisão.
3. **Model** em `model.py` e export em `app/modules/__init__.py`. `leads` já tem tabela só com `id`, em que nenhuma rota gravou: complete, com as obrigatórias direto em `NOT NULL`.
4. **Migration** pelos passos de `.claude/rules/migrations.md`.
5. **Schemas** em `view.py`.
6. **Rotas** em `controller.py` e registro em `app/main.py`.
7. **Testes** em `tests/test_<plural>.py`, com todos os itens de `.claude/rules/tests.md`.
8. **Termine** pela rotina do `AGENTS.md`: gates, commit, revisão, resposta.

## Exemplo: `tags`

`model.py`

```python
from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_tags_company_id_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(100))
    color: Mapped[str] = mapped_column(String(7))
```

`view.py`

```python
from pydantic import BaseModel, Field

from app.core.types import Name

HEX_COLOR = r"^#[0-9a-fA-F]{6}$"


class TagCreate(BaseModel):
    company_id: int | None = None  # só o superadmin informa
    name: Name = Field(max_length=100)
    color: str = Field(pattern=HEX_COLOR)


class TagUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=100)
    color: str | None = Field(default=None, pattern=HEX_COLOR)


class TagView(BaseModel):
    id: int
    company_id: int
    name: str
    color: str
```

`controller.py`

```python
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.core.shared_db import (
    Page,
    commit_or_409,
    get_company_scoped,
    list_company_scoped,
    resolve_company_id,
)
from app.modules.tags.model import Tag
from app.modules.tags.view import TagCreate, TagUpdate, TagView
from app.modules.users.model import User

controller = APIRouter()

duplicate_detail = "Já existe uma tag com esse nome"
in_use_detail = "Tag em uso, remova os vínculos antes de excluir"


@controller.post("", response_model=TagView, status_code=201)
def create_tag(
    body: TagCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Tag:
    company_id = resolve_company_id(db, current, body.company_id)
    tag = Tag(company_id=company_id, **body.model_dump(exclude={"company_id"}))
    db.add(tag)
    commit_or_409(db, duplicate_detail)
    return tag


@controller.get("", response_model=list[TagView])
def list_tags(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
) -> list[Tag]:
    return list_company_scoped(db, current, Tag, page, company_id)


@controller.get("/{tag_id}", response_model=TagView)
def get_tag(
    tag_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Tag:
    return get_company_scoped(db, current, Tag, tag_id)


@controller.patch("/{tag_id}", response_model=TagView)
def update_tag(
    tag_id: int,
    body: TagUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Tag:
    tag = get_company_scoped(db, current, Tag, tag_id)
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(tag, field, value)
    commit_or_409(db, duplicate_detail)
    return tag


@controller.delete("/{tag_id}", status_code=204)
def delete_tag(
    tag_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> None:
    db.delete(get_company_scoped(db, current, Tag, tag_id))
    commit_or_409(db, in_use_detail)
```

`tests/test_tags.py`

```python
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
```

## Quando o módulo foge do exemplo

- **Só admin grava:** `require_admin` em POST, PATCH e DELETE; teste o 403 com `user_header`.
- **FK no body:** `assert_same_company(db, Contact, body.contact_id, company_id)` antes de gravar. No PATCH, só se veio com valor (`null` mantém o que está), com o `company_id` do registro. Teste com id de outra empresa.
- **Coluna nullable no PATCH:** `null` limpa, então troque o laço:

  ```python
  nullable = {"phone", "email"}
  for field, value in body.model_dump(exclude_unset=True).items():
      if value is not None or field in nullable:
          setattr(contact, field, value)
  ```

- **Tabela sem `company_id`:** a rota recebe o id do pai, valida com `get_company_scoped` e só então lê ou grava o filho.
- **Regra além de CRUD:** função em `service.py`, chamada pela rota antes do commit único.
