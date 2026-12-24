---
paths:
  - "frontend/**"
---

# Frontend

Visual e texto: `DESIGN.md`. Exemplo completo (api, formulário, página): `.claude/skills/new-screen/SKILL.md`. Sem `frontend/components.json`, o setup ainda não foi feito: `.claude/skills/new-screen/setup.md`.

## Pastas (`frontend/src/`)

| Caminho | Conteúdo |
|---|---|
| `features/<plural>/api.ts` | Schemas Zod, `queryOptions` e hooks de mutation |
| `features/<plural>/<Nome>Page.tsx`, `<Nome>Form.tsx` | Tela e partes só dela |
| `components/ui/` | shadcn, criado por `npx shadcn@latest add <nome>`. Não edite por causa de uma tela |
| `components/` | Componente próprio de 2+ features |
| `lib/api.ts` | Único `fetch` do projeto |
| `App.tsx` | Rotas |

De outra feature, importe só o `api.ts`. Import interno usa `@/`.

## Dados

- Dado do servidor vive no TanStack Query. Não copie para `useState` nem contexto, e não busque em `useEffect`.
- Chave: `["leads"]`, `["leads", id]`, `["leads", filtros]`. Mutation invalida `["leads"]`.
- Toda resposta passa por schema Zod; o tipo sai de `z.infer`. Não declare o mesmo tipo à mão.
- Filtro, aba e página ficam na URL (`useSearchParams`).
- A API devolve 50 itens por vez. Lista curta (tag, etapa, usuário num seletor) pede `?limit=200`, o máximo. Tabela que cresce (contato, lead) usa `?offset=` e oferece a próxima página quando a atual veio cheia.
- Campo da API fica em `snake_case`, sem conversão. `Decimal` chega como texto; converta só para exibir.
- Ação que a API só aceita de admin não aparece para `user`: leia `role` de `meQuery`, em `features/users/api.ts`. Quem protege continua sendo a API.
- 401 é tratado uma vez, no `QueryClient` de `main.tsx`, nunca por tela.

## Formulários

React Hook Form com `zodResolver` e os componentes `Field` do shadcn. Limites iguais aos de `view.py`. Erro da API (409, 400) aparece no formulário com a mensagem do `detail`.

## Código

- Componente é `function` com export nomeado (`App` é a exceção) e arquivo em PascalCase; o resto em camelCase.
- O `tsconfig` recusa `enum` e parâmetro com `readonly` no construtor. Use união de textos e campo declarado.
- Sem `any`, sem `React.FC`. `useMemo` e `useCallback` só com lentidão medida.
- Estilo só com classe Tailwind e token do `DESIGN.md`. Sem arquivo `.css` novo.
