import type { ComponentProps } from "react";

import { Button } from "@/components/ui/button";

type RowButtonProps = ComponentProps<typeof Button> & { verb: string; name: string };

// Ação de uma linha: à vista, só o verbo; para leitor de tela, também o registro ("Editar VIP").
// Em cinza, para a lista ser lida pelo nome, e não por uma coluna de botões.
export function RowButton({ verb, name, ...props }: RowButtonProps) {
  return (
    <Button
      variant="ghost"
      size="sm"
      aria-label={`${verb} ${name}`}
      className="text-muted-foreground hover:text-foreground"
      {...props}
    >
      {verb}
    </Button>
  );
}
