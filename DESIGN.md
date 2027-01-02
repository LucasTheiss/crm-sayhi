---
name: CRM SayHi
description: CRM de vendas estilo Kommo, usado o dia inteiro por vendedores
---

# Design System: CRM SayHi

## Overview

Ferramenta de trabalho. Quem vende passa o dia no funil: lead, contato e tarefa aparecem primeiro, a interface some. Densa, previsível, rápida de varrer. Tela nova parece irmã das que já existem.

**O amarelo só diz duas coisas: "você está aqui" (item ativo da navegação) e "faça isto" (ação principal).** Numa tela pronta são dois pontos amarelos, fora a logo. A cor que sobra é a do cliente: tag e etapa.

Cor, raio e fonte têm valor só em `frontend/src/index.css` (tokens do shadcn). Aqui está como usar.

## Colors

| Uso | Classe |
|---|---|
| Fundo e texto | `bg-background`, `text-foreground` |
| Cartão e tabela; coluna do funil | `bg-card`; `bg-muted` |
| Texto de apoio | `text-muted-foreground` |
| Ação principal, uma por tela | `Button` padrão (`primary`) |
| Confirmar exclusão ou perda | `Button variant="destructive"`, só no botão que confirma |
| Concluído; atrasado | `text-success`; `text-destructive` |

- Amarelo nunca é texto, ícone, borda nem opção marcada: dá 1,66:1 no branco. Use `foreground`. Componente novo do shadcn vem com `primary` nesses lugares.
- Mudou um valor, recalcule o contraste nos dois temas: texto 4,5:1, borda de campo e foco 3:1.
- Nada de cor fixa do Tailwind (`bg-blue-600`, `text-neutral-500`) nem hex no JSX: quebram o tema escuro e a troca de marca.
- Exceção: cor gravada pelo usuário (tag, etapa do funil). Vai em `style`, como marca ao lado do nome, nunca como fundo do texto. As opções estão em `features/tags/TagsPage.tsx`.
- Estado nunca só por cor: ganho, perdido, concluído e atrasado levam texto ou ícone.

## Typography

Figtree, a fonte da marca. Quatro níveis, nada além:

| Nível | Classe |
|---|---|
| Título da página, um `h1` por tela | `text-xl font-semibold` |
| Título de seção, cartão ou diálogo | `text-base font-medium` |
| Corpo, tabela, formulário | `text-sm` |
| Metadado (data, autor, contagem) e cabeçalho de tabela | `text-xs text-muted-foreground` |

Valor e contagem em coluna: `text-right tabular-nums`.

## Layout

- Espaço: `gap-2` dentro do grupo, `gap-4` entre grupos, `gap-6` entre seções. Sem valor arbitrário (`p-[13px]`). A margem da página é do `AppShell`.
- Ajustes para em `max-w-3xl`: tabela de poucas colunas esticada faz o olho perder a linha. Contatos, tarefas e funil usam a largura toda.
- Lista é tabela. Cartão, só no funil.
- Funciona a partir de 375 px. Tabela e funil rolam dentro do próprio contêiner; a página não rola na horizontal.
- Botão e campo têm 36 px com mouse e 44 px em tela de toque, acertados uma vez em `components/ui/`.

## Elevation & Depth

Plano, separado por borda. Sombra só no que flutua: diálogo, menu, cartão sendo arrastado.

## Shapes

O raio vem do componente shadcn. Não some `rounded-*` por cima.

## Components

| Precisa de | Use |
|---|---|
| Título, linha de apoio e ação da tela | `PageHeader` |
| Lista | `DataTable`; se passa de 200 linhas, `Pagination` em volta |
| Criar ou editar até 6 campos | `FormDialog` com `TextField`; fora de diálogo, `Form` |
| Escolher em lista curta (responsável, papel) | `SelectField`, o `<select>` do navegador com a aparência dos campos |
| Registro com histórico (lead, contato) | Página própria, com URL |
| Confirmar exclusão | `ConfirmDelete`, que diz a consequência |
| Ação na linha da tabela | `RowButton`: à vista, "Editar"; para leitor de tela, "Editar Preço alto" |
| Botão que chama a API fora de formulário | `PendingButton` |
| Página sem sessão | `AuthPage`, único lugar com a logo inteira |

Ainda sem tela que use, e por isso fora do código: `Combobox` para escolher em lista longa, `Badge` com texto para situação, `Sonner` para avisar sucesso que a tela não mostra. Erro fica ao lado do que falhou.

Toda área com dado tem quatro estados: carregando, vazio (o que é e como criar o primeiro), erro (mensagem e "Tentar de novo") e com dados. Carregando é sempre `Skeleton` com a forma do que vai chegar, na mesma altura, para nada pular; título, cabeçalho e botão já aparecem de verdade.

## Do's and Don'ts

### Do

- **Do** rotular botão com verbo e objeto: "Salvar lead", "Excluir contato". Na linha da tabela, só o verbo.
- **Do** escrever em pt-BR, só com a primeira letra maiúscula; no erro, dizer o que fazer.
- **Do** formatar com `Intl` em `pt-BR`: `R$ 1.500,00`, `22/12/2026 14:30`, no fuso do navegador.
- **Do** dar `label` a todo campo, `aria-label` a botão só com ícone e foco visível a tudo que recebe teclado.
- **Do** mostrar nome longo inteiro, em mais de uma linha: cortado, dois parecidos viram iguais.
- **Do** oferecer "Mover para" no menu do cartão, além de arrastar no funil.

### Don't

- **Don't** usar gradiente, vidro fosco, emoji como ícone ou animação decorativa.
- **Don't** abrir `Dialog` dentro de `Dialog`.
- **Don't** esconder no hover uma ação essencial.
- **Don't** pôr `disabled` no botão que grava: ele perde o foco no meio. `PendingButton` resolve.
