---
paths:
  - "app/**/*.py"
  - "scripts/**/*.py"
---

# Backend

Módulo completo para copiar: `app/modules/tags/`, com `tests/test_tags.py`. Não copie de `users` (permissões próprias) nem de `companies` (só superadmin).

## Rotas (`controller.py`)

- `def`, nunca `async def`: a `Session` é síncrona e travaria o event loop.
- `controller = APIRouter()`, registrado em `app/main.py`. `prefix` e `tags` são o nome do módulo sem mudança: `/loss_reasons`.
- Toda rota recebe o usuário por `Annotated[User, Depends(...)]`: `get_current_user`, `require_admin` ou `require_superadmin`. Use `_` se ele só protege a rota.
- Banco só por `Depends(get_db)`: ele dá a vez na fila das 15 conexões. `SessionLocal()` aberta à mão fura a fila e pode parar a API.
- Retorne o model; `response_model` converte. POST 201, DELETE 204.
- Caminho fixo (`/me`) vem antes de `/{id}`.
- PATCH em que cada papel muda campos diferentes: copie `_allowed_task_fields`, de `tasks`. Pedido que mistura permitido e proibido é 403 inteiro.

## Isolamento por empresa

Use os helpers de `app/core/shared_db.py`; não escreva `select` com filtro de empresa à mão.

| Para | Helper |
|---|---|
| Listar | `list_company_scoped(db, current, Model, page, company_id)`, com `page: Annotated[Page, Depends()]` na rota. Ordem e filtros são opcionais e vão no fim: `..., Model.id.desc(), stage_id=stage_id`; filtro `None` não filtra. `search=` recebe as condições do texto digitado, montadas no `service.py` do módulo com `app/core/search.py`: veja `search_contacts`. `names={"contact_name": Lead.contact_id}` traz por JOIN o nome do registro da FK, e a lista responde com uma `View` própria, como `LeadListView` |
| Buscar, editar, excluir | `get_company_scoped(db, current, Model, id)`; com `lock=True` ao gravar algo calculado do que foi lido |
| Empresa do registro novo | `resolve_company_id(db, current, body.company_id)` |
| Id de FK vindo no body | `assert_same_company(get_or_404(db, Model, id), company_id)` |
| `responsible_user_id` do body | `assert_responsible(get_or_404(db, User, id), company_id)`: da empresa e ativo |
| Lead ou contato do pedido | `get_lead_or_contact(db, current, target)`, com `target: LeadOrContact` |
| Posição do registro novo, em tabela com `sort` | `next_sort(db, Model, company_id=company_id)` |
| Lugar do card na etapa | `set_sort(db, lead, after_lead_id)`, de `leads/service.py`, com o lead já na etapa nova; `None` é o topo. Nunca `next_sort` direto: sem a trava, dois leads juntos empatam |
| Gravar a ordem nova | `reorder(db, Model, ids, company_id=company_id)`: 400 se faltar, sobrar ou repetir id |
| Gravar | `commit_or_409(db, detail)` |

- Toda lista é paginada por `Page`: `?limit=` (50, até 200) e `?offset=`. O corpo é a lista, sem envelope. Só `history` usa cursor (`?before_id=`), porque recebe linha no topo o tempo todo.
- Depois de `commit_or_409`, devolva o objeto sem `db.refresh`, em POST e PATCH: outro pedido pode ter excluído a linha, e reler daria 500.
- Outra empresa responde 404, igual a inexistente. 403 confirmaria que o id existe.
- Todo id do body (`contact_id`, `stage_id`, `responsible_user_id`) é conferido, em POST e PATCH: `get_or_404` sozinho não olha a empresa. Sem isso, um lead aponta para contato de outro cliente.
- Tabela sem `company_id` (`pipeline_stages`, `taggings`): busque o pai com `get_company_scoped` antes de ler ou gravar.

## Schemas (`view.py`)

