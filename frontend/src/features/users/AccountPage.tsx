import { useMutation, useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";

import { TextField } from "@/components/Form";
import { FormDialog } from "@/components/FormDialog";
import { PageHeader } from "@/components/PageHeader";
import { PendingButton } from "@/components/PendingButton";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import {
  changeEmail,
  changeEmailInput,
  type ChangeEmailInput,
  logout,
  meQuery,
  type User,
} from "@/features/users/api";

function roleName(me: User) {
  if (me.role === "user") return "Vendedor";
  return me.company_id === null ? "Equipe SayHi" : "Administrador";
}

export function AccountPage() {
  const { data: me } = useQuery(meQuery);
  const leave = useMutation(logout);
  const [sent, setSent] = useState<string>();

  return (
    <>
      <PageHeader title="Conta" />
      <dl className="max-w-3xl divide-y rounded-xl border bg-card px-4">
        <Row label="Nome">{me?.name ?? <Skeleton className="h-4 w-32" />}</Row>
        <Row
          label="E-mail"
          action={
            <FormDialog
              trigger={
                <Button variant="ghost" size="sm" aria-label="Trocar e-mail">
                  Trocar
                </Button>
              }
              title="Trocar e-mail"
              schema={changeEmailInput}
              defaults={{ email: "", current_password: "" }}
              save={changeEmail}
              onDone={({ detail }) => setSent(detail)}
              submitLabel="Enviar link"
              pendingLabel="Enviando…"
            >
              <TextField<ChangeEmailInput> name="email" label="E-mail novo" type="email" autoComplete="email" />
              <TextField<ChangeEmailInput>
                name="current_password"
                label="Senha atual"
                type="password"
                autoComplete="current-password"
              />
            </FormDialog>
          }
        >
          {me?.email ?? <Skeleton className="h-4 w-48" />}
          <p role="status" className="text-muted-foreground">
            {sent && `${sent}. Ele vale por 1 hora.`}
          </p>
        </Row>
        <Row label="Perfil">{me ? roleName(me) : <Skeleton className="h-4 w-28" />}</Row>
      </dl>
      <div className="flex flex-col items-start gap-2">
        <PendingButton
          variant="outline"
          pending={leave.isPending}
          pendingLabel="Saindo…"
          onClick={() => leave.mutate()}
        >
          Sair
        </PendingButton>
        <FieldError>{leave.error?.message}</FieldError>
      </div>
    </>
  );
}

function Row({ label, action, children }: { label: string; action?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-11 items-center gap-4 py-1.5 pointer-coarse:min-h-14">
      <dt className="w-16 shrink-0 text-muted-foreground">{label}</dt>
      <dd className="flex min-w-0 flex-1 items-center justify-between gap-4 wrap-anywhere">
        <div className="min-w-0">{children}</div>
        {action}
      </dd>
    </div>
  );
}
