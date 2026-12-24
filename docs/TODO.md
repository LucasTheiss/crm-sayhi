# TODO

## banco: divergências

- A FK de `users.company_id` foi criada sem nome em `f496830961fe`, e o downgrade dessa migration quebra. Só se resolve editando ela (`drop_constraint("users_company_id_fkey", ...)`), e a regra proíbe editar migration que está na `main`: falta o dono do projeto liberar a exceção.

## API

- `db.refresh` depois de criar é desnecessário, e dá 500 se outro pedido excluir a linha entre o commit e a releitura. Está no POST de todos os módulos e no exemplo da skill `new-module`. Sem a linha, a suíte inteira passa, inclusive em Postgres. Tirar de todos num commit só.

## leads

- Quando `leads` ganhar `loss_reason_id`: testar que excluir um motivo de perda em uso dá 409, e exigir o motivo ao mover o lead para a etapa `lost`.
- Quando `leads` ganhar `contact_id`: testar que excluir um contato com lead dá 409.

## taggings

- Quando `taggings` existir: testar que excluir uma tag em uso dá 409.

## antes do primeiro deploy

- Enviar um e-mail de verdade: o SMTP só foi testado com servidor simulado (`tests/test_email.py`).
- Resolver o IP atrás de proxy, em `docs/decisions.md`, Em aberto.

## frontend

- Criar as telas dos links de e-mail: `/reset-password` e `/confirm-email` (esta exige login). O token vem depois do `#` (`location.hash`), para não ir ao servidor nem ao log dele. Até lá o link abre uma página sem formulário.

## agentes

- Ligar um hook `PostToolUse` com `ruff format` em `.claude/settings.json`, para a formatação não depender do agente. O modo automático não deixa o agente mudar esse arquivo: falta alguém aprovar.
- Corrigir instruções que `tags` e `contacts` mostraram erradas ou incompletas. Falta aprovação: regra muda com alguém olhando.
  - `AGENTS.md`, gate `uv run mypy <pastas que você mudou>`: falha em `tests/` (mais de 100 erros antigos) e em `alembic/` (1). O CI roda `uv run mypy`, sem argumento.
  - Skill `new-module`, passo 3: `contacts` já tem as colunas. Só `leads` continua só com `id`.
  - Skill `new-module`, "FK no body": no PATCH, conferir só se o valor não é `null`. Como está escrito, `null` dá 404 em vez de manter o valor.
  - Skill `new-module`, exemplo de testes: faltam nome só com espaços (422) e PATCH para nome repetido (409).
  - `.claude/rules/migrations.md`: coluna obrigatória em tabela que existe dispensa `server_default` quando nenhuma rota gravou nela, como a skill já diz.
- Quando `tags` existir na API e no frontend, trocar o exemplo de `.claude/skills/new-module/SKILL.md` e `.claude/skills/new-screen/SKILL.md` por ponteiros para o código real.