- `XCreate`, `XUpdate`, `XView`. A `View` lista só o que pode sair. `XListView(XView)` quando a lista traz mais que o registro.
- Limite igual ao da coluna: `String(100)` pede `max_length=100`.
- Nome é `Name`, de `app/core/types.py`: tira os espaços das pontas e recusa vazio. E-mail é `Email`, do mesmo arquivo: grava em minúscula. Cor é `str` com `Field(pattern=HEX_COLOR)`, também de lá.
- Campo opcional do body leva `NullIfBlank`, de `app/core/types.py`: `Annotated[int | None, NullIfBlank] = None`. Vazio vira `null`, porque formulário e n8n mandam `""` no que não foi preenchido. Fica sem ele onde `null` não quer dizer "sem valor", e ali `""` é 422: coluna obrigatória no `XUpdate` (`null` mantém o que está), `company_id` e `id` de opção.
- Data e hora no body é `DueAt`, de `app/modules/tasks/view.py`: `AwareDatetime` sozinho aceita número e data que depois não dá para ler. O segundo módulo que precisar dele o leva para `app/core/types.py`.
- Lead ou contato, exatamente um: herde de `LeadOrContact`, de `app/core/types.py`. Em filtro de lista, `Annotated[LeadOrContactFilter, Query()]`, que recusa id vazio.
- PATCH: `null` em coluna obrigatória mantém o valor; em coluna nullable, limpa.

## Erros

`HTTPException` com `detail` em pt-BR que diga o que houve ou o que fazer.

| Status | Quando |
|---|---|
| 400 | Pedido válido que a regra de negócio proíbe |
| 403 | Registro da empresa, papel sem permissão |
| 404 | Não existe, é de outra empresa ou foi excluído durante a edição (`commit_or_409` cuida) |
| 409 | Unique ou FK, via `commit_or_409`. Deadlock, que `app/main.py` responde sozinho |
| 422 | Formato; o Pydantic responde sozinho, e `app/main.py` cobre o valor que o Postgres recusa (id grande demais, `\u0000`) |
| 429 | Tentativas demais, via `app/core/rate_limit.py` |

## Limite de tentativas

Rota comum não escreve nada: o limite geral por IP em `app/main.py` já cobre. Só ganha limite próprio a rota que testa segredo (senha, token) ou manda e-mail:

| Contar por | Como |
|---|---|
| IP, em rota sem login | `dependencies=[limit_by_ip("reset", 20)]` no decorator |
| Usuário logado | `dependencies=[limit_by_user("email-change", 5)]` no decorator |
| Campo do body, ou só em certa condição | `check_rate_limit(f"forgot:{body.email}", 5)` no corpo ou no `service.py` |

- O primeiro argumento é a chave da contagem: nome repetido em duas rotas soma as duas.
- O decorator roda antes de validar o body, então pedido com 422 também gasta tentativa.

## Camadas

Rota chama helper de `core` e model direto. Sem repository e sem classe de serviço. Regra além de CRUD (mover etapa, fechar lead) é função em `service.py` que recebe `db` e não faz commit: a rota faz um commit só, e tudo entra ou nada entra.

## Histórico

O evento é gravado sozinho, no commit da mudança: `app/modules/history/service.py` ouve a sessão.

- Model novo entra em `EVENTS`, nesse arquivo, ou na lista dos que ficam de fora, em `tests/test_history.py`. Configuração da empresa é uma linha: `Model: _configuration(Model)`. Em `User`, nunca: levaria o e-mail e o hash da senha.
- PATCH e DELETE dessas tabelas usam `lock=True`: o valor de antes sai do que foi lido.
- Trave o usuário antes dos links dele (`user_tokens`): ao contrário, editar a conta enquanto usam um link dá deadlock.
- Trave o funil antes da etapa, como `DELETE /pipelines`: ao contrário, excluir os dois juntos dá deadlock.
- Lead: trave o campo personalizado, depois o lead, e a etapa por último (`set_sort`). Não dá deadlock com `DELETE /pipelines` porque `read_cascaded_stages` trava as etapas antes de excluir.
- `update()` e `delete()` em massa e `ON DELETE CASCADE` passam por fora: grave o evento à mão.

## Campos personalizados

`custom_fields` do body nunca vai direto para o model. Passe por `app/modules/custom_fields/service.py`: `new_values` ao criar lead ou contato, `get_with_new_values` ao editar. As duas conferem o tipo e travam a definição antes do registro; ao contrário, editar o lead e excluir o campo juntos dá deadlock.

## Imports

Model novo entra em `app/modules/__init__.py`; Alembic e testes só enxergam o que está lá. Não importe `controller` nesse arquivo: fecha ciclo com `core/auth.py`. `core/auth.py` também não importa `core/rate_limit.py`, que já importa ele.
