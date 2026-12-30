# Modelo de dados — Fase 1 (estilo Kommo)

## Conceitos

| Entidade | O que é |
|---|---|
| `companies` | Tenant: a empresa que usa o CRM. Todo dado pertence a uma company. |
| `users` | Usuários do tenant (vendedores, admin). Sem empresa, é o superadmin. |
| `user_tokens` | Links de uso único mandados por e-mail: nova senha e troca de e-mail. Guarda só o hash. |
| `pipelines` | Funil. Um tenant tem vários. |
| `pipeline_stages` | Etapa do funil (coluna do kanban). Todo funil tem ao menos 1 `open` (a primeira na ordem é a de entrada), 1 `won` e 1 `lost`. |
| `contacts` | A pessoa (nome, telefone, email). |
| `leads` | O negócio: card que anda no funil, ligado a um contato. Uma pessoa pode ter vários leads ao longo do tempo. |
| `custom_fields` | Definição dos campos opcionais por entidade. Valores ficam em `custom_fields` (jsonb) no lead/contato. |
| `tags` / `taggings` | Etiquetas de lead ou contato. |
| `tasks` | Tarefas com prazo e responsável, ligadas a um lead ou contato. |
| `history` | Timeline de lead e contato: comentários manuais e eventos automáticos (mudança de etapa, valor, responsável). E eventos da empresa: mudança de configuração e de usuário, e lead ou contato excluído. |
| `loss_reasons` | Motivos de perda, exigidos quando o lead vai para a etapa `lost`. |

## Diagrama

```mermaid
erDiagram
    COMPANIES |o--o{ USERS : "tem (null = superadmin)"
    USERS ||--o{ USER_TOKENS : "links de e-mail"
    COMPANIES ||--o{ PIPELINES : "tem"
    COMPANIES ||--o{ CONTACTS : "tem"
    COMPANIES ||--o{ LEADS : "tem"
    COMPANIES ||--o{ CUSTOM_FIELDS : "define"
    COMPANIES ||--o{ TAGS : "define"
    COMPANIES ||--o{ LOSS_REASONS : "define"

    PIPELINES ||--|{ PIPELINE_STAGES : "min 3"
    PIPELINES ||--o{ LEADS : "contém"
    PIPELINE_STAGES ||--o{ LEADS : "posiciona"
    LOSS_REASONS |o--o{ LEADS : "motivo se perdido"

    CONTACTS |o--o{ LEADS : "pessoa do negócio"

    USERS ||--o{ LEADS : "responsável"
    USERS ||--o{ CONTACTS : "responsável"
    USERS ||--o{ TASKS : "responsável"
    USERS |o--o{ HISTORY : "autor (null = sistema)"

    LEADS |o--o{ TASKS : "lead_id"
    CONTACTS |o--o{ TASKS : "contact_id"
    LEADS |o--o{ HISTORY : "lead_id"
    CONTACTS |o--o{ HISTORY : "contact_id"

    TAGS ||--o{ TAGGINGS : ""
    LEADS |o--o{ TAGGINGS : "lead_id"
    CONTACTS |o--o{ TAGGINGS : "contact_id"

    COMPANIES {
        int id PK
        string name UK "sem diferenciar maiúscula"
        datetime created_at
    }
    USERS {
        int id PK
        int company_id FK "null = superadmin"
        string name
        string email UK
        string password_hash
        string role "admin|user"
        bool is_active
        datetime created_at
    }
    USER_TOKENS {
        int id PK
        int user_id FK
        string type "password_reset|email_change"
        string token_hash UK
        string new_email "nullable"
        datetime expires_at
        datetime used_at "nullable"
    }
    PIPELINES {
        int id PK
        int company_id FK
        string name
        int sort
        bool is_pinned
    }
    PIPELINE_STAGES {
        int id PK
        int pipeline_id FK
        string name
        string color
        int sort
        string type "open|won|lost"
    }
    LOSS_REASONS {
        int id PK
        int company_id FK
        string name "único na empresa, sem diferenciar maiúscula"
    }
    CONTACTS {
        int id PK
        int company_id FK
        int responsible_user_id FK
        string name
        string phone "nullable"
        string email "nullable, único na empresa"
        jsonb custom_fields
        datetime created_at
    }
    LEADS {
        int id PK
        int company_id FK
        int pipeline_id FK
        int stage_id FK
        int contact_id FK "nullable"
        int responsible_user_id FK
        int loss_reason_id FK "nullable"
        string name
        numeric price "nullable"
        numeric sort "na etapa, maior em cima"
        jsonb custom_fields
        datetime closed_at "nullable"
        datetime created_at
        datetime updated_at
    }
    CUSTOM_FIELDS {
        int id PK
        int company_id FK
        string entity_type "lead|contact"
        string name "único na empresa e no entity_type, sem diferenciar maiúscula"
        string type "text|textarea|number|date|checkbox|select|multiselect|url"
        jsonb options
        bool required
        int sort
    }
    TAGS {
        int id PK
        int company_id FK
        string name "único na empresa, sem diferenciar maiúscula"
        string color
    }
    TAGGINGS {
        int id PK
        int tag_id FK
        int lead_id FK "nullable"
        int contact_id FK "nullable"
    }
    TASKS {
        int id PK
        int company_id FK
        int lead_id FK "nullable"
        int contact_id FK "nullable"
        int responsible_user_id FK
        string type "call|meeting|follow_up"
        string text
        datetime due_at
        bool is_completed
        string result "nullable"
    }
    HISTORY {
        bigint id PK
        int company_id FK
        int lead_id FK "nullable"
        int contact_id FK "nullable"
        int author_id FK "nullable"
        string type "comment|created|updated|deleted|stage_changed|price_changed|responsible_changed|contact_changed|task_completed|task_changed|task_deleted"
        jsonb payload
        datetime created_at
    }
```

