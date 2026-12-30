import { useMutation } from "@tanstack/react-query";
import { Link } from "react-router";

import { PageHeader } from "@/components/PageHeader";
import { PendingButton } from "@/components/PendingButton";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { confirmEmail } from "@/features/users/api";
import { focusResult, useLinkToken } from "@/features/users/emailLink";

export function ConfirmEmailPage() {
  const token = useLinkToken();
  const confirm = useMutation(confirmEmail);

  return (
    <div className="flex flex-col items-start gap-4">
      {confirm.isSuccess ? (
        <>
          <PageHeader title="E-mail confirmado" />
          <p ref={focusResult} tabIndex={-1} className="outline-none">
            A partir de agora você entra com {confirm.data.email}.
          </p>
        </>
      ) : (
        <>
          <PageHeader
            title="Confirmar e-mail"
            description={
              token
                ? "Falta confirmar para você passar a entrar com o e-mail que recebeu este link."
                : "Este link está incompleto. Abra de novo o link do e-mail, ou peça outro em Conta."
            }
          />
          {token && (
            <PendingButton
              pending={confirm.isPending}
              pendingLabel="Confirmando…"
              onClick={() => confirm.mutate(token)}
            >
              Confirmar e-mail
            </PendingButton>
          )}
          <FieldError>{confirm.error?.message}</FieldError>
        </>
      )}
      <Button variant="link" className="border-0 px-0" asChild>
        <Link to="/account">Ir para Conta</Link>
      </Button>
    </div>
  );
}
