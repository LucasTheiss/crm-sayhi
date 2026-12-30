import { useMutation, useQuery } from "@tanstack/react-query";
import { cn } from "cn";

import { PageHeader } from "@/components/PageHeader";
import { PendingButton } from "@/components/PendingButton";
import { FieldError } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { logout, meQuery, type User } from "@/features/users/api";

function roleName(me: User) {
  if (me.role === "user") return "Vendedor";
  return me.company_id === null ? "Equipe SayHi" : "Administrador";
}

export function AccountPage() {
  const { data: me } = useQuery(meQuery);
  const leave = useMutation(logout);
  const rows = [
    ["Nome", me?.name, "w-32"],
    ["E-mail", me?.email, "w-48"],
    ["Perfil", me && roleName(me), "w-28"],
  ];

  return (
    <>
      <PageHeader title="Conta" />
      <dl className="max-w-3xl divide-y rounded-xl border bg-card px-4">
        {rows.map(([label, value, width]) => (
          <div key={label} className="flex min-h-11 items-center gap-4 py-2">
            <dt className="w-20 shrink-0 text-muted-foreground">{label}</dt>
            <dd className="min-w-0 flex-1 wrap-anywhere">{value ?? <Skeleton className={cn("h-4", width)} />}</dd>
          </div>
        ))}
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
