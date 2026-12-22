# TODO

## banco: divergências

- A FK de `users.company_id` foi criada sem nome em `f496830961fe`, e o downgrade dessa migration quebra. Só se resolve editando ela (`drop_constraint("users_company_id_fkey", ...)`), e a regra proíbe editar migration que está na `main`: falta o dono do projeto liberar a exceção.
- Id maior que 2147483647 (`GET /users/99999999999`) dá 500 no Postgres, `integer out of range`, em vez de 404. O SQLite dos testes não acusa.

## frontend

- Criar as telas dos links de e-mail: `/reset-password` e `/confirm-email` (esta exige login). O token vem depois do `#` (`location.hash`), para não ir ao servidor nem ao log dele. Até lá o link abre uma página sem formulário.

## agentes

- Ligar um hook `PostToolUse` com `ruff format` em `.claude/settings.json`, para a formatação não depender do agente. O modo automático não deixa o agente mudar esse arquivo: falta alguém aprovar.
- Quando `tags` existir na API e no frontend, trocar o exemplo de `.claude/skills/new-module/SKILL.md` e `.claude/skills/new-screen/SKILL.md` por ponteiros para o código real.
