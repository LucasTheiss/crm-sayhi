---
name: new-module
description: Cria ou completa um módulo da API no padrão do CRM, com model, migration, schemas, rotas e testes. Use para implementar contacts, leads, tasks, pipelines, tags, history ou qualquer CRUD, entidade ou tabela nova em app/modules/.
---

# Módulo da API

Entrega: tabela, migration, CRUD isolado por empresa e testes, iguais aos do módulo `tags`.

## Passos

1. **Setup.** Não existe `resolve_company_id` em `app/core/shared_db.py`? Faça `setup.md` (nesta pasta) antes.
2. **Defina.** Em `docs/database.md`, leia a entidade no diagrama e a seção Regras. Em `docs/decisions.md`, veja quem pode gravar. Campo ou regra que não está lá: pergunte, não invente. Módulo na tabela "Módulos parados" espera a decisão.
3. **Model** em `model.py`, export em `app/modules/__init__.py`, e em `EVENTS` ou na lista dos que ficam de fora (`backend.md`, Histórico).
4. **Migration** pelos passos de `.claude/rules/migrations.md`.
5. **Schemas** em `view.py`.
6. **Rotas** em `controller.py` e registro em `app/main.py`.
7. **Testes** em `tests/test_<plural>.py`, com todos os itens de `.claude/rules/tests.md`.
8. **Termine** pela rotina do `AGENTS.md`: gates, commit, revisão, resposta.

## Exemplo: `tags`

Leia os quatro arquivos antes de escrever e copie a forma deles.

| Peça | Arquivo | Repare |
|---|---|---|
| Model | `app/modules/tags/model.py` | Nome único na empresa, sem diferenciar maiúscula |
| Schemas | `app/modules/tags/view.py` | `company_id` é opcional no `Create` e não existe no `Update` |
| Rotas | `app/modules/tags/controller.py` | Só admin grava, qualquer usuário lê; cada 409 tem a própria mensagem |
| Testes | `tests/test_tags.py` | Corpo inteiro, papel, limites, repetido, outra empresa e sem token |

## Quando o módulo foge do exemplo

- **Qualquer usuário grava:** `get_current_user` também nas rotas de escrita, sem o teste de 403. Veja `tasks`.
- **Lead ou contato, exatamente um:** o `Create` herda de `LeadOrContact`, e a rota busca o alvo com `get_lead_or_contact`. Veja `taggings`.
- **FK no body:** `assert_same_company(get_or_404(db, Contact, body.contact_id), company_id)` antes de gravar. No PATCH, só se veio com valor (`null` mantém o que está), com o `company_id` do registro. Teste com id de outra empresa.
- **Coluna nullable no PATCH:** `null` limpa, então troque o laço:

  ```python
  nullable = {"phone", "email"}
  for field, value in body.model_dump(exclude_unset=True).items():
      if value is not None or field in nullable:
          setattr(contact, field, value)
  ```

- **Tabela sem `company_id`:** a rota recebe o id do pai, valida com `get_company_scoped` e só então lê ou grava o filho. Veja `taggings`.
- **Regra além de CRUD:** função em `service.py`, chamada pela rota antes do commit único. Veja `leads`.
