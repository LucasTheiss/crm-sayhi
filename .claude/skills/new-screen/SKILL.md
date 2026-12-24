---
name: new-screen
description: Cria ou altera tela do frontend React no padrão do CRM, com rota, chamada à API, formulário, estados e conferência no navegador. Use para página, formulário, tabela, modal, kanban, login ou qualquer interface em frontend/.
---

# Tela do frontend

Entrega: tela ligada à API real, com os quatro estados e conferida no navegador, igual ao exemplo `tags` abaixo.

## Passos

1. **Setup.** Não existe `frontend/components.json`? Faça `setup.md` (nesta pasta) antes.
2. **Contrato.** Leia `view.py` e `controller.py` do módulo em `app/modules/<plural>/`. Falta rota: faça a API primeiro, com `new-module`. Não simule dado.
3. **Desenho.** Siga `DESIGN.md`. Com o plugin impeccable, use `/impeccable shape <tela>` em tela nova; sem `PRODUCT.md`, ele entrevista o usuário antes.
4. **Dados** em `features/<plural>/api.ts`.
5. **Componentes** em `features/<plural>/`. Falta um do shadcn: `npx shadcn@latest add <nome>`.
6. **Rota** em `App.tsx`.
7. **Olhe no navegador**, com a API no ar, em 375 px e 1280 px: carregando, vazio, erro, com dados, e o fluxo inteiro só pelo teclado. Sem navegador disponível, diga no resumo que a tela não foi vista.
8. **Termine** pela rotina do `AGENTS.md`: gate (`npm run build`), commit, revisão, resposta.

## Exemplo: `tags`

`features/tags/api.ts`

```ts
import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { api } from "@/lib/api";

const tag = z.object({ id: z.number(), name: z.string(), color: z.string() });

// mesmos limites de TagCreate em app/modules/tags/view.py
export const tagInput = z.object({
  name: z.string().min(1, "Informe o nome").max(100, "Use até 100 caracteres"),
  color: z.string().regex(/^#[0-9a-f]{6}$/i, "Use uma cor como #ff0000"),
});
export type TagInput = z.infer<typeof tagInput>;

export const tagsQuery = queryOptions({
  queryKey: ["tags"],
  queryFn: () => api(z.array(tag), "/tags?limit=200"), // sem limit vêm só 50
});

export function useCreateTag() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: TagInput) => api(tag, "/tags", { method: "POST", body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: tagsQuery.queryKey }),
  });
}
```

`features/tags/TagForm.tsx`

```tsx
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { type TagInput, tagInput, useCreateTag } from "@/features/tags/api";

export function TagForm({ onDone }: { onDone: () => void }) {
  const create = useCreateTag();
  const { register, handleSubmit, formState } = useForm<TagInput>({
    resolver: zodResolver(tagInput),
    defaultValues: { name: "", color: "#2563eb" },
  });
  const { errors } = formState;

  return (
    <form
      noValidate
      onSubmit={handleSubmit((values) => create.mutate(values, { onSuccess: onDone }))}
    >
      <FieldGroup>
        <Field data-invalid={!!errors.name}>
          <FieldLabel htmlFor="name">Nome</FieldLabel>
          <Input id="name" aria-invalid={!!errors.name} {...register("name")} />
          <FieldError errors={[errors.name]} />
        </Field>
        <Field data-invalid={!!errors.color}>
          <FieldLabel htmlFor="color">Cor</FieldLabel>
          <Input id="color" aria-invalid={!!errors.color} {...register("color")} />
          <FieldError errors={[errors.color]} />
        </Field>
        {create.isError && <FieldError>{create.error.message}</FieldError>}
        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? "Salvando…" : "Salvar tag"}
        </Button>
      </FieldGroup>
    </form>
  );
}
```

`features/tags/TagsPage.tsx`

```tsx
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { tagsQuery } from "@/features/tags/api";
import { TagForm } from "@/features/tags/TagForm";

export function TagsPage() {
  const [open, setOpen] = useState(false);

  return (
    <main className="flex flex-col gap-6 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Tags</h1>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button>Nova tag</Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Nova tag</DialogTitle>
            </DialogHeader>
            <TagForm onDone={() => setOpen(false)} />
          </DialogContent>
        </Dialog>
      </header>
      <TagsTable />
    </main>
  );
}

function TagsTable() {
  const tags = useQuery(tagsQuery);

  if (tags.isPending) return <p role="status">Carregando tags…</p>;
  if (tags.isError) {
    return (
      <div role="alert" className="flex items-center gap-4">
        <p>{tags.error.message}</p>
        <Button variant="outline" onClick={() => tags.refetch()}>
          Tentar de novo
        </Button>
      </div>
    );
  }
  if (tags.data.length === 0) {
    return <p className="text-muted-foreground">Nenhuma tag ainda. Crie a primeira em “Nova tag”.</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Nome</TableHead>
          <TableHead>Cor</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {tags.data.map((tag) => (
          <TableRow key={tag.id}>
            <TableCell>{tag.name}</TableCell>
            <TableCell>{tag.color}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
```

Rota em `App.tsx`: `<Route path="/tags" element={<TagsPage />} />`.
