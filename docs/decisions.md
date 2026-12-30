# Decisões

O que foi escolhido, em vez de quê, por qual motivo e a que custo. Para mudar uma, edite aqui e explique no commit. Agente que precisou decidir algo fora daqui propõe a decisão no resumo da tarefa.

**Não servem como motivo:** "o código já faz assim", "é o padrão da biblioteca", "é mais simples". Escreva a alternativa descartada, o que se ganha, o que se perde e o fato que faria mudar de ideia. O que não passa nesse teste vai para Em aberto.

*(proposta)* marca o que um agente escolheu e o dono do projeto ainda não confirmou. Siga do mesmo jeito.

Os números são de 2026-12-24, e os de funil, lead, tarefa, histórico e campo personalizado, de 2026-12-28 e 29: Postgres 16 em Docker num notebook, com 300 mil contatos, leads ou tarefas, 100 mil deles de uma empresa só, ou 1 milhão de eventos, 700 mil deles de uma.

## Arquitetura

### Monolito modular: um processo e um banco, dividido por módulo

- **Em vez de:** microsserviços, um por área.
- **Motivo:** no CRM quase nada é lido ou gravado sozinho. Um card do funil cruza lead, contato, etapa, responsável e tags; perder um negócio grava o lead e o histórico juntos. Num banco só, isso é uma consulta e uma transação, e a FK impede que algo aponte para o que não existe. Em serviços separados não há FK nem transação entre os bancos: se um falha no meio, desfazer o outro vira código nosso. A latência também pesa: juntar cinco tabelas numa lista de 50 contatos levou 0,21 ms, e uma única chamada HTTP na mesma máquina, 1,3 ms.
- **Custo:** tudo sobe, cai e escala junto. Um erro que derruba o processo derruba todas as áreas, e a fronteira entre módulos depende de disciplina.
- **Rever quando:** uma parte tiver carga muito diferente do resto, como receber mensagens de WhatsApp, ou um time ficar esperando o deploy do outro. Tarefa lenta não é motivo: vai para fila (SQS, previsto em `stack.txt`).
- **Fontes:** Martin Fowler, [MonolithFirst](https://martinfowler.com/bliki/MonolithFirst.html) e [Microservice Trade-Offs](https://martinfowler.com/articles/microservice-trade-offs.html).

### Todas as empresas no mesmo banco, separadas por `company_id`

- **Em vez de:** um banco ou um schema por empresa.
- **Motivo:** uma migration e um pool de conexões atendem todas, e criar empresa é um INSERT. Com um schema por empresa, cada migration roda uma vez por cliente e pode parar com metade atualizada.
- **Custo:** o isolamento depende de toda consulta filtrar, e uma esquecida mostra dado de outro cliente. Por isso o filtro fica só em `app/core/shared_db.py`, e todo módulo testa o 404 de outra empresa. Tabela que cresce precisa de índice que comece por `company_id`: sem ele, listar os 20 contatos de uma empresa pequena levou 12 ms; com ele, 0,04 ms. Uma empresa de uso pesado deixa as outras lentas, e restaurar o backup de um cliente só é trabalho manual.
- **Rever quando:** um contrato exigir banco separado. Antes disso, a segunda barreira possível é o Row-Level Security do Postgres, que filtra por empresa mesmo quando a consulta esquece. Pede informar a empresa em cada transação e `FORCE ROW LEVEL SECURITY`, porque o [dono da tabela ignora a política](https://www.postgresql.org/docs/16/ddl-rowsecurity.html).

### Rota usa a `Session` direto, sem camada de repository

- **Em vez de:** uma classe por entidade entre a rota e o SQLAlchemy.
- **Motivo:** a `Session` já faz esse papel: busca por id, lembra o que leu e grava tudo num commit só. A classe repassaria chamadas, com um único chamador cada. O que se repete de verdade (filtro por empresa, paginação, 404, 409) está uma vez em `app/core/shared_db.py`.
- **Custo:** a regra de negócio conhece o SQLAlchemy. Trocar de ORM mexeria em todo controller, e testar uma regra sempre pede banco.
- **Rever quando:** a mesma consulta não trivial aparecer em dois lugares: ela vira função no `service.py`. Repository, só com uma segunda fonte de dados para a mesma entidade.

### API síncrona: rota `def` com `Session`

- **Em vez de:** `async def` com `AsyncSession`.
- **Motivo:** async ganha quando milhares de conexões ficam paradas esperando. Aqui a rota faz consultas curtas e responde. Em async, uma única chamada comum esquecida, ou o hash de senha (cerca de 100 ms), para todos os pedidos do processo. Em `def`, cada pedido tem a sua thread e só ele espera.
- **Custo:** cada processo roda no máximo 15 consultas ao mesmo tempo, medido com 45 pedidos juntos (pool de 5 mais 10). Os outros esperam até 30 s e, sem vaga, dão 500.
- **Rever quando:** houver websocket, resposta de IA em partes ou chamada lenta a API externa dentro da rota. Só aquela rota vira `async def`.

### Sessão: JWT conferido no banco a cada pedido

- **Em vez de:** JWT que vale até expirar, ou tabela de sessões.
- **Motivo:** desativar alguém ou trocar a senha tem de cortar o acesso no pedido seguinte, e JWT puro só corta quando expira. O token leva a marca da senha e o `is_active`, comparados com o usuário no banco. Essa leitura já era necessária para saber empresa e papel, e custa 0,8 ms.
- **Custo:** perde a vantagem do JWT de não ir ao banco; aqui ele só poupa criar e limpar uma tabela. Não dá para encerrar um aparelho só. Reativar em menos de 12 horas revalida o token antigo: se foi invasão, troque a senha antes.
- **Rever quando:** pedirem para ver as sessões abertas ou encerrar uma delas: aí é tabela de sessões.

### Limite de tentativas dentro da API, contado na memória

- **Em vez de:** limite no proxy, biblioteca `slowapi`, ou contagem em Redis ou tabela.
- **Motivo:** o que protege senha depende do que só a API sabe: o e-mail digitado e o usuário logado. O proxy vê o IP, que num escritório é o mesmo para todos. Na `slowapi`, a função que escolhe a chave recebe só o `Request`, sem o body validado: o limite por e-mail continuaria sendo código nosso. Rota nova já nasce com o limite geral, e a sensível mostra o dela no decorator. Contar em tabela transformaria toda leitura em gravação; Redis é mais um serviço que, fora do ar, trava o login ou o deixa sem limite.
- **Custo:** reiniciar zera a contagem, e com N processos cada limite vale N vezes. A janela de 15 minutos é fixa: na virada cabem dois limites seguidos. Pedido recusado ainda ocupa a API, então isto não segura ataque de volume.
- **Número sem medição:** o geral é 3000 por IP a cada 15 minutos, 200 por minuto. Com 20 pessoas no mesmo escritório, são 10 por minuto para cada uma. A tela de funil vai mostrar se basta.
- **Rever quando:** for subir um segundo processo, ou uma segunda tarefa no ECS: troque por Redis antes.

### Lista por `limit` e `offset`, e o corpo é só a lista

- **Em vez de:** cursor, ou corpo `{items, total}`.
- **Motivo:** tabela de CRM ordena por qualquer coluna e pula direto para a página 7. Offset faz os dois; cursor não pula página e pede uma chave para cada ordenação. O total só será contado quando uma tela pedir, porque o `count(*)` custou 15 ms, e vai em cabeçalho, sem quebrar quem já lê o corpo.
- **Custo:** página funda é lenta, porque o banco lê e descarta o que pulou: 0,04 ms no começo, 4 ms no item 10 mil, 44 ms no 100 mil. Registro criado ou excluído entre uma página e outra faz linha repetir ou sumir.
- **Rever quando:** a lista for rolagem sem fim. `history` já nasce com cursor: cresce sempre e recebe linha no topo o tempo todo.

### Testes em SQLite, e em Postgres só o que o SQLite não prova

- **Em vez de:** tudo em Postgres, como previa o `stack.txt`.
- **Motivo:** rodam em qualquer máquina, sem Docker. Velocidade pesa pouco: os mesmos 78 testes somaram 34 s em SQLite e uns 50 s em Postgres, mais 8 s para subir o container.
- **Custo:** o que só o Postgres mostra passa em silêncio até alguém escrever o teste em `tests/test_postgres.py`. Já escaparam assim id grande demais, `\u0000`, deadlock ao excluir usuário e edição simultânea, todos com 500.
- **Rever quando:** agora. Em aberto recomenda a suíte inteira em Postgres no CI.

### `Lead` é o negócio e `Contact` é a pessoa, como no Kommo

- **Em vez de:** modelo Salesforce, em que o lead é a pessoa e a conversão o transforma em conta, contato e oportunidade.
- **Motivo:** a mesma pessoa volta a comprar. Com o negócio separado dela, cada compra é um card novo, e nome e telefone ficam num lugar só. O card nasce no funil e anda, sem conversão copiando dados.
- **Custo:** `Lead` aqui não é o que o mercado chama de lead, e confunde quem vem de outro CRM. Um negócio tem uma pessoa só, e contatos da mesma empresa-cliente não se agrupam: venda entre empresas fica mal representada.
- **Rever quando:** o primeiro cliente vender para empresas. Entra uma tabela de empresa-cliente com FK opcional em `contacts` e `leads`, sem reescrever o que existe.

### Tarefa, histórico e tag ligam a lead ou contato por duas FKs e um CHECK

- **Em vez de:** um par genérico `entity_type` e `entity_id`.
- **Motivo:** com FK, o banco recusa tarefa de lead que não existe e apaga as tarefas junto com ele. No par genérico, o banco não sabe de que tabela é o id, e cada exclusão depende de a API lembrar de limpar.
- **Custo:** cada novo tipo de alvo pede coluna, índice e troca do CHECK nas três tabelas.
- **Rever quando:** os alvos passarem de quatro ou cinco.

### Campo personalizado em `jsonb`, validado pela API *(proposta)*

- **Em vez de:** uma linha por valor numa tabela genérica, ou uma coluna nova por campo.
- **Motivo:** um lead com 10 campos vem numa linha só, e o cliente cria campo sem migration. Na tabela genérica seriam 10 linhas a mais por lead, e um JOIN para cada campo do filtro. Tipo e obrigatoriedade são conferidos num lugar só, `custom_fields/service.py`, ao gravar: valor sem tipo só se corrige adivinhando.
- **Custo:** o banco não garante tipo nem obrigatoriedade. O índice GIN acha valor igual, não faixa (`maior que 1000`). O índice ocupa espaço mesmo sem valor nenhum: 4,5 MB nos 300 mil contatos.
- **Rever quando:** filtrar por faixa virar rotina: índice próprio para aquele campo.

### Sessão do navegador em cookie `HttpOnly`

- **Em vez de:** token em `localStorage`, enviado pela própria tela.
- **Motivo:** qualquer script da página lê o `localStorage`, e com o token entra de outra máquina por até 12 horas. O React barra script escondido em texto, como o nome de um lead, mas não uma biblioteca npm comprometida. O cookie `HttpOnly` nenhum script lê: o malicioso só age enquanto a aba está aberta. A [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html) também recomenda não guardar sessão em `localStorage`.
- **Custo:** o navegador manda o cookie sozinho, até em pedido disparado por outro site. Por isso ele é `SameSite=Strict`, e a API só grava com cookie quando o `Origin` é o de `APP_URL`: com o endereço errado nessa variável, toda gravação é recusada. A tela não enxerga a sessão: pergunta a `GET /users/me` se há alguém logado, e sair vira uma rota. Exige HTTPS, e tela e API no mesmo endereço. Integração, como o n8n, continua com o token no cabeçalho.
- **Rever quando:** tela e API precisarem de endereços diferentes.

### O quadro do funil tem rota própria, na mesma API

- **Em vez de:** um backend for frontend, em serviço separado, ou `GET /leads` devolver tudo.
- **Motivo:** o quadro precisa de contato, responsável, tags, próxima tarefa e total por etapa. Pelas rotas de cadastro são dezenas de chamadas, uma por lead só para as tags, e o escritório inteiro divide o limite de 3.000 por IP a cada 15 minutos. Um serviço separado faria essas mesmas chamadas, a 1,3 ms cada, para juntar o que o banco junta em 0,21 ms. E em `GET /leads`, a integração que só quer a lista pagaria por tudo isso.
- **Custo:** é uma rota que só serve a uma tela: mudou o card, muda a API.
- **Rever quando:** houver outro front, como um aplicativo, ou dado vindo de outro sistema.

### Usuário desligado é desativado, não excluído

- **Em vez de:** excluir e deixar os registros sem responsável.
- **Motivo:** contato, tarefa e histórico guardam quem responde e quem fez; excluir apagaria essa informação. O desativado não faz mais nada: não entra, a sessão aberta cai e o link de senha é recusado. `tests/test_main.py` confere toda rota, inclusive a de módulo novo.
- **Custo:** o e-mail continua ocupado: quem volta é reativado, não cadastrado de novo. Os dados pessoais ficam, e um pedido de exclusão (LGPD) vai exigir anonimizar à mão.
- **Rever quando:** chegar o primeiro pedido desses.

## Regras de negócio

| Regra | Motivo | Custo aceito |
|---|---|---|
| Nome de empresa é único sem diferenciar maiúscula, por índice em `lower(name)` | `EMPRESA` e `Empresa` são o mesmo cliente, e duas contas dividiriam os dados dele. No banco, a regra vale até para dois pedidos ao mesmo tempo, e o nome fica como foi digitado | Acento ainda diferencia: `Acao` e `Ação` são duas empresas |
| E-mail é gravado em minúscula (`Email`, de `app/core/types.py`) e não se repete entre contatos da mesma empresa | É o único campo que identifica a pessoa: nome tem homônimo e telefone é texto livre. Travar agora é possível; com repetidos já gravados, seria preciso limpar antes | Duas pessoas não dividem um `financeiro@cliente.com`: a segunda fica sem e-mail |
| E-mail de usuário é único no sistema inteiro, não por empresa | O login pede só e-mail e senha: com o mesmo e-mail em duas empresas, não daria para saber em qual entrar | Quem trabalha para duas empresas precisa de dois e-mails |
| Telefone de contato é texto livre | O cadastro não trava por formato: cabe ramal, número de fora do país e recado | Não dá para achar repetido por telefone, e ligar ao WhatsApp vai exigir normalizar o que já foi gravado |
| `responsible_user_id` do body tem de ser de usuário ativo (`assert_responsible`, 400). O que já era de quem saiu continua com ele até alguém trocar | Quem está desativado não entra, e ninguém cuidaria do registro. Recusar a desativação até transferir tudo deixaria o acesso aberto nesse tempo | Nenhuma lista mostra hoje o que ficou com quem saiu |
| Excluir contato apaga as tarefas dele | Tarefa exige lead ou contato (`ck_tasks_target`), e recusar a exclusão obrigaria a apagar uma por uma | É definitivo, sem lixeira |
| Funil tem favoritos fixados no topo (`is_pinned`), vários por empresa, sem um principal | Uma empresa usa mais de um funil no dia a dia, e um principal único só serviria a um deles | Lead que chegar por formulário não tem funil padrão: vai ter de dizer qual |
| Funil nasce com as etapas `Novo` (`#3b82f6`), `Ganho` (`#16a34a`) e `Perdido` (`#dc2626`). O admin cria, renomeia, recolore e apaga etapas | `Novo` serve para qualquer venda; `Contato inicial`, o nome do Kommo, supõe que alguém já respondeu o lead. As três cores passam de 3:1 de contraste no tema claro e no escuro | Três etapas raramente bastam: quase todo admin vai editar o funil antes de usar |
| `Ganho` e `Perdido` mudam de nome e de cor, mas não são apagadas nem mudam de `type`. Toda etapa criada é `open`, e a última `open` não é apagada (400). A primeira `open` na ordem é a de entrada | Todo funil sempre tem como receber e como fechar um lead, e `closed_at` quer dizer o mesmo em todos. Trocar qual etapa é o ganho obrigaria a preencher ou limpar em massa a data dos leads das duas, e mudaria número de mês passado. No [Kommo](https://developers.kommo.com/reference/leads-pipelines-and-stages) as duas também são etapas de sistema | Não há dois tipos de ganho: quem precisa separar usa tag ou campo personalizado |
| Funil ou etapa com lead não é excluído (409). Funil sem lead leva as etapas junto | Escolher para onde vão os leads é regra própria, com um evento de histórico por lead, e pode entrar depois sem quebrar quem já usa a rota. Arquivar pediria uma coluna, e toda lista de funil e de lead teria de decidir se mostra os arquivados | Não há mover em massa: etapa com 200 leads é esvaziada um por um, e funil com negócio fechado não sai da lista. Rever quando o primeiro admin esbarrar nisso |
| Empresa nasce sem funil; o admin cria o primeiro | As três etapas iniciais não bastam, então o admin abriria a tela do funil de qualquer jeito. Criar junto ligaria um registro à empresa recém-criada, e `DELETE /companies` só funciona com ela vazia | Até existir um funil ninguém cadastra lead, e a tela tem de dizer isso |
| A ordem das etapas, e a dos funis, é gravada numa chamada só, com a lista de ids na ordem nova. `Ganho` e `Perdido` ficam sempre no fim | Com PATCH no `sort` de cada linha, levar uma etapa do fim para o começo são várias chamadas, e uma falha no meio deixa a ordem embaralhada. Lista com id faltando ou sobrando é recusada (400): alguém criou ou apagou uma etapa enquanto a tela estava aberta | Rota fora do CRUD. Com dois admins reordenando ao mesmo tempo, vale o último inteiro, porque `reorder` trava as linhas: sem a trava, em 150 de 150 rodadas a ordem final não era a de nenhum dos dois |
| Etapa tem rota própria, `/pipeline_stages`, com o funil em `pipeline_id` *(proposta)* | O id da etapa já é único: em `/pipelines/{id}/stages/{id}`, cada rota teria de conferir se os dois combinam. E mantém um nome só por módulo (Convenções) | A URL não diz de que funil é a etapa, e listar exige `?pipeline_id=` |
| Mover lead de etapa é `PATCH /leads/{id}` com `stage_id`. Avançar para a próxima é botão na tela, sem endpoint `advance` | Arrastar, avançar e salvar o formulário usam o mesmo caminho, e nome e etapa mudam num commit só; com rota própria seriam duas chamadas, e a segunda pode falhar. "Avance" repetido por clique duplo ou falha de rede pula duas etapas; "vá para a etapa 5" repetido não muda nada. Da última `open` o botão não avança: ganho e perdido são escolha explícita | Quem usa a API sem tela (n8n, agente de IA) consulta as etapas para saber a próxima. Rever quando houver um: o endpoint recebe a etapa atual e recusa se o lead já saiu dela |
| Reabrir um lead limpa `closed_at` e `loss_reason_id`. Passar de `won` para `lost`, ou o contrário, grava data nova, e só lead em `lost` tem motivo | Lead aberto com data de fechamento entraria na conta de fechados do mês, e toda consulta teria de olhar também a etapa. A data e o motivo antigos ficam no evento `stage_changed` do histórico | Saber que um lead já foi perdido antes exige abrir o histórico dele |
| `price` é nulo até alguém informar o valor | Quando o lead entra, quase nunca se sabe. Zero se confundiria com grátis e puxaria a média para baixo; obrigatório faria digitar qualquer número, que entra na soma como verdade. `SUM` e `AVG` ignoram nulo | A tela trata lead com e sem valor, e a soma da etapa não mostra quantos ficaram de fora |
| Excluir contato que tem lead é recusado (409) | Deixar o lead sem contato apagaria com quem foi a venda, sem volta. Apagar os leads junto sumiria com receita já fechada, num clique | Pedido de exclusão (LGPD) exige antes trocar o contato dos negócios ou apagá-los |
| Dentro da etapa, o lead mais novo vem primeiro, pelo `id`, que não empata | Ordem previsível, sem gravar nada a mais. Posição livre pediria uma coluna e uma gravação por arrasto, numa ordem só para a empresa: um vendedor desfaz a do outro. Por `updated_at`, lead em plena conversa pareceria parado, porque comentário e tarefa não mexem nessa data | O vendedor não prioriza arrastando dentro da etapa. Rever se pedirem: a coluna entra depois, preenchida pela ordem de criação |
| O quadro do funil vem numa chamada: as etapas, com quantidade e soma, e os 20 primeiros cards de cada uma, com nome, valor, contato, responsável, tags e próxima tarefa. Rolar a coluna busca os 20 seguintes ao último card visto. Filtra por responsável e por uma tag, e os totais acompanham *(filtros e tamanho da página são proposta)* | O vendedor trabalha nos leads dele, e sem filtro a tag só enfeita. Com número de página, arrastar um card faria outro se repetir ou sumir da lista | Sem busca por texto, período nem escolha de ordem: achar um lead é trabalho da busca, e período, de relatório. `Ganho` e `Perdido` somam desde sempre |
| A lista de contatos vem do mais novo para o mais antigo, pelo `id` | Quem acabou de cadastrar vê o contato no topo; na ordem contrária, ele caía na última página. Por nome, sumiria no meio da lista | Contato criado enquanto alguém passa as páginas empurra a lista, e a última linha de uma página se repete na seguinte. Empresa grande sem cadastro recente espera o banco passar pelos contatos mais novos das outras: 27 ms com 200 mil deles |
| A busca de contatos alcança nome, telefone e e-mail; a de leads, o nome do lead e o do contato. Ignora acento e maiúscula, e o telefone é achado pelos números | Quem atende tem na mão um número ou um nome incompleto: só pelo nome, não acha quem está ligando. Telefone é texto livre, e comparar só os números acha o mesmo contato escrito de outro jeito. Sem busca, escolher o contato de um lead seria rolar a lista inteira | Pede índice próprio, que pesa em cada cadastro de contato. Campo personalizado, comentário e tarefa ficam fora da busca |
| Editar lead trava a linha antes de calcular `closed_at` e motivo, com `FOR NO KEY UPDATE` *(proposta)* | Sem trava, um pedido que fecha e outro que move ao mesmo tempo deixam o lead aberto, com data e motivo. `FOR UPDATE` barraria também quem só confere a FK: mover o lead enquanto alguém exclui o funil deu deadlock em 39 de 40 rodadas, contra 0 de 225 | Dois PATCH no mesmo lead passam um de cada vez |
| Filtrar lead por funil ou por responsável, e tarefa de um responsável sem pedir só as abertas, não tem índice próprio *(proposta)* | O pior caso levou 16 ms nos leads e 33 ms nas tarefas, e cada índice a mais pesa em toda gravação | Rever se uma tela usar o filtro o tempo todo |
| Concluir tarefa não exige `result`, que é nulo até alguém escrever | Concluir é um clique. Obrigatório, quem conclui 20 tarefas escreveria 20 textos, e "ok" não informa nada | Parte das tarefas concluídas não diz no que deu |
| `due_at` é gravado em UTC. Sem fuso, em número ou fora dos anos 1 a 9999: 422 *(proposta)* | O Pydantic lê número como segundos desde 1970, e `"20261231"` virava 23/08/1970. Uma data no ano 10000 era gravada e derrubava a lista da empresa inteira | Integração que manda timestamp Unix converte antes |
| Resultado de tarefa em branco é recusado: sem resultado é só `null` *(proposta)* | Com vazio e nulo valendo o mesmo, todo filtro trataria os dois | A tela manda `null` ao limpar o campo |
| Tarefa pode passar para outro lead ou contato pelo PATCH: mandar um limpa o outro | Corrigir o alvo errado sem apagar e redigitar. Limpar o outro na mesma gravação cumpre `ck_tasks_target` sem a tela precisar saber qual estava preenchido | A tarefa some da lista do lead antigo, e só o histórico dele diz para onde ela foi |
| Tag é posta e tirada uma a uma, com `POST /taggings` e `DELETE /taggings/{id}` | Com a lista inteira, quem salva por último apaga, sem aviso, a tag que o colega acabou de pôr. Uma a uma, as duas valem, e o unique recusa vínculo repetido (409) | Criar lead já com 3 tags são 4 chamadas, e a tela precisa do id do vínculo para tirar a tag |
| `POST /taggings` procura o vínculo antes de gravar *(proposta)* | Vínculo repetido e tag excluída no meio do pedido dão o mesmo erro de integridade, e a mensagem precisa separar os dois. Ler a classe do erro do Postgres em `commit_or_409` mudaria o helper de todos os módulos, e os testes em SQLite não cobririam | Uma consulta a mais por vínculo. De dois pedidos iguais no mesmo instante, o segundo recebe a mensagem geral, embora a tag tenha entrado |
| Lead novo recebe a etapa ou o funil, um dos dois. Com o funil, entra na primeira etapa aberta; com a etapa, o funil é o dela *(proposta)* | Pedir os dois deixaria mandar etapa de um funil com o id de outro. O quadro já sabe a etapa; formulário e n8n só sabem o funil, e o admin pode trocar a etapa de entrada sem quebrar a integração | Dois jeitos de criar; mandar os dois, ou nenhum, dá 422 |
| Só admin cria, edita e exclui tag. Qualquer usuário põe e tira tag de lead e contato | Tag é vocabulário da empresa: com cada vendedor criando a sua, `quente`, `lead quente` e `muito quente` viram três tags para a mesma coisa, e o filtro deixa de servir | Vendedor que precisa de uma tag nova espera o admin |
| Excluir tag tira ela de todos os leads e contatos | Recusar a que está em uso (409) travaria para sempre uma tag posta em 500 leads, porque não há tirar em massa. O risco de apagar por engano fica com o admin, o único que exclui | É definitivo: o histórico diz quem excluiu, mas não em quais leads ela estava |
| Nome de tag e de motivo de perda é único na empresa sem diferenciar maiúscula, por índice em `company_id` e `lower(name)` | `Preço` e `preço` são o mesmo motivo, e separados dividem filtro e contagem. É a mesma regra do nome de empresa | A migration falha se já houver nome repetido: é preciso juntar antes. Acento ainda diferencia |
| Comentário não é editado nem excluído por ninguém da empresa: só o superadmin mexe, pelas rotas. Evento automático nunca muda | Quem assume o lead lê o que foi dito na época. Se o autor pudesse excluir, apagaria a promessa que fez ao cliente depois de um problema. CPF ou senha colados por engano saem pelo superadmin, sem abrir o banco | Corrigir um erro de digitação é escrever outro comentário, e tirar dado sensível depende de pedir ao superadmin |
| O histórico grava sozinho: mudança de etapa, de valor, de responsável e de contato do lead, tarefa concluída, e lead ou contato criado | `tasks` só guarda que a tarefa está concluída, e lead e contato só guardam o responsável: sem o evento, quando foi, quem concluiu e quem cadastrou se perdem, e não dá para recuperar. Trocar o contato muda com quem é o negócio, e é obrigatório antes de excluir um contato que tem lead | Tag posta ou tirada, e correção de nome, telefone ou e-mail, não deixam rastro. Registrar todo campo encheria a linha do tempo e guardaria o telefone antigo depois de corrigido |
| Mudança de configuração (funil, etapa, tag, motivo de perda, campo personalizado) fica no histórico da empresa: quem, quando, antes e depois. Só admin vê | Excluir tag ou campo apaga dado de todos os leads, e renomear etapa ou motivo muda o que os antigos mostram: sem registro, ninguém sabe quem foi. Vai em `history`, num evento sem lead nem contato, que continua lá quando o registro é excluído. Uma tabela só de auditoria repetiria autor, data, paginação e rota | O CHECK de `history` deixa de exigir alvo nesse tipo de evento |
| Tarefa excluída fica na linha do tempo do lead ou contato: quem excluiu, quando e o que ela era | Qualquer usuário exclui tarefa: sem o evento, uma atrasada some e ninguém sabe que existiu. Exigir admin, como em lead e contato, travaria apagar uma tarefa criada errada no dia a dia | Toda tarefa criada por engano e apagada deixa uma linha |
| Mudar o prazo, o responsável ou o lead ou contato de uma tarefa fica na linha do tempo: um evento por edição, só com o que mudou, antes e depois. Trocou de lead ou contato, aparece nos dois | Adiar esconde um atraso tanto quanto excluir. Registrar só a exclusão, ou só o prazo, deixaria passar a tarefa atrasada para outro vendedor ou outro lead sem rastro | Quem adia muita tarefa alonga a linha do tempo. Mudar o texto ou o tipo, reabrir, e escrever o resultado depois de concluir continuam sem rastro |
| Mudança de cargo e de acesso (`is_active`) de um usuário fica no histórico da empresa. Criar e excluir usuário também | `users` só guarda o cargo de agora: não dá para saber quem deu acesso de admin a alguém, nem quando. Quem já é criado como admin chega ao mesmo lugar sem passar por mudança de cargo | Conta de superadmin não é de empresa nenhuma, então a mudança dela não aparece. Troca de nome, e-mail e senha continua sem rastro |
| Só admin exclui lead e contato, e a exclusão fica no histórico da empresa: quem, quando, nome e valor | Comentário não pode ser apagado, mas excluir o lead levava todos embora, num clique de qualquer vendedor. Com lixeira nada se perderia, mas toda consulta teria de ignorar os excluídos, e a que esquecesse mostraria lead apagado | Vendedor que cadastrou errado pede ao admin, e os comentários daquele lead somem de qualquer jeito. O nome do contato excluído continua no histórico: num pedido de exclusão (LGPD), é preciso apagar o evento à mão |
| O histórico é gravado num ponto só, quando a sessão grava (`after_flush`), e não em cada rota *(proposta)* | São cerca de 25 rotas de gravação: com uma chamada em cada uma, a que esquecer deixa um buraco que ninguém percebe. No evento da sessão, rota nova já entra, e um teste cobra que todo model novo seja acompanhado ou deixado de fora de propósito. Trigger no banco pegaria até SQL manual, mas não roda no SQLite dos testes e precisaria receber o usuário pela conexão | É código que roda sem aparecer na rota. `update()` e `delete()` em massa e `ON DELETE CASCADE` passam por fora: quem usar grava o evento à mão. Cada evento soma de 1 a 3,5 ms a um PATCH de lead, que leva 9 ms |
| PATCH e DELETE das tabelas com histórico travam a linha, e criar etapa trava o funil *(proposta)* | O valor de antes sai do que foi lido: sem trava, dois pedidos juntos gravam um antes errado, ou duas exclusões. Numa cópia sem as travas foram 23 falhas em 7,8 mil pedidos misturados; com elas, nenhuma em 32 mil | O segundo pedido espera o primeiro. Concluir uma tarefa no instante em que excluem o lead dela dá 409 para um dos dois, depois de 1 s |
| Reordenar grava um evento por registro que mudou de posição *(proposta)* | Cada registro já gera o seu pelo mesmo caminho das outras edições. Um evento só, com a lista inteira, pediria tratar a ordem à parte | Levar uma etapa do fim para o começo de um funil de 8 põe 8 linhas na lista do admin |
| Trocar só o motivo de um lead perdido também grava `stage_changed` *(proposta)* | Reescrever por que um negócio foi perdido muda a contagem por motivo, e sem evento ninguém veria | O evento fala de etapa, e ela é a mesma dos dois lados: a tela mostra só o motivo |
| Autor de algum evento não é excluído, só desativado. Empresa com histórico não é excluída *(proposta)* | Sem o autor, o histórico deixa de responder quem fez | Quase todo usuário só pode ser desativado, e empresa que já teve um usuário ou um funil só sai pelo banco |
| Comentário tem até 5000 caracteres *(proposta)* | Uma página de 200 comentários no limite dá 1 MB. Sem limite, um texto colado pesaria toda vez que alguém abrisse o lead | Texto maior vira dois comentários |
| O evento guarda o nome junto do id: funil, etapa, responsável, contato, motivo de perda *(proposta)* | Etapa e motivo podem ser renomeados ou excluídos depois: só com o id, o histórico mostraria o nome novo, ou nenhum | O nome se repete em cada evento, e renomear não corrige os antigos |
| Campo personalizado não tem `code`: a chave no jsonb é o `id` do campo, como em `{"12": "Google"}` | O id não muda nem se repete: renomear o campo não toca em lead nenhum, e campo novo não herda valor de um excluído com o mesmo nome. Gerar `code` a partir do nome pediria tratar acento e repetição, e campo renomeado seguiria com o nome velho na API | No banco e na API o campo é um número: toda integração, como o n8n, busca a definição em `/custom_fields` antes de ler ou gravar |
| Nome de campo personalizado não se repete na mesma entidade da empresa, nem o de opção no mesmo campo, sem diferenciar maiúscula | Sem `code`, quem integra acha o campo e a opção pelo nome: com dois `Origem`, o n8n não sabe em qual gravar | Dois campos parecidos precisam de nomes diferentes, como `Origem do lead` e `Origem da indicação`. Lead e contato podem ter cada um o seu `Origem` |
| Em `select` e `multiselect`, o registro guarda o `id` da opção, e `options` é `[{"id": 1, "name": "Indicação"}]` | Corrigir o nome da opção vale na hora para todos. Com o texto gravado, os antigos ficariam com o nome velho, e o filtro separaria os dois. O `id` é sorteado, não contado *(essa parte é proposta)*: contado, o de uma opção excluída voltaria em outra, e a integração que guardou o antigo gravaria errado | O valor gravado só faz sentido com a definição do campo, e o id é um número comprido, sem ordem |
| Tirar uma opção do campo deixa sem valor quem a usava | É a mesma regra da tag e do campo excluídos. Recusar obrigaria a editar lead por lead, porque não há trocar em massa. Manter a opção só para os antigos pediria uma marca de inativa e dois casos em cada tela | É definitivo, e lead com campo obrigatório pode ficar sem valor |
| Excluir campo personalizado apaga o valor dele em todos os leads ou contatos, no mesmo commit. `type` não muda depois de criado | Valor sem definição não aparece em tela nenhuma, mas continua no banco, e um pedido de exclusão (LGPD) não estaria atendido. Recusar quando há valor travaria o campo para sempre, porque não há limpar em massa. E `abc` gravado como texto não vira número | É definitivo: um engano do admin perde a informação de todos. Com 100 mil leads preenchidos leva de 3 a 4 s, e quem edita um lead já limpo espera. Com 20 pessoas editando nesse tempo, as 15 conexões da API ficaram presas, e outra empresa esperou 3,4 s. Rever quando uma empresa chegar a centenas de milhares de leads: limpar em partes, em segundo plano |
| Quem grava valor de campo personalizado trava a definição com `FOR SHARE` até o commit, antes do lead ou contato *(proposta)* | Sem a trava, o valor entra depois da limpeza e fica lá para sempre: 21 em 3 mil pedidos misturados, contra nenhum em 12 mil. `FOR KEY SHARE`, mais leve, não barra a edição do campo | PATCH com valores faz 2 consultas a mais, uns 2 ms, e quem grava aquele campo espera a limpeza terminar |
| Uma limpeza por vez na empresa, travando a linha dela *(proposta)* | Duas ao mesmo tempo podem ler os leads em ordens diferentes, e dá deadlock | O segundo admin espera o primeiro, e renomear a empresa também |
| Até 100 opções por campo, com nome de até 100 caracteres *(proposta)* | A lista de opções vai inteira em cada resposta e em cada evento do histórico: 13 KB no limite | Lista maior, como a de cidades, não cabe |
| `url` só aceita `http` e `https`, e é gravada como o servidor a entendeu *(proposta)* | A tela põe o valor num link: `javascript:` rodaria código no navegador de quem clica, e `https:site.com` abriria como página do próprio CRM | `https://site.com` volta como `https://site.com/` |
| A lista de opções vai inteira no PATCH do campo *(proposta)* | Criar, renomear, tirar e reordenar são uma chamada só, e entra tudo ou nada | Admin com a página aberta há tempo tira, com os valores, a opção que outro acabou de criar: opção que falta na lista conta como excluída |
| Mudança de valor de campo personalizado não vira evento *(proposta)* | O evento guardaria o valor antigo, e excluir o campo ou a opção tem de apagar o valor de todos: ele continuaria no histórico | Não dá para saber quem trocou a origem de um lead, nem qual era |
| Campo `required` é cobrado ao criar, e valor que já existe não pode ser apagado. Registro anterior ao campo continua editável | Cobrar em toda edição faria arrastar um card antigo dar erro até alguém preencher. Só avisar faria do campo uma sugestão | "Obrigatório" não garante que todo lead tenha o valor, e integração que não manda o campo é recusada |
| Funil, etapas, motivos de perda, campos personalizados e tags: só admin grava. Contatos, leads, tarefas, vínculos de tag e comentários: qualquer usuário da empresa, menos excluir lead e contato *(proposta)* | Configuração muda o trabalho de todos; o registro do dia a dia não pode esperar o admin | Vendedor edita contato do colega, e correção de nome, telefone ou e-mail não deixa rastro |
| Superadmin usa todas as telas e escolhe a empresa num seletor no topo; na API, informa `company_id`. Os outros usam a própria empresa | Ele não pertence a nenhuma empresa, e adivinhar gravaria dado no cliente errado. Com o seletor, monta funil e campos do cliente sem um usuário lá dentro: como o e-mail é único no sistema, seria um e-mail novo por cliente. Só com as telas de empresas e usuários, todo ajuste iria pela API | Toda lista e todo cadastro da tela informam a empresa. Esquecido na empresa errada, ele muda o funil de outro cliente: a tela precisa mostrar sempre em qual está |
| Campo desconhecido no body é ignorado | Num deploy, tela nova e API antiga convivem: recusar travaria o formulário inteiro. Não há risco de gravar o que não devia, porque só campo declarado chega ao banco | Nome digitado errado num PATCH responde 200 sem mudar nada |
| Fase 1 sem automação, caixa de entrada, relatório nem permissão fina | Automação reage à mudança de etapa e relatório lê o histórico: os dois dependem de uma base que ainda muda. O histórico entra já, porque evento não gravado não se recupera | O CRM ainda não conversa com o cliente: WhatsApp e e-mail ficam fora |

## Convenções

| Convenção | Motivo | Custo aceito |
|---|---|---|
| Data e hora com fuso, `DateTime(timezone=True)` *(proposta)* | Guarda o instante, e cada navegador mostra a hora local. Sem fuso no JSON, o JavaScript lê o horário como local: 12:00 em UTC apareceria como 12:00 no Brasil, e não 9:00 | Data sem hora, como aniversário, não cabe: use `Date`. O SQLite perde o fuso, então teste que depende dele vai em Postgres |
| Enum é texto com CHECK e grava o valor (`call`) *(proposta)* | No enum nativo do Postgres não se remove valor, e o novo não pode ser usado na transação que o cria. Com CHECK, muda tudo numa migration, e SQL, API e tela falam a mesma palavra | Ocupa mais espaço que o nativo, e trocar o CHECK relê a tabela inteira |
| Um nome só por módulo na pasta, na rota, na feature e na chave do TanStack: `loss_reasons` *(proposta)* | Uma busca mostra banco, API e tela de uma vez, e renomear não deixa parte para trás | URL com sublinhado, quando o costume é hífen |
| Deadlock responde 409, mandando tentar de novo *(proposta)* | O Postgres desfaz um dos pedidos por inteiro, então repetir resolve, e com 500 a tela não saberia dizer isso. Evitar todo deadlock pediria travar tudo na mesma ordem em cada rota | Quem chama a API trata esse 409 também em rota que não grava nome nem FK |
| Índice de FK usada como filtro leva `company_id` logo depois dela: `(lead_id, company_id, due_at, id)` *(proposta)* | Depois de umas 10 repetições na mesma conexão, o Postgres passa a um plano genérico e, sem `company_id` ali, lia o índice da empresa inteira: de 0,6 para 5 ms nas tarefas de um lead, e de 0,95 para 10 ms nos leads de uma etapa. `tests/test_main.py` confere toda tabela com `company_id` | Os quatro índices de `tasks` somam 25 MB em 310 mil tarefas, e gravar uma passa de 0,61 para 0,65 ms. Os dois de `leads` passam de 6,6 para 9,3 MB cada |
| `relationship()` só para pai e filho que nascem no mesmo commit, como funil e etapas *(proposta)* | Com `flush` antes, para saber o id do pai, um erro de FK escapa de `commit_or_409` e vira 500 | Usado ao montar uma lista, faz uma consulta por linha |
| Node 26, no CI e na receita de telas | É a LTS atual, com suporte até 2029-04-30 ([calendário](https://github.com/nodejs/release)). A 22 sai de suporte em 2027-04-30, e trocar agora, sem tela nenhuma, não quebra nada: `npm ci` e `npm run build` passam nela | Quem tem Node mais antigo instala o 26 antes de mexer no frontend |
| shadcn/ui (Radix, preset Nova) sobre Tailwind *(proposta)* | O código do componente fica no repo, então o visual muda sem brigar com a biblioteca, e teclado e leitor de tela vêm prontos do Radix. MUI e Ant trazem aparência própria, difícil de desfazer | Correção não chega por `npm update`: é trazer e conferir à mão |
| `react-router` em modo declarativo *(proposta)* | Buscar dado já é do TanStack Query, com cache e erro; os outros modos têm loaders que fariam o mesmo trabalho de novo | A tela só começa a buscar depois de montar, e parâmetro de URL é texto sem tipo |
| Tela e API no mesmo endereço, com a API em `/api`; em desenvolvimento, pelo proxy do Vite *(proposta)* | Sem CORS, não há lista de origens para manter nem pedido `OPTIONS` extra, e um cookie de sessão funciona sem liberar envio entre sites | Em produção alguém tem de servir os dois juntos: ver Em aberto |

## Em aberto

Pergunte antes de escolher.

- **Suíte inteira em Postgres no CI.** **Recomendado:** sim. Os 78 testes que hoje rodam em SQLite passaram em Postgres sem mudar nada, e o CI já sobe o container. Custa uns 15 s por execução. Na máquina de cada um, continua o SQLite.
- Cor da marca (`--primary` fica neutro) e tema padrão, claro ou escuro.
- Como o frontend é servido em produção e quem atende `/api`. Com proxy na frente, o uvicorn precisa de `--forwarded-allow-ips`; sem isso todos chegam com o mesmo IP, dividem o limite geral, e a API inteira responde 429 para todo mundo. Resolver antes do primeiro deploy.

### Módulos parados

Nenhum hoje. Módulo que pede regra fora de `docs/database.md`, ou padrão que o repo ainda não tem, entra aqui numa tabela, com o que falta decidir, e não é implementado antes da decisão. Decidido, a linha sai e vira decisão acima.
