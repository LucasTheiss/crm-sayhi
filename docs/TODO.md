# TODO

## backend: auditoria de 2026-12-30

Nas correções, o teste falha antes e passa depois. Nos testes que faltam, o código está certo: quebre de propósito, veja o teste acusar e desfaça.

- **A API inteira pode parar por uns 30 s** (`app/core/database.py`). São 15 conexões e 40 threads: quem espera uma conexão ocupa uma thread, e com todas ocupadas quem já tem a conexão não consegue terminar. Com 60 edições esperando 2 s pelo mesmo lead travado, todas as rotas pararam, até `/health` e as de outras empresas: 32 s para normalizar e 12 pedidos com 500. Com 40 não aconteceu. Na vida real, basta excluir um campo personalizado preenchido em 50 mil leads enquanto chegam 60 edições.
- **Duas exclusões de etapa ao mesmo tempo deixam o funil sem etapa aberta** (`delete_pipeline_stage`, marcado com `shortcut:`): 24 de 25 tentativas. Travar o funil antes de contar levou a 0 de 25.
- **Testes que faltam.** Hoje a suíte passa mesmo com cada um destes defeitos:
  - Excluir um funil grava no histórico as etapas de outra empresa (`read_cascaded_stages`). É o mais grave.
  - Pedir um link de e-mail derruba o link pendente do outro tipo (`revoke_tokens`).
  - Qualquer edição de um usuário derruba os links pendentes dele (`update_user`).
  - Superadmin que informa uma empresa inexistente recebe 409, e não 404 (`resolve_company_id`).
  - Etapa nova ganha a posição contada em todos os funis (`create_pipeline_stage`).
  - Lead de responsável desativado deixa de ser editável (`_assert_references`, em leads).
  - O login dura outra coisa que não 12 horas, ou o link, outra que não 1 hora.
  - Senha de exatos 8 caracteres é recusada.
- `test_lead_moved_while_its_pipeline_is_deleted` não prova mais a falta de deadlock: confere só o 409, e deadlock também responde 409.

## antes do primeiro deploy

- Enviar um e-mail de verdade: o SMTP só foi testado com servidor simulado (`tests/test_email.py`).
- Resolver o IP atrás de proxy, em `docs/decisions.md`, Em aberto.

## frontend

- Criar as telas dos links de e-mail: `/reset-password` e `/confirm-email` (esta exige login). O token vem depois do `#` (`location.hash`), para não ir ao servidor nem ao log dele. Até lá o link abre uma página sem formulário.
- Formulário de edição manda só o que mudou. Mandar tudo desfaz o que um colega salvou enquanto a tela estava aberta, e reenviar um responsável já desativado dá 400. Falta pôr isso em `.claude/skills/new-screen/SKILL.md`, com aprovação.

## agentes

- Ligar um hook `PostToolUse` com `ruff format` em `.claude/settings.json`, para a formatação não depender do agente. O modo automático não deixa o agente mudar esse arquivo: falta alguém aprovar.
- Quando `tags` existir no frontend, trocar o exemplo de `.claude/skills/new-screen/SKILL.md` por ponteiros para o código real. Até lá ele mostra "Nova tag" para qualquer usuário, e na API só admin grava.
