import { useQuery } from "@tanstack/react-query";
import { CheckIcon } from "lucide-react";
import type { ReactNode } from "react";
import { useFormContext } from "react-hook-form";

import { ConfirmDelete } from "@/components/ConfirmDelete";
import { DataTable } from "@/components/DataTable";
import { TextField } from "@/components/Form";
import { FormDialog } from "@/components/FormDialog";
import { PageHeader } from "@/components/PageHeader";
import { RowButton } from "@/components/RowButton";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { type Tag, tagInput, type TagInput, tags } from "@/features/tags/api";

export function TagsPage() {
  return (
    <>
      <PageHeader title="Tags" description="Etiquetas que a equipe põe em leads e contatos.">
        <TagDialog trigger={<Button>Nova tag</Button>} />
      </PageHeader>
      <DataTable
        query={useQuery(tags.list)}
        columns={[
          {
            header: "Nome",
            skeleton: <Skeleton className="size-3 shrink-0 rounded-full" />,
            cell: ({ name, color }) => (
              <div className="flex items-center gap-2">
                {/* o fio deixa à vista a cor fora da paleta que se confunde com o fundo */}
                <span
                  style={{ backgroundColor: color }}
                  className="size-3 shrink-0 rounded-full ring-1 ring-foreground/25 ring-inset"
                />
                {name}
              </div>
            ),
          },
        ]}
        actions={(tag) => (
          <>
            <TagDialog tag={tag} trigger={<RowButton verb="Editar" name={tag.name} />} />
            <ConfirmDelete
              name={tag.name}
              consequence="Ela sai de todos os leads e contatos. Não dá para desfazer."
              submitLabel="Excluir tag"
              remove={tags.remove(tag.id)}
            />
          </>
        )}
        empty={{
          title: "Nenhuma tag ainda",
          description: "Crie etiquetas como “VIP” ou “Retorno” para separar leads e contatos.",
          action: <TagDialog trigger={<Button variant="outline">Nova tag</Button>} />,
        }}
      />
    </>
  );
}

function TagDialog({ tag, trigger }: { tag?: Tag; trigger: ReactNode }) {
  return (
    <FormDialog
      trigger={trigger}
      title={tag ? "Editar tag" : "Nova tag"}
      schema={tagInput}
      record={tag}
      defaults={{ name: "", color: "#3b82f6" }}
      save={tags.save(tag?.id)}
      submitLabel="Salvar tag"
    >
      <TextField<TagInput> name="name" label="Nome" />
      <ColorField saved={tag?.color} />
    </FormDialog>
  );
}

// todas com pelo menos 3:1 no claro e no escuro
const palette = [
  { hex: "#3b82f6", label: "Azul" },
  { hex: "#0891b2", label: "Ciano" },
  { hex: "#0d9488", label: "Verde-água" },
  { hex: "#16a34a", label: "Verde" },
  { hex: "#b7791f", label: "Mostarda" },
  { hex: "#ea580c", label: "Laranja" },
  { hex: "#dc2626", label: "Vermelho" },
  { hex: "#db2777", label: "Rosa" },
  { hex: "#8b5cf6", label: "Roxo" },
  { hex: "#6b7280", label: "Cinza" },
];

function ColorField({ saved }: { saved?: string }) {
  const { register } = useFormContext<TagInput>();
  // a integração pode gravar qualquer cor
  const other = saved && !palette.some(({ hex }) => hex === saved);

  return (
    <fieldset>
      <legend className="mb-2 font-medium">Cor</legend>
      <div className="grid grid-cols-10 gap-y-2 pointer-coarse:grid-cols-5">
        {[...palette, ...(other ? [{ hex: saved, label: "Cor atual" }] : [])].map(({ hex, label }) => (
          <label
            key={hex}
            title={label}
            className="group flex h-8 cursor-pointer items-center justify-center pointer-coarse:h-11"
          >
            <input type="radio" value={hex} aria-label={label} className="sr-only" {...register("color")} />
            <span
              style={{ backgroundColor: hex }}
              className="flex size-6 items-center justify-center rounded-full ring-foreground ring-offset-2 ring-offset-popover group-has-checked:ring-2 group-has-focus-visible:ring-4 pointer-coarse:size-8"
            >
              <CheckIcon aria-hidden className="size-4 text-white opacity-0 group-has-checked:opacity-100" />
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
