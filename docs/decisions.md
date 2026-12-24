# Decisões

Uma linha por decisão. Para mudar, edite a linha e explique no commit. Agente que precisou decidir algo fora daqui propõe a linha no resumo da tarefa.

## Valem

| Decisão | Por quê |
|---|---|
| Modelo Kommo: `Lead` é o negócio, `Contact` a pessoa, `Company` o tenant. Sem empresa-cliente na fase 1 | Menor modelo que reproduz o Kommo; empresa-cliente entra depois como tabela e FK opcional |
| `tasks`, `history` e `taggings` ligam a lead ou contato por duas FKs e um CHECK | Mantém FK de verdade; tabela polimórfica não tem |
| Fase 1 sem automação, caixa de entrada, relatório nem permissão fina | Escopo aprovado em `docs/database.md` |
| Monolito modular: `model`, `view`, `controller` por módulo, sem repository | É o que o código faz; o acesso ao banco já está nos helpers de `app/core/shared_db.py` |
| API síncrona (`def` e `Session`) | `async def` com `Session` síncrona trava o event loop |
| Limite de tentativas na própria API: um geral por IP em `app/main.py` e, só em rota sensível, um mais apertado no decorator | Rota nova já nasce coberta e a exceção fica visível na rota. Nginx e `slowapi` seriam ferramenta nova; tabela de caminhos na `main.py` perde o limite sem erro quando a rota muda de nome |
| Limite geral de 3000 pedidos por IP a cada 15 minutos | Estimativa, sem medição de uso: folga para um escritório inteiro no mesmo IP. Ajuste quando houver tráfego real |
| Contagem de tentativas na memória do processo | Sem Redis na stack, e hoje roda um processo só. Com 2 ou mais, cada um conta separado: trocar antes por Redis ou tabela |
| Nome de empresa é único sem diferenciar maiúscula, por índice em `lower(name)` | `EMPRESA` e `Empresa` são o mesmo cliente |
| Usuário desligado é desativado (`is_active`), não excluído, e não faz mais nada: não entra, a sessão aberta cai e o link de senha é recusado | Quem é responsável por contato ou tarefa não pode ser excluído sem perder o histórico. `tests/test_main.py` confere toda rota, inclusive a de módulo novo |
| Token leva a marca da senha e o `is_active`, comparados com o banco a cada pedido | Trocar a senha ou desativar derruba a sessão na hora, sem guardar lista de tokens. Limite: reativar em menos de 12 horas revalida o token antigo; se foi invasão, troque a senha antes |
| Lista paginada por `limit` (50, até 200) e `offset`, e o corpo continua sendo só a lista | É o mais simples que serve a tabela com filtro. Total, quando uma tela pedir, vai em cabeçalho, sem mudar o corpo. `history` pede cursor: recebe itens no topo o tempo todo |
| Campo desconhecido no body é ignorado | Padrão do Pydantic: o campo nunca chega ao banco. Custo: nome digitado errado num PATCH responde 200 sem mudar nada |
| E-mail é gravado em minúscula (`Email`, de `app/core/types.py`). Telefone de contato é texto livre | `Ana@x.com` e `ana@x.com` são a mesma caixa. Telefone tem ramal e país, e nenhuma regra depende do formato |
| `responsible_user_id` do body tem de ser de usuário ativo: `assert_responsible`, 400. O registro que já era de quem foi desativado continua com ele até alguém trocar | Quem está desativado não entra, então ninguém cuidaria do registro. Recusar a desativação de quem tem contato atrasaria o corte do acesso |
| Excluir contato apaga as tarefas dele | Tarefa exige um lead ou contato (`ck_tasks_target`), então não sobrevive sozinha |
| Funil tem `is_pinned` (favorito fixado no topo da lista), não `is_main`; pode haver vários por empresa | Serve para achar rápido os funis mais usados, e nenhuma regra depende de um principal. `list_company_scoped` ordena por id: ganha a ordem como argumento quando `pipelines` for criado |
| Testes em SQLite na memória; o que só o Postgres mostra, em `tests/test_postgres.py` com Testcontainers | SQLite roda sem Docker e em segundos. Trava de linha, limite de inteiro e migration só se provam no banco real |

## Padrão proposto

Escolhidos na criação do index para nenhum agente decidir sozinho. Siga; o dono do projeto pode trocar qualquer um.