`database.png` é este diagrama. Mudou aqui, gere de novo: `npx -p @mermaid-js/mermaid-cli@11 mmdc -i docs/database.md -o docs/database.png -w 2400 -s 2`, e troque a imagem pelo `docs/database-1.png` que sai.

## Regras

- **Isolamento de tenant:** toda tabela de negócio tem `company_id`; toda query filtra por ele. `pipeline_stages` e `taggings` não têm: a empresa é a do funil e a da tag.
- **Usuário:** `company_id` nulo é só do superadmin. Quem sai é desativado (`is_active`): não faz mais nada no sistema nem pode ser escolhido como responsável.
- **Repetição:** e-mail de usuário e nome de empresa são únicos no sistema; nome de tag, nome de motivo de perda e e-mail de contato, dentro da empresa; nome de campo personalizado, dentro da empresa e do `entity_type`; nome de opção, dentro do campo. Nenhum desses nomes diferencia maiúscula. Contato sem e-mail não repete ninguém. Todo e-mail é gravado em minúscula.
- **Exclusão:** excluir lead ou contato apaga as tarefas, o histórico e os vínculos de tag dele. Excluir tag tira ela de todos os leads e contatos. Excluir funil apaga as etapas dele; funil, etapa ou contato com lead não é excluído. Usuário responsável por algum registro, ou autor de algum evento do histórico, não pode ser excluído, só desativado. Empresa com histórico também não é excluída.
- **Funil:** nasce com as etapas `Novo` (`open`), `Ganho` (`won`) e `Perdido` (`lost`). Tem sempre exatamente 1 `won`, 1 `lost` e ao menos 1 `open`; a primeira `open` na ordem é a de entrada. `leads.stage_id` deve pertencer a `leads.pipeline_id` (validado na aplicação).
- **Funil fixado:** `is_pinned` põe o funil no topo da lista, para a empresa inteira. Pode haver vários; a ordem é fixados primeiro, depois `sort`.
- **Perda:** lead em etapa `lost` exige `loss_reason_id`; entrar em `won`/`lost` preenche `closed_at`, e trocar entre os dois grava data nova. Reabrir limpa `closed_at` e `loss_reason_id`.
- **Ordem dos cards:** `leads.sort` é o lugar do lead na etapa, um só para a empresa inteira; no empate, o mais novo vem primeiro. Lead novo, ou que muda de etapa sem dizer o lugar, entra no topo. Solto entre dois, fica com o meio do caminho entre eles, e só a linha dele muda: por isso a coluna não tem precisão fixa. Mudar só a ordem não mexe em `updated_at` nem vai para o histórico.
- **Lead × Contato:** N:1. Uma pessoa pode ter vários negócios; cada negócio tem no máximo uma pessoa.
- **Busca:** a de contatos alcança nome, telefone e e-mail; a de leads, o nome do lead e o do contato. Ignora acento e maiúscula, e compara o telefone só pelos números. `contacts` e `leads` têm um índice só para ela, GIN com a extensão `pg_trgm`, que ajuda a partir de 3 letras.
- **Tarefa:** nasce aberta, sem `result`, e concluir não exige escrever um. Pode passar para outro lead ou contato, só por admin. Quem não é admin só muda o prazo e conclui.
- **Histórico:** o evento é gravado sozinho, no mesmo commit da mudança, com quem e quando; `author_id` nulo é mudança feita fora da API. Evento não muda nem é excluído; comentário, só pelo superadmin. A linha do tempo do lead ou contato é de qualquer usuário da empresa. O evento da empresa, sem lead nem contato, só o admin vê. Todo evento tem `before` e `after` no `payload`, com `{}` no lado que não existe, e o id de outra tabela vai com o nome: `"stage": {"id": 3, "name": "Novo"}`. O da empresa e o de tarefa têm também `record`, com `table`, `id` e `name` do registro: na tarefa, `name` é o texto dela, e a etapa leva também `pipeline`.

  | `type` | Onde | O que `before` e `after` guardam |
  |---|---|---|
  | `comment` | Lead, contato | Nada: o `payload` é só `text` |
  | `created` | Lead | `pipeline`, `stage`, `price`, `responsible_user`, `contact` |
  | `created` | Contato | `responsible_user` |
  | `stage_changed` | Lead | `pipeline`, `stage`, `loss_reason`, `closed_at`, mesmo que só o motivo mude |
  | `price_changed` | Lead | `price` |
  | `contact_changed` | Lead | `contact` |
  | `responsible_changed` | Lead, contato | `responsible_user` |
  | `task_completed` | Lead ou contato da tarefa | Só em `after`: `type`, `result`. Reabrir, ou escrever o resultado depois, não grava |
  | `task_changed` | Lead ou contato da tarefa; se ela trocou, os dois | Só o que mudou: `due_at`, `responsible_user`, `lead`, `contact`. Texto e tipo não gravam |
  | `task_deleted` | Lead ou contato da tarefa | `type`, `text`, `due_at`, `responsible_user`, `is_completed`, `result`. Tarefa que sai junto com o lead ou contato não grava |
  | `created`, `updated`, `deleted` | Empresa: funil, etapa, tag, motivo de perda, campo personalizado | As colunas do registro, sem ids; em `updated`, só as que mudaram |
  | `created`, `updated`, `deleted` | Empresa: usuário | `role`, `is_active`; em `updated`, só o que mudou. Nome, e-mail, senha e conta de superadmin não gravam |
  | `deleted` | Empresa: lead, contato | `name` e, no lead, `price` |

