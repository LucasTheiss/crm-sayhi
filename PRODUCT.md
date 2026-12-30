# Product

<!-- impeccable:product-schema 1 -->
<!-- Títulos em inglês porque a skill impeccable procura por eles. **[decidir]** é o que ninguém respondeu ainda: pergunte, não invente. -->

## Platform

web

## Users

Pequena empresa de serviço. Muitas pessoas vêm do Kommo ou de planilha.

- **Vendedor** (`role="user"`): cuida de leads, contatos e tarefas o dia inteiro, quase sempre num computador de recepção ou escritório claro; às vezes no celular.
- **Gestor** (`role="admin"` com empresa): faz o mesmo e configura funil, tags, motivos de perda, campos personalizados e usuários.
- **SayHi** (superadmin, sem empresa): cria empresas e, com uma delas escolhida no topo, usa as mesmas telas do gestor.

## Product Purpose

CRM de vendas no estilo do Kommo. O negócio (lead) nasce num funil, anda por etapas até ganho ou perdido e leva junto o contato, as tarefas, as tags e o histórico.

O que conta como sucesso: **[decidir]**.

## Positioning

O que a SayHi oferece e o Kommo não: **[decidir]**.

## Operating Context

- Fica aberto o dia inteiro. O CRM ainda não conversa com o cliente: WhatsApp e e-mail ficam fora da fase 1.
- Várias pessoas da mesma empresa usam ao mesmo tempo e mexem nos mesmos registros.
- Integração, como o n8n, lê e grava pela mesma API, com token.
- Uma empresa nunca vê dado de outra.

## Capabilities and Constraints

- Fase 1: funis e etapas, leads, contatos, tarefas, tags, motivos de perda, campos personalizados, histórico, usuários e empresas. Fora dela: automação, caixa de entrada, relatório e permissão fina.
- Só o gestor mexe em configuração e exclui lead ou contato. As outras permissões estão em `docs/decisions.md`.
- Exclusão é definitiva, sem lixeira. Usuário que sai é desativado.
- Lista vem em páginas de 50, até 200 por vez, sem o total.
- Só português do Brasil.

Um nome por coisa, igual ao do backend:

| Nome | O que é |
|---|---|
| Lead | O negócio que anda no funil, não a pessoa |
| Contato | A pessoa |
| Funil, etapa | O caminho da venda, e cada coluna dele |
| Tarefa | O que fazer, com prazo e responsável |
| Tag | Etiqueta de lead ou contato, do vocabulário da empresa |
| Motivo de perda | Por que o lead foi perdido |
| Campo personalizado | Campo que o gestor acrescenta em lead ou contato |

## Brand Commitments

- Nome: SayHi. Logo: a palavra "Say" e a mão com o "Hi", vetorizada de um JPEG; o desenho final ainda vai ser revisado.
- Amarelo e fonte Figtree, os mesmos do site. O uso de cada um está em `DESIGN.md`.
- Frase curta, sem termo técnico.

## Evidence on Hand

Nenhum depoimento, número de cliente, preço nem caso no repositório: não invente. Dado de teste é sempre fictício.

## Product Principles

1. Padrão conhecido vale mais que invenção: quem usa já conhece Kommo e planilha.
2. Pedir só o que a pessoa sabe na hora. Valor do lead e resultado da tarefa ficam vazios até alguém informar.
3. O que muda uma venda ou a configuração deixa rastro: quem, quando, antes e depois.
4. Salvar manda só o que a pessoa mudou, para não desfazer o que um colega fez.
5. A tela esconde o que a pessoa não pode fazer; quem protege é a API.

## Accessibility & Inclusion

- Tudo funciona só com teclado, com foco visível, e com leitor de tela.
- Contraste de 4,5:1 no texto e 3:1 em campo, foco e marca de cor. Estado nunca só por cor.
- Funciona a partir de 375 px de largura, no tema claro e no escuro. Quem pede menos movimento não vê animação.
- Norma a cumprir por contrato: **[decidir]**.
