---
name: CRM SayHi
description: CRM de vendas estilo Kommo, usado o dia inteiro por vendedores
---

# Design System: CRM SayHi

<!-- SEED: escrito antes da primeira tela. Com ela pronta, rode /impeccable document para registrar o que existe. -->

## Overview

Ferramenta de trabalho. Quem vende passa o dia no funil: lead, contato e tarefa aparecem primeiro, a interface some. Densa, previsível, rápida de varrer. Tela nova parece irmã das que já existem.

Cor, raio e fonte têm valor só em `frontend/src/index.css` (tokens do shadcn). Aqui está como usar.

## Colors

| Uso | Classe |
|---|---|
| Fundo e texto | `bg-background`, `text-foreground` |
| Cartão; coluna do funil | `bg-card`; `bg-muted` |
| Texto de apoio | `text-muted-foreground` |
| Ação principal, uma por tela | `Button` padrão (`primary`) |
| Confirmar exclusão ou perda | `Button variant="destructive"`, só no botão que confirma |

- Nada de cor fixa do Tailwind (`bg-blue-600`, `text-neutral-500`) nem hex no JSX: quebram o tema escuro e a troca de marca.
- Exceção: cor gravada pelo usuário (tag, etapa do funil). Vai em `style`, como marca ao lado do nome, nunca como fundo do texto.
- Estado nunca só por cor: ganho, perdido e atrasado levam texto ou ícone.

## Typography

Fonte do preset (Geist). Quatro níveis, nada além:

| Nível | Classe |
|---|---|
| Título da página, um `h1` por tela | `text-xl font-semibold` |
| Título de seção ou cartão | `text-base font-medium` |
| Corpo, tabela, formulário | `text-sm` |
| Metadado (data, autor, contagem) | `text-xs text-muted-foreground` |

Valor e contagem em coluna: `text-right tabular-nums`.

## Layout

- Página: `flex flex-col gap-6 p-6`, com título à esquerda e ação principal à direita.
- Espaço: `gap-2` dentro do grupo, `gap-4` entre grupos, `gap-6` entre seções. Sem valor arbitrário (`p-[13px]`).
- Lista é `Table`. Cartão, só no funil.
- Funciona a partir de 375 px. Tabela e funil rolam dentro do próprio contêiner; a página não rola na horizontal.

## Elevation & Depth

Plano, separado por borda. Sombra só no que flutua: diálogo, menu, cartão sendo arrastado.

## Shapes

O raio vem do componente shadcn. Não some `rounded-*` por cima.

## Components

| Precisa de | Use |
|---|---|
| Criar ou editar até 6 campos | `Dialog` com formulário |
| Registro com histórico (lead, contato) | Página própria, com URL |
| Confirmar exclusão | `AlertDialog` que diz o que será apagado |
| Escolher em lista longa | `Combobox` |
| Ação na linha da tabela | `Button variant="ghost" size="sm"` com "Editar" e `aria-label="Editar Preço alto"` |
| Situação | `Badge` com texto |
| Avisar sucesso que a tela não mostra | `Sonner`. Erro fica ao lado do que falhou |

Toda área com dado tem quatro estados: carregando (`Skeleton` ou texto, com `role="status"`), vazio (o que é e como criar o primeiro), erro (mensagem e "Tentar de novo") e com dados. Botão que grava desabilita e muda o texto enquanto envia.

## Do's and Don'ts

### Do

- **Do** rotular botão com verbo e objeto: "Salvar lead", "Excluir contato". Na linha da tabela, só o verbo.
- **Do** escrever em pt-BR, só com a primeira letra maiúscula; no erro, dizer o que fazer.
- **Do** formatar com `Intl` em `pt-BR`: `R$ 1.500,00`, `22/12/2026 14:30`, no fuso do navegador.
- **Do** dar `label` a todo campo, `aria-label` a botão só com ícone e foco visível a tudo que recebe teclado.
- **Do** oferecer "Mover para" no menu do cartão, além de arrastar no funil.

### Don't

- **Don't** usar gradiente, vidro fosco, emoji como ícone ou animação decorativa.
- **Don't** abrir `Dialog` dentro de `Dialog`.
- **Don't** esconder no hover uma ação essencial.
