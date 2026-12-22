# TODO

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
