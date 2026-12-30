# TODO

## antes do primeiro deploy

- Enviar um e-mail de verdade: o SMTP só foi testado com servidor simulado (`tests/test_email.py`).
- Resolver o IP atrás dos dois proxies: linha do Caddy, em `docs/decisions.md`, Convenções.
- Tirar o envio de e-mail de dentro do pedido: ele segura a vaga do banco até o e-mail sair (`_send_reset_link`, em users). Com um servidor de e-mail que não responde, 20 pedidos de nova senha juntos deixaram `GET /leads` esperando 9,4 s, e um IP só já consegue isso.
- Tirar do log de acesso o que vem depois do `?`: a busca vai na URL, e com ela nome, telefone e e-mail de cliente. Vale para o uvicorn e para todo proxy na frente dele.
- Conferir que o usuário do banco pode criar extensão: a migration da busca cria a `pg_trgm`. Essa migration segura as gravações em contatos e leads enquanto cria os índices, uns 7 s com 300 mil de cada.
- Escrever o container da tela, com Caddy, e decidir quem roda `alembic upgrade head` antes de a API nova subir.
- Backup diário do Postgres para fora da VPS, e uma restauração testada.
- Conferir na VPS a RAM livre (o CRM pede cerca de 1 GB) e em que região ela fica.

## frontend

- Criar as telas dos links de e-mail: `/reset-password` e `/confirm-email` (esta exige login). O token vem depois do `#` (`location.hash`), para não ir ao servidor nem ao log dele. Até lá o link abre uma página sem formulário.
- Formulário de edição manda só o que mudou. Mandar tudo desfaz o que um colega salvou enquanto a tela estava aberta, e reenviar um responsável já desativado dá 400. Falta pôr isso em `.claude/skills/new-screen/SKILL.md`, com aprovação.

## agentes

- Ligar um hook `PostToolUse` com `ruff format` em `.claude/settings.json`, para a formatação não depender do agente. O modo automático não deixa o agente mudar esse arquivo: falta alguém aprovar.
- Quando `tags` existir no frontend, trocar o exemplo de `.claude/skills/new-screen/SKILL.md` por ponteiros para o código real. Até lá ele mostra "Nova tag" para qualquer usuário, e na API só admin grava.
