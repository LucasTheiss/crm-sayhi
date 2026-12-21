# TODO

## users: change email e forgot password

- **Testes automatizados para users com cobertura integral de código**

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
