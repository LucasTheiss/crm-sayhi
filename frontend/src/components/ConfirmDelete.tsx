import { useMutation, type UseMutationOptions } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { PendingButton } from "@/components/PendingButton";
import { RowButton } from "@/components/RowButton";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { FieldError } from "@/components/ui/field";
import { focusAfterClose } from "@/lib/focusAfterClose";

type ConfirmDeleteProps = {
  name: string;
  consequence: string;
  submitLabel: string;
  remove: UseMutationOptions<void, Error, void>;
};

export function ConfirmDelete({ name, consequence, submitLabel, remove }: ConfirmDeleteProps) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const mutation = useMutation(remove);

  function change(next: boolean) {
    if (mutation.isPending) return;
    mutation.reset(); // ao abrir de novo, o erro da vez anterior não aparece
    setOpen(next);
  }

  return (
    <AlertDialog open={open} onOpenChange={change}>
      <AlertDialogTrigger asChild ref={trigger}>
        <RowButton verb="Excluir" name={name} />
      </AlertDialogTrigger>
      <AlertDialogContent onCloseAutoFocus={(event) => focusAfterClose(event, trigger)}>
        <div className="flex flex-col gap-2">
          <AlertDialogTitle>Excluir “{name}”?</AlertDialogTitle>
          <AlertDialogDescription>{consequence}</AlertDialogDescription>
        </div>
        <FieldError>{mutation.error?.message}</FieldError>
        <div className="flex justify-end gap-2">
          <AlertDialogCancel>Cancelar</AlertDialogCancel>
          <PendingButton
            variant="destructive"
            pending={mutation.isPending}
            pendingLabel="Excluindo…"
            onClick={() => mutation.mutate(undefined, { onSuccess: () => setOpen(false) })}
          >
            {submitLabel}
          </PendingButton>
        </div>
      </AlertDialogContent>
    </AlertDialog>
  );
}
