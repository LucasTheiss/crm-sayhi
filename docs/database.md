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
| `history` | Timeline: comentários manuais e eventos automáticos (mudança de etapa, valor, responsável). |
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
        jsonb custom_fields
        datetime closed_at "nullable"
        datetime created_at
        datetime updated_at
    }
    CUSTOM_FIELDS {
        int id PK
        int company_id FK
        string entity_type "lead|contact"
        string code "chave no jsonb"
        string name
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
        int id PK
        int company_id FK
        int lead_id FK "nullable"
        int contact_id FK "nullable"
        int author_id FK "nullable"
        string type "comment|stage_changed|price_changed|responsible_changed"
        jsonb payload
        datetime created_at
    }
```

`database.png` é este diagrama. Mudou aqui, gere de novo: `npx -p @mermaid-js/mermaid-cli@11 mmdc -i docs/database.md -o docs/database.png -w 2400 -s 2`, e troque a imagem pelo `docs/database-1.png` que sai.

## Regras

- **Isolamento de tenant:** toda tabela de negócio tem `company_id`; toda query filtra por ele. `pipeline_stages` e `taggings` não têm: a empresa é a do funil e a da tag.
- **Usuário:** `company_id` nulo é só do superadmin. Quem sai é desativado (`is_active`): não faz mais nada no sistema nem pode ser escolhido como responsável.
- **Repetição:** e-mail de usuário e nome de empresa são únicos no sistema; nome de tag, nome de motivo de perda e e-mail de contato, dentro da empresa. Nome de empresa, de tag e de motivo não diferencia maiúscula. Contato sem e-mail não repete ninguém. Todo e-mail é gravado em minúscula.
- **Exclusão:** excluir lead ou contato apaga as tarefas, o histórico e os vínculos de tag dele. Excluir tag tira ela de todos os leads e contatos. Excluir funil apaga as etapas dele; funil, etapa ou contato com lead não é excluído. Usuário responsável por algum registro não pode ser excluído, só desativado.
- **Funil:** nasce com as etapas `Novo` (`open`), `Ganho` (`won`) e `Perdido` (`lost`). Tem sempre exatamente 1 `won`, 1 `lost` e ao menos 1 `open`; a primeira `open` na ordem é a de entrada. `leads.stage_id` deve pertencer a `leads.pipeline_id` (validado na aplicação).
- **Funil fixado:** `is_pinned` põe o funil no topo da lista, para a empresa inteira. Pode haver vários; a ordem é fixados primeiro, depois `sort`.
- **Perda:** lead em etapa `lost` exige `loss_reason_id`; entrar em `won`/`lost` preenche `closed_at`, e trocar entre os dois grava data nova. Reabrir limpa `closed_at` e `loss_reason_id`.
- **Lead × Contato:** N:1. Uma pessoa pode ter vários negócios; cada negócio tem no máximo uma pessoa.
- **Tarefa:** nasce aberta, sem `result`, e concluir não exige escrever um. Pode passar para outro lead ou contato.
- **Campos personalizados:** definição em `custom_fields`; valor em `leads.custom_fields` / `contacts.custom_fields` (jsonb, chave = `code`), índice GIN.
- **Exclusive arc** (`history`, `tasks`, `taggings`): FKs opcionais `lead_id` / `contact_id`, exatamente uma preenchida. Para ligar a um novo tipo de entidade, adiciona-se uma coluna FK e ajusta-se o CHECK.

```sql
CREATE TABLE history (
  id         bigserial PRIMARY KEY,
  company_id int  NOT NULL REFERENCES companies(id),
  lead_id    int  REFERENCES leads(id)    ON DELETE CASCADE,
  contact_id int  REFERENCES contacts(id) ON DELETE CASCADE,
  author_id  int  REFERENCES users(id),
  type       text NOT NULL,
  payload    jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((lead_id IS NULL) <> (contact_id IS NULL))
);
CREATE INDEX ON history (lead_id, created_at)    WHERE lead_id IS NOT NULL;
CREATE INDEX ON history (contact_id, created_at) WHERE contact_id IS NOT NULL;
```

`tasks` e `taggings` seguem o mesmo padrão (`taggings` com `UNIQUE (lead_id, tag_id)` e `UNIQUE (contact_id, tag_id)`).

## Fora da Fase 1

Empresa-cliente (B2B), múltiplos telefones/emails por contato, vários contatos por lead, automações por etapa, caixa "não organizados", relatórios e permissões.
