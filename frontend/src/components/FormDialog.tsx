import { useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import type { FieldValues } from "react-hook-form";

import { Form, type FormProps } from "@/components/Form";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";

type FormDialogProps<Values extends FieldValues, Output, Result> = Omit<
  FormProps<Values, Output, Result>,
  "cancel"
> & { trigger: ReactNode; title: string };

export function FormDialog<Values extends FieldValues, Output, Result>({
  trigger,
  title,
  onDone,
  ...form
}: FormDialogProps<Values, Output, Result>) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);

  function change(next: boolean) {
    // fechado no meio da gravação, o erro dela sumiria junto
    if (!queryClient.isMutating({ mutationKey: form.save.mutationKey })) setOpen(next);
  }

  return (
    <Dialog open={open} onOpenChange={change}>
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent
        aria-describedby={undefined}
        onInteractOutside={(event) => event.preventDefault()} // clique fora apagaria o que foi digitado
      >
        <DialogTitle>{title}</DialogTitle>
        <Form
          {...form}
          onDone={(result) => {
            setOpen(false);
            onDone?.(result);
          }}
          cancel={
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
          }
        />
      </DialogContent>
    </Dialog>
  );
}
