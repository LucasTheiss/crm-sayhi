<!-- Teto de 100 linhas, sem mapa de código. Antes de editar, leia docs/agents.md. -->
# CRM SayHi: index para agentes

CRM multi-tenant estilo Kommo. API em `app/` (FastAPI, SQLAlchemy 2.1 síncrono, Postgres), web em `frontend/` (React 19, Vite, Tailwind 4).

**O repo vence a sua memória.** Antes de escrever, leia a regra da área e copie o padrão dela. Faltou padrão: veja `docs/decisions.md`. Continua faltando: pergunte. Sem ninguém para responder, escolha o mais simples e diga no resumo.

## Leia antes de mexer

| Vai mexer em | Leia |
|---|---|
| `app/` | `.claude/rules/backend.md` |
| `model.py`, `enums.py`, `alembic/` | `.claude/rules/migrations.md` e `docs/database.md` |
| `tests/` | `.claude/rules/tests.md` |
| `frontend/` | `.claude/rules/frontend.md` e `DESIGN.md` |
| Módulo novo ou incompleto da API | skill `new-module` (`.claude/skills/new-module/SKILL.md`) |
| Tela, formulário ou tabela | skill `new-screen` (`.claude/skills/new-screen/SKILL.md`) |
| Arquitetura, dependência, regra de negócio sem definição | `docs/decisions.md` |
| Erro que já existia | `docs/TODO.md` |
| Este index, regra ou skill | `docs/agents.md` |

## Onde cada coisa vai

| O quê | Onde |
|---|---|
| Entidade do CRM | `app/modules/<plural>/`: `model.py` (tabela), `view.py` (schemas Pydantic), `controller.py` (rotas), `enums.py` |
| Regra além de CRUD | `service.py` do módulo |
| Código de 2+ módulos | `app/core/` |
| Mudança de banco | `alembic/versions/` |
| Teste | `tests/test_<plural>.py`; fixture comum em `tests/conftest.py` |
| Operação manual | `scripts/` |
| Tela | `frontend/src/features/<plural>/`, mesmo nome do módulo da API |
| Componente de 2+ telas | `frontend/src/components/` |
| Padrão de código | `.claude/rules/` |
| Documento | `docs/` |

Não crie pasta ou camada fora desta tabela sem aprovação.

## Nomes que enganam

- `Company` é o tenant (quem usa o CRM). `Lead` é o negócio no funil. `Contact` é a pessoa.
- Superadmin é `role="admin"` com `company_id` nulo: teste com `is_superadmin()`. Não existe role `superadmin`.
- `.py` vazio em `app/modules/` é módulo planejado, sem código ainda.

## Rotina

1. **Entenda:** leia a tarefa, o código que ela toca e quem chama esse código.
2. **Corte:** faça a menor mudança completa (ponytail).
3. **Escreva** no padrão da área. Identificadores e arquivos em inglês; mensagens, comentários, docs e commits em pt-BR.
4. **Teste** o comportamento novo. Bug ganha teste que falha antes da correção.
5. **Verifique** com os gates. Sem rodar, não diga que está pronto.
6. **Feche:** atualize a regra, decisão ou TODO que a mudança afetou e faça o commit. No corpo da mensagem, o que ficou de fora e o risco.
7. **Revise** o commit com a skill `ponytail:ponytail-review` se houver lógica nova, permissão, dinheiro ou migration. Achado que precisa de correção vira outro commit.
8. **Responda** em pt-BR, nesta ordem: o que mudou, o que a revisão achou, o que ficou de fora e o risco. O relatório da revisão não substitui esta resposta.

## Ponytail

Modo padrão para todo código; se não estiver ativo, acione a skill `ponytail:ponytail`. Sem o plugin, pare no primeiro degrau que resolve (não fazer, reusar o que o repo tem, biblioteca padrão, dependência já instalada, mínimo de código novo) e revise relendo o diff contra a regra da área.

- Nunca corta: isolamento por empresa, autenticação, validação, acessibilidade e os testes pedidos em `tests.md`.
- Atalho consciente leva `shortcut: <limite>, <quando trocar>`. `/ponytail-debt` lista todos.
- Conflito entre ponytail e regra do repo: vale a regra do repo.

## Comandos

- Instalar: `uv sync`; copie `.env.example` para `.env` e preencha `JWT_SECRET`; em `frontend/`, `npm ci`
- API: `docker compose up -d db`, `uv run alembic upgrade head`, `uv run uvicorn app.main:app --reload --port 8001`
- Web: em `frontend/`, `npm run dev`
- Superadmin: `uv run python -m scripts.create_superadmin`

Gates:

- Python: `uv run ruff check --fix <arquivos>`, `uv run ruff format <arquivos>`, `uv run mypy <pastas que você mudou>`, `uv run pytest` (com o Docker ligado; sem ele, `tests/test_postgres.py` é pulado)
- Migration: `uv run alembic heads` (uma só) e `uv run alembic upgrade head --sql` (não precisa de banco); com banco, `uv run alembic check`
- Frontend: em `frontend/`, `npm run build`

## Sempre

- Dado de negócio só sai filtrado pela empresa do usuário. De outra empresa: 404.
- Toda rota exige usuário, menos `/health`, `/users/login`, `/users/forgot-password` e `/users/reset-password`.
- `.env`, senha e token não vão para log, commit nem resumo.
- Peça aprovação antes de: dependência nova, mudança em `docs/database.md`, apagar o que você não criou.
- Commit direto na `main`, um assunto por vez, Conventional Commits em pt-BR, sem `Co-Authored-By` nem menção a IA. Num worktree criado pela ferramenta, commit na branch dele e comando de merge no resumo. Push só quando pedido.
- Pode haver edição de outra pessoa no checkout: `git add` só nos seus arquivos, sem `git stash` nem `git reset`.
