import { useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { cn } from "cn";
import type { ReactNode } from "react";

import { PendingButton } from "@/components/PendingButton";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

type DataTableProps<T> = {
  query: UseQueryResult<T[]>;
  className?: string; // tabela de muitas colunas pede largura mínima: no celular ela rola
  columns: {
    header: string;
    className?: string; // largura; sem ela, as colunas dividem o que sobra
    cell: (row: T) => ReactNode;
    skeleton?: ReactNode; // o que vem antes do texto, como a bolinha da cor
  }[];
  actions: (row: T) => ReactNode;
  empty: { title: string; description: string; action: ReactNode };
};

// Lista com os quatro estados. O skeleton é a própria tabela: mesmas colunas e mesma altura de linha.
export function DataTable<T extends { id: number }>({
  query,
  className,
  columns,
  actions,
  empty,
}: DataTableProps<T>) {
  const queryClient = useQueryClient();
  // o vazio de uma busca não responde a seguinte: até ela chegar, é como abrir a lista
  const rows = query.isPlaceholderData && !query.data?.length ? undefined : query.data;

  if (!rows && query.isError) {
    return (
      <Notice role="alert" title="Não foi possível carregar a lista" description={query.error.message}>
        <PendingButton
          variant="outline"
          pending={query.isFetching}
          pendingLabel="Tentando…"
          // tudo o que falhou na tela: a lista pode depender de outra busca, e as duas caem juntas
          onClick={() =>
            queryClient.refetchQueries({
              type: "active",
              predicate: ({ state }) => state.status === "error",
            })
          }
        >
          Tentar de novo
        </PendingButton>
      </Notice>
    );
  }
  if (rows?.length === 0) {
    return (
      <Notice role="status" title={empty.title} description={empty.description}>
        {empty.action}
      </Notice>
    );
  }
  return (
    <>
      {!rows && (
        <p role="status" className="sr-only">
          Carregando…
        </p>
      )}
      <Table className={cn("table-fixed wrap-anywhere", className)}>
        <TableHeader>
          <TableRow>
            {columns.map(({ header, className }) => (
              <TableHead key={header} className={className}>
                {header}
              </TableHead>
            ))}
            <TableHead className="w-36">
              <span className="sr-only">Ações</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        {/* a lista que está de saída não aceita clique: o diálogo aberto numa linha sumiria com ela */}
        <TableBody
          aria-busy={!rows}
          inert={!!rows && query.isPlaceholderData}
          className="transition-opacity inert:opacity-50 inert:delay-150"
        >
          {rows
            ? rows.map((row) => (
                <TableRow key={row.id}>
                  {columns.map(({ header, cell }) => (
                    <TableCell key={header}>{cell(row)}</TableCell>
                  ))}
                  {/* o texto do último botão termina onde termina o do cartão */}
                  <TableCell className="pr-1.5 pl-0">
                    <div className="flex justify-end gap-1">{actions(row)}</div>
                  </TableCell>
                </TableRow>
              ))
            : ["w-32", "w-44", "w-24", "w-36", "w-28", "w-40"].map((width) => (
                <TableRow key={width}>
                  {columns.map(({ header, skeleton }) => (
                    <TableCell key={header}>
                      <div className="flex items-center gap-2">
                        {skeleton}
                        <Skeleton className={cn("h-4", width)} />
                      </div>
                    </TableCell>
                  ))}
                  <TableCell className="pr-1.5 pl-0">
                    <div className="flex justify-end gap-6.5 pr-2.5">
                      <Skeleton className="h-4 w-9.5" />
                      <Skeleton className="h-4 w-10.5" />
                    </div>
                  </TableCell>
                </TableRow>
              ))}
        </TableBody>
      </Table>
    </>
  );
}

type NoticeProps = { role: "alert" | "status"; title: string; description: string; children: ReactNode };

export function Notice({ role, title, description, children }: NoticeProps) {
  return (
    <div role={role} className="flex flex-col items-center gap-4 rounded-xl border bg-card px-6 py-12 text-center">
      <div className="flex max-w-sm flex-col gap-1">
        <p className="text-base font-medium">{title}</p>
        <p className="text-balance text-muted-foreground">{description}</p>
      </div>
      {children}
    </div>
  );
}
