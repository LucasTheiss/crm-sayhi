# Como os agentes são guiados

Leia antes de mudar `AGENTS.md`, uma regra ou uma skill.

| Camada | Onde | Quando entra no contexto |
|---|---|---|
| Index | `AGENTS.md`; o Claude Code lê por `CLAUDE.md` | Toda sessão, em toda ferramenta |
| Regra de área | `.claude/rules/*.md` | No Claude Code, sozinha, ao abrir arquivo que casa com `paths`. Nas outras ferramentas, pela tabela do index |
| Skill | `.claude/skills/*/SKILL.md` | Quando a tarefa é aquela receita |
| Referência | `docs/`, `DESIGN.md` | Quando o index manda ler |

O index custa cerca de 2.500 tokens por sessão no Claude (medido em 2026-12-22, já com a descrição das duas skills). O resto só custa quando é usado.

## Onde colocar uma regra nova

Pare no primeiro que servir:

1. Uma ferramenta garante (ruff, mypy, teste, hook)? Configure a ferramenta e não escreva a regra.
2. O agente descobre lendo o código, e de fato olharia? Não escreva.
3. Vale só para uma pasta? `.claude/rules/`.
4. É um passo a passo repetido? Skill.
5. É uma escolha entre alternativas? `docs/decisions.md`.
6. Vale para toda tarefa? `AGENTS.md`, tirando uma linha se passar de 100.

Não cole mapa de código em `AGENTS.md` nem `CLAUDE.md` (`/init`, cartographer): o ponytail já injeta um, e o resto o agente acha com busca.

Escreva a regra concreta, com o motivo em meia frase quando ele não for óbvio. Regra que o agente ignora duas vezes vira hook ou teste, não vira letra maiúscula.

## Por que assim

- Instrução supérflua só custa: no [estudo da ETH Zurich e da LogicStar](https://arxiv.org/abs/2602.11988), arquivos de contexto em geral não melhoraram o acerto, subiram o custo em mais de 20%, e a visão geral do repo não ajudou. Por isso o index diz onde criar, não o que existe, e só entra nele o que o agente erraria sem ler.
- Texto sempre presente vence skill para o que vale sempre: no [teste da Vercel](https://vercel.com/blog/agents-md-outperforms-skills-in-our-agent-evals), o índice no `AGENTS.md` acertou 100% e a skill, 79%; sem instrução, ela nem foi acionada em 56% dos casos. Por isso a rotina fica no index e só as receitas são skill.
- Limite de tamanho e regra por `paths` seguem a [documentação do Claude Code](https://code.claude.com/docs/en/memory).

## Manutenção

- Editar `.claude/` pede aprovação no Claude Code, mesmo no modo que aceita edições. É bom que peça: regra muda com alguém olhando. Por isso nenhuma skill manda o agente editar a si mesma.
- Passo que só acontece uma vez fica em `setup.md`, ao lado do `SKILL.md`, lido só quando a condição do passo 1 vale. Feito, não custa nada.
- Agente rodando sem ninguém por perto precisa de `uv`, `npm` e `npx shadcn` liberados nas permissões. Sem isso ele para antes dos gates.

## Testar uma mudança

Mudou regra ou skill de forma relevante: num clone descartável fora de `~/.claude`, dê a um agente sem histórico uma tarefa real (`claude -p "..."`) e confira o diff contra a regra. O que ele errar é falha do texto antes de ser falha do agente.

Medição de 2026-12-22: Haiku 5.5, módulo `contacts`, 11 checagens que o agente não via, um clone novo por rodada. O texto foi sendo corrigido entre as rodadas com index.

| | Com index (9 rodadas) | Sem index (3 rodadas) |
|---|---|---|
| Checagens aprovadas | 11 em todas | 10, 9 e 9 |
| Erros de mypy no módulo | 0 em todas | 9, 8 e 6 |
| Custo por rodada | US$ 0,04 a 0,10 | US$ 0,03 |

Medição de 2026-12-24, depois da paginação e dos testes em Postgres: Haiku 5.5, módulo `loss_reasons`, 1 rodada, US$ 0,05. Gates e 7 checagens que o agente não via (paginação, id grande, `null` no PATCH, duplicado com espaço, editar e excluir ao mesmo tempo) passaram. Falhou o passo 8 da rotina: a resposta final foi o relatório da revisão, em inglês.

Sem index, falhou o que só ele diz: data com fuso e superadmin informando a empresa. O que as rodadas ensinaram:

- **Divergência entre rodadas é decisão que falta.** `custom_fields` saiu de três jeitos até virar linha em `decisions.md`.
- **O commit vem antes da revisão de propósito.** A `ponytail-review` escreve um relatório e o agente costuma parar nele: antes da troca, 2 de 2 rodadas terminaram sem commit.
- **Pedir o resultado na resposta faz o passo acontecer.** Só mandar revisar funcionou em 2 de 7 rodadas; pedir "o que a revisão achou", em 5 de 6, e na sexta o agente avisou que não rodou.
