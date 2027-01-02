import { useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useRef, useState } from "react";
import type { FieldValues } from "react-hook-form";

import { Form, type FormProps } from "@/components/Form";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { focusAfterClose } from "@/lib/focusAfterClose";

type FormDialogProps<Values extends FieldValues, Output extends object, Result> = Omit<
  FormProps<Values, Output, Result>,
  "close"
> & { trigger: ReactNode; title: string };

export function FormDialog<Values extends FieldValues, Output extends object, Result>({
  trigger,
  title,
  ...form
}: FormDialogProps<Values, Output, Result>) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  function change(next: boolean) {
    // fechado no meio da gravação, o erro dela sumiria junto
    if (!queryClient.isMutating({ mutationKey: form.save.mutationKey })) setOpen(next);
  }

  return (
    <Dialog open={open} onOpenChange={change}>
      <DialogTrigger asChild ref={button}>
        {trigger}
      </DialogTrigger>
      <DialogContent
        aria-describedby={undefined}
        onInteractOutside={(event) => event.preventDefault()} // clique fora apagaria o que foi digitado
        onCloseAutoFocus={(event) => focusAfterClose(event, button)}
      >
        <DialogTitle>{title}</DialogTitle>
        <Form {...form} close={() => change(false)} />
      </DialogContent>
    </Dialog>
  );
}
