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
- Quando `tags` existir na API e no frontend, trocar o exemplo de `.claude/skills/new-module/SKILL.md` e `.claude/skills/new-screen/SKILL.md` por ponteiros para o código real.
