---
paths:
  - "tests/**"
---

# Testes

Teste pela API, com `client`. Use `db` só para montar o que ainda não tem rota.

| Fixture | Entrega |
|---|---|
| `client` | API com SQLite novo por teste, 1 superadmin e 1 empresa |
| `superadmin_header`, `admin_header`, `user_header` | `Authorization` de cada papel; admin e user são de `test_company` |
| `test_company`, `other_company` | Empresa deles e uma de fora |
| `db` | `Session` do mesmo banco |

## Todo módulo cobre

- CRUD comparando o corpo inteiro: `assert r.json() == {...}`.
- Outra empresa: buscar, editar, excluir e criar com `company_id` alheio dão 404, e a lista não mostra o registro.
- Id de FK de outra empresa no body: 404.
- Sem token: 401 em todas as rotas. Papel sem permissão: 403.
- Limites dos campos: 422 em POST e PATCH.
- Duplicado e exclusão com dependente: 409.

Laço com vários casos leva o caso no assert: `assert r.status_code == 422, payload`.

Rodar um: `uv run pytest tests/test_users.py -k nome`. Cobertura: `uv run pytest --cov`.

SQLite perde o fuso das datas e não tem as funções do Postgres. O que depender disso não está provado pelo teste: diga no resumo.
