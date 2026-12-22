# TODO

## banco: divergências

- A FK de `users.company_id` foi criada sem nome em `f496830961fe`, e o downgrade dessa migration quebra. Só se resolve editando ela (`drop_constraint("users_company_id_fkey", ...)`), e a regra proíbe editar migration que está na `main`: falta o dono do projeto liberar a exceção.

## frontend: antes da primeira tela

- Usar Node 22, como o CI. shadcn pede 20.18.1 ou mais novo, e `react-router`, 22.22.
- Apagar sobras do template do Vite, que nada importa: `src/App.css`, `src/assets/`, `public/icons.svg`.
- `.oxlintrc.json` existe, mas o `oxlint` não está no `package.json` nem no CI: instalar ou apagar.

## agentes

- Quando `tags` existir na API e no frontend, trocar o exemplo de `.claude/skills/new-module/SKILL.md` e `.claude/skills/new-screen/SKILL.md` por ponteiros para o código real.
