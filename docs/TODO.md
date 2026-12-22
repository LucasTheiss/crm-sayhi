# TODO

## gates: zerar os erros antigos

Fazer antes dos módulos novos. Com a base vermelha, o agente não separa o erro dele do que já existia, e o CI roda os mesmos comandos.

- `app/modules/tasks/controller.py` e `view.py` são rascunho com erro de sintaxe. Enquanto existirem assim, `uv run mypy` para neles e não checa o resto.
- `uv run ruff check .`: 15 erros, em `tasks`, `users`, `companies` e `core/shared_db.py`. `uv run ruff format .`: 10 arquivos fora do formato.
- `mypy` sem `tasks`: 15 erros. O item "Tipagem" abaixo resolve 9 e evita 3 em cada módulo novo. Os outros 6:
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

## users: change email e forgot password

- **Change email:** `POST /users/me/email/change-request` (novo email + senha atual).
  - Envia link de confirmação para o **novo** email. A troca só vale após confirmação.
  - Token aleatório (`secrets`), guardado só como hash, uso único, expira em 1h.
  - 409 se o email já estiver em uso.
- **Forgot password:**
  - `POST /users/forgot-password` (email). Sempre responde 200, sem revelar se o email existe.
  - `POST /users/reset-password` (token + nova senha). Uso único, expira em 1h.
  - Invalida tokens anteriores do usuário.
- **Requisitos gerais:**
  - Rate limit nos endpoints de token.
  - Nunca logar token.
  - Senha com mínimo de 8 caracteres (mesma regra do `UserCreate`).

### Onde implementar

- `app/modules/users/controller.py`: rotas.
- `app/modules/users/view.py`: schemas de request e response.
- `app/modules/users/model.py`: tabela de tokens (`UserToken` com `type`, `token_hash`, `expires_at`, `used_at`).
- `app/modules/users/service.py` (novo): geração e validação de token, troca de email e de senha.
- `app/core/email.py` (novo): envio de email, infraestrutura compartilhada.
- `alembic/versions/`: migration da tabela de tokens.

## users: melhorias pendentes

- **Segredo JWT no Docker:** `docker-compose.yml` não passa `JWT_SECRET`, então a API usa o padrão público `dev-only-change-me`. Quem conhece esse valor consegue forjar token de superadmin.
  - Passar `JWT_SECRET` no compose e impedir que a API suba com o valor padrão.
- **Expiração do token:** `access_token` (`app/core/auth.py`) não inclui `exp`, então um token vazado vale para sempre.
- **Troca de senha** (`PATCH /users/{id}`):
  - Exigir a senha atual quando o usuário troca a própria senha.
  - Invalidar os tokens emitidos antes da troca. Hoje eles continuam válidos.
- **Superadmin rebaixando a si mesmo:** `PATCH /users/{id}` aceita `role: "user"` na própria conta. Sem outro superadmin, a API não permite desfazer. O `DELETE` já bloqueia a própria conta.
- **Login** (`POST /users/login`):
  - Rate limit. Hoje não há limite de tentativas.
  - Mesmo tempo de resposta quando o email não existe. Hoje são cerca de 6 ms contra 72 ms, o que revela quais emails estão cadastrados.
- **Tipagem:** tornar `get_or_404`, `get_company_scoped` e `list_company_scoped` genéricos (`[T: Base]`). Isso remove os 6 erros do `mypy` em `users/controller.py`.
