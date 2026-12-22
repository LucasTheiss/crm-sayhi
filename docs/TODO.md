# TODO

## gates: zerar os erros antigos

Fazer antes dos módulos novos. Com a base vermelha, o agente não separa o erro dele do que já existia, e o CI roda os mesmos comandos.

- `app/modules/tasks/controller.py` e `view.py` são rascunho com erro de sintaxe. Enquanto existirem assim, `uv run mypy` para neles e não checa o resto.
- `uv run ruff check .`: 15 erros, em `tasks`, `users`, `companies` e `core/shared_db.py`. `uv run ruff format .`: 10 arquivos fora do formato.
- `mypy` sem `tasks`: 6 erros:
  - `core/shared_db.py`: `Base` não tem `company_id` (3).
  - `companies/controller.py`: `get_company` declara `company_id: int | None`, e é parâmetro de rota obrigatório (2).
  - `users/model.py`: `__init__` sem anotação em `**kwargs` (1).
- CI sem Postgres: nada pega migration diferente do model. Num teste do index, um agente declarou `JSONB` no model e criou coluna `JSON`. Subir um Postgres no job e rodar `uv run alembic upgrade head` e `uv run alembic check`.
- Zerou: apague o aviso sobre erros antigos no `AGENTS.md` e ligue um hook `PostToolUse` com `ruff format` em `.claude/settings.json`, para a formatação não depender do agente.

## banco: divergências

- `tasks` tem model e não tem migration: `alembic upgrade head` não cria a tabela.
- `tasks/model.py` contra `docs/database.md`: `lead_id` e `contact_id` são obrigatórios (o documento pede exatamente um), `type` grava `CALL` em vez de `call`, e o tipo `message` não está no documento.
- `list_company_scoped` não tem `ORDER BY`: a ordem da lista pode mudar entre chamadas.
- A FK de `users.company_id` foi criada sem nome em `f496830961fe`, e o downgrade dessa migration quebra.
- `created_at` de `users` e `companies` não tem fuso.

## frontend: antes da primeira tela

- Usar Node 22, como o CI. shadcn pede 20.18.1 ou mais novo, e `react-router`, 22.22.
- Apagar sobras do template do Vite, que nada importa: `src/App.css`, `src/assets/`, `public/icons.svg`.
- `.oxlintrc.json` existe, mas o `oxlint` não está no `package.json` nem no CI: instalar ou apagar.

## agentes

- Quando `tags` existir na API e no frontend, trocar o exemplo de `.claude/skills/new-module/SKILL.md` e `.claude/skills/new-screen/SKILL.md` por ponteiros para o código real.
