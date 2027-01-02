---
paths:
  - "tests/**"
---

# Testes

Teste pela API, com `client`. Use `db` só para montar o que ainda não tem rota.

| Fixture | Entrega |
|---|---|
| `client` | API com banco novo por teste, 1 superadmin e 1 empresa; `GET` que faz commit reprova o teste |
| `superadmin_header`, `admin_header`, `user_header` | `Authorization` de cada papel; admin e user são de `test_company` |
| `test_company`, `other_company` | Empresa deles e uma de fora |
| `db` | `Session` do mesmo banco |
| `engine` | O banco por trás das outras: SQLite ou, em `tests/test_postgres.py` e no CI, Postgres 16 com as migrations aplicadas |
| `queries` | O SQL que chega ao banco: prova que o número de consultas não cresce com os registros |

## Todo módulo cobre

- CRUD comparando o corpo inteiro: `assert r.json() == {...}`.
- Outra empresa: buscar, editar, excluir e criar com `company_id` alheio dão 404, e a lista não mostra o registro.
- Id de FK de outra empresa no body: 404.
- Sem token: 401 em todas as rotas. Papel sem permissão: 403.
- Limites dos campos: 422 em POST e PATCH.
- Campo opcional: vazio e só espaços viram `null`, em POST e PATCH.
- Duplicado: 409. Exclusão com dependente: 409, ou leva junto, conforme Regras em `docs/database.md`.

Para testar exclusão de usuário, crie um que não fez nada: autor de evento do histórico não sai. `admin_header` e `user_header` criam o usuário pela API, então `/history/company` já começa com esses eventos: guarde a lista antes e compare com `[*before, ...]`.

Laço com vários casos leva o caso no assert: `assert r.status_code == 422, payload`.

Rodar um: `uv run pytest tests/test_users.py -k nome`. Cobertura: `uv run pytest --cov`.

SQLite não trava linha, aceita id enorme, só conhece ASCII no `lower` e não tem as funções do Postgres. O que depender disso vai em `tests/test_postgres.py`, com as mesmas fixtures. Pede Docker ligado: sem ele os testes desse arquivo são pulados, e isso vai no resumo. Os outros arquivos rodam em SQLite aqui e em Postgres no CI; para rodar tudo em Postgres aqui, `CI=1 uv run pytest`.

Dois pedidos ao mesmo tempo: `asyncio.gather` em `tests/test_postgres.py`, repetido, porque quem chega primeiro varia. Se a falha não aparece em toda rodada, abra a transação rival no `db` e faça o commit dela só com o pedido já esperando: `patch_before_commit`, no mesmo arquivo, que também faz POST e DELETE. Num deadlock, `SET LOCAL deadlock_timeout = '10s'` no `db` faz quem desiste ser sempre o pedido. Confira também o texto do 409, porque deadlock responde 409 com outro texto. As fixtures trocam o `get_db`, então teste da fila de conexão usa `real_get_db`, no mesmo arquivo.