- **Campos personalizados:** definição em `custom_fields`; valor em `leads.custom_fields` / `contacts.custom_fields` (jsonb, índice GIN). A chave é o `id` do campo, `{"12": "Google"}`, e campo sem valor não tem chave. `type` e `entity_type` não mudam depois de criados. Campo `required` é exigido ao criar o lead ou contato, e o valor que já existe não pode ser apagado; registro anterior ao campo continua editável sem ele. Excluir o campo apaga o valor dele em todos os leads ou contatos; tirar uma opção, só o de quem a usava. As duas limpezas são definitivas e não mudam `updated_at`.

  | `type` | Valor |
  |---|---|
  | `text` | Texto, até 255 caracteres |
  | `textarea` | Texto, até 5000 caracteres |
  | `number` | Número |
  | `date` | `"2026-12-31"` |
  | `checkbox` | `true` ou `false` |
  | `select` | `id` de uma das `options`, que são `[{"id": 1, "name": "Indicação"}]` |
  | `multiselect` | Lista de `id`, sem repetir |
  | `url` | Endereço `http` ou `https`, até 2083 caracteres |

- **Exclusive arc** (`history`, `tasks`, `taggings`): FKs opcionais `lead_id` / `contact_id`, exatamente uma preenchida. A exceção é o evento da empresa, em `history`, que não tem nenhuma. Para ligar a um novo tipo de entidade, adiciona-se uma coluna FK e ajusta-se o CHECK.

```sql
CREATE TABLE history (
  id         bigserial PRIMARY KEY,
  company_id int  NOT NULL REFERENCES companies(id),
  lead_id    int  REFERENCES leads(id)    ON DELETE CASCADE,
  contact_id int  REFERENCES contacts(id) ON DELETE CASCADE,
  author_id  int  REFERENCES users(id),
  type       text NOT NULL,  -- com CHECK dos valores
  payload    jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((lead_id IS NULL) <> (contact_id IS NULL)
    OR (lead_id IS NULL AND type IN ('created', 'updated', 'deleted')))
);
CREATE INDEX ON history (lead_id, company_id, id)    WHERE lead_id IS NOT NULL;
CREATE INDEX ON history (contact_id, company_id, id) WHERE contact_id IS NOT NULL;
CREATE INDEX ON history (company_id, id)             WHERE coalesce(lead_id, contact_id) IS NULL;
```

`tasks` e `taggings` seguem o mesmo padrão (`taggings` com `UNIQUE (lead_id, tag_id)` e `UNIQUE (contact_id, tag_id)`).

## Fora da Fase 1

Empresa-cliente (B2B), múltiplos telefones/emails por contato, vários contatos por lead, automações por etapa, caixa "não organizados", relatórios e permissões.
