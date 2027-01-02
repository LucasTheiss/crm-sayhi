import type { UseQueryResult } from "@tanstack/react-query";
import { cn } from "cn";
import type { ReactNode } from "react";

import { PendingButton } from "@/components/PendingButton";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

type DataTableProps<T> = {
  query: UseQueryResult<T[]>;
  columns: {
    header: string;
    cell: (row: T) => ReactNode;
    skeleton?: ReactNode; // o que vem antes do texto, como a bolinha da cor
  }[];
  actions: (row: T) => ReactNode;
  empty: { title: string; description: string; action: ReactNode };
};

// Lista com os quatro estados. O skeleton é a própria tabela: mesmas colunas e mesma altura de linha.
export function DataTable<T extends { id: number }>({ query, columns, actions, empty }: DataTableProps<T>) {
  const rows = query.data;

  if (!rows && query.isError) {
    return (
      <Notice role="alert" title="Não foi possível carregar a lista" description={query.error.message}>
        <PendingButton
          variant="outline"
          pending={query.isFetching}
          pendingLabel="Tentando…"
          onClick={() => query.refetch()}
        >
          Tentar de novo
        </PendingButton>
      </Notice>
    );
  }
  if (rows?.length === 0) {
    return (
      <Notice title={empty.title} description={empty.description}>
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
      <Table className="table-fixed wrap-anywhere">
        <TableHeader>
          <TableRow>
            {columns.map(({ header }) => (
              <TableHead key={header}>{header}</TableHead>
            ))}
            <TableHead className="w-36">
              <span className="sr-only">Ações</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody aria-busy={!rows}>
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

type NoticeProps = { role?: "alert"; title: string; description: string; children: ReactNode };

function Notice({ role, title, description, children }: NoticeProps) {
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
