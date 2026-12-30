import type { ComponentProps } from "react";

import { Button } from "@/components/ui/button";

type PendingButtonProps = ComponentProps<typeof Button> & { pending: boolean; pendingLabel: string };

// `aria-disabled` no lugar de `disabled`, que tiraria o foco do botão no meio da gravação.
// Os dois textos ocupam o mesmo lugar: o botão não muda de largura.
export function PendingButton({ pending, pendingLabel, onClick, children, ...props }: PendingButtonProps) {
  return (
    <Button
      {...props}
      aria-disabled={pending}
      onClick={(event) => (pending ? event.preventDefault() : onClick?.(event))}
    >
      <span className="grid *:[grid-area:1/1]">
        <span className={pending ? "invisible" : undefined}>{children}</span>
        <span className={pending ? undefined : "invisible"}>{pendingLabel}</span>
      </span>
    </Button>
  );
}