| Padrão | Por quê |
|---|---|
| Data e hora com fuso, `DateTime(timezone=True)` | Sem fuso, API em UTC e navegador no Brasil mostram 3 horas de diferença |
| Enum grava o valor (`call`) | É o que `docs/database.md` descreve; o SQLAlchemy grava o nome (`CALL`) por padrão |
| Funil, etapas, motivos de perda e campos personalizados: só admin grava. Contatos, leads, tarefas, tags e histórico: qualquer usuário da empresa | Configuração afeta a empresa inteira |
| `custom_fields` de lead e contato: a coluna nasce com a tabela, mas a API só aceita e devolve quando o módulo `custom_fields` existir para validar | Dict livre grava chave e tipo que ninguém definiu |
| Um nome só por módulo na pasta, na rota, na feature e na chave do TanStack: `loss_reasons` | Achar tudo com uma busca |
| Superadmin informa `company_id` ao criar; os outros usam a própria empresa | Igual a `create_user` |
| shadcn/ui (Radix, preset Nova) sobre Tailwind | `stack.txt` prevê os dois; os componentes vêm com teclado e leitor de tela prontos |
| `react-router` em modo declarativo | A stack não tinha roteador; este é o de menor configuração |
| Token em `localStorage` | A API devolve o bearer no corpo. Cookie `httpOnly` é mais seguro contra XSS, mas muda o login e pede proteção CSRF |
| Proxy `/api` no Vite | Dispensa CORS em desenvolvimento |
| Node 22 | Igual ao CI, e `react-router` 8 pede 22.22 ou mais novo |

## Em aberto

Pergunte antes de escolher.

- Cor da marca (`--primary` fica neutro) e tema padrão, claro ou escuro.
- Superadmin nas telas: a lista vem com todas as empresas e criar pede `company_id`. Falta decidir se há seletor de empresa.
- Contato repetido: a mesma empresa pode ter dois com nome, telefone e e-mail iguais. Falta decidir se o e-mail repetido é recusado (409).
- Nome único de `tags` e `loss_reasons` diferencia maiúscula: `Quente` e `quente` convivem na mesma empresa. O de `companies` não diferencia. Falta decidir se os dois seguem `companies`.
- Como o frontend é servido em produção e quem atende `/api`. Com proxy na frente, o uvicorn precisa de `--forwarded-allow-ips`; sem isso todos chegam com o mesmo IP, dividem o limite geral, e a API inteira responde 429 para todo mundo. Resolver antes do primeiro deploy.

### Módulos parados

Não implemente antes da decisão: cada um pede regra que não está em `docs/database.md` ou padrão que o repo ainda não tem. Na ordem em que um depende do outro. Decidido, a linha sai daqui e vira decisão acima.

| Módulo | Falta decidir | Padrão novo que exige |
|---|---|---|
| `pipelines` | Nome e cor das 3 etapas que nascem com o funil. Excluir funil sem lead apaga as etapas junto? | Criar em duas tabelas de uma vez; ordem por `is_pinned` e `sort` em `list_company_scoped` |
| `pipeline_stages` | Rota própria com `pipeline_id` ou aninhada no funil. Se `won` e `lost` podem ser excluídas ou mudar de `type`. Como reordenar | Tabela sem `company_id` com CRUD próprio; regra entre linhas (1 `won` e 1 `lost` por funil) |
| `leads` | Mover de etapa é PATCH ou rota própria. Reabrir limpa `closed_at` e `loss_reason_id`? `price` é obrigatório? | Regra entre tabelas em `service.py`; `updated_at` lido depois do PATCH. Depende de `pipelines` e `pipeline_stages` |
| `tasks` | Concluir exige `result`? Dá para trocar o lead ou contato da tarefa? | Exatamente um entre `lead_id` e `contact_id` validado no body: o que for feito aqui vale para `taggings` e `history`. Depende de `leads` |
| `taggings` | Formato da rota: criar e excluir o vínculo, ou enviar a lista de tags do lead ou contato. Excluir uma tag em uso é bloqueado (409, o que a rota de `tags` já supõe) ou apaga os vínculos junto? | Tabela sem `company_id` com dois pais possíveis. Depende de `leads` e `tags` |
| `history` | Comentário pode ser editado ou excluído, e por quem | Paginação por cursor; evento automático gravado no commit de outro módulo. Depende de `leads` |
| `custom_fields` | Formato de `options`. Quem gera `code`, e se ele muda. O que acontece com os valores gravados quando o campo é excluído ou muda de tipo | Validação do jsonb pela definição, em `leads` e `contacts` |
