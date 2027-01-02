import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useSearchParams } from "react-router";

import { Notice } from "@/components/DataTable";
import { Button } from "@/components/ui/button";

const SIZE = 50; // o padrão da API

type PaginationProps = { query: UseQueryResult<unknown[]>; children: ReactNode };

// Em volta da lista em páginas, com `?offset=` no endereço: Anterior, Próxima, e o aviso de que acabou.
export function Pagination({ query, children }: PaginationProps) {
  const [params, setParams] = useSearchParams();
  const offset = Number(params.get("offset")) || 0;
  // enquanto a página nova não chega, as linhas são da anterior, e não dizem nada sobre esta
  const count = query.isPlaceholderData ? undefined : query.data?.length;
  const more = count === SIZE; // a API não manda o total: veio cheia, pode haver outra

  function go(to: number) {
    setParams((next) => {
      next.set("offset", String(to));
      return next;
    });
    // como numa troca de tela: do começo, e o foco vai junto
    window.scrollTo(0, 0);
    document.querySelector("main")?.focus({ preventScroll: true });
  }

  if (offset > 0 && count === 0) {
    return (
      <Notice role="status" title="A lista acabou" description="Não há mais nada desta página em diante.">
        <Button variant="outline" onClick={() => go(offset - SIZE)}>
          Voltar para a página anterior
        </Button>
      </Notice>
    );
  }
  return (
    <>
      {children}
      {(offset > 0 || more) && (
        <nav aria-label="Páginas" className="flex items-center gap-2">
          <p role="status" className="mr-auto text-muted-foreground">
            Página {offset / SIZE + 1}
          </p>
          <Button
            variant="outline"
            aria-disabled={offset === 0}
            onClick={() => offset > 0 && go(offset - SIZE)}
          >
            Anterior
          </Button>
          <Button variant="outline" aria-disabled={!more} onClick={() => more && go(offset + SIZE)}>
            Próxima
          </Button>
        </nav>
      )}
    </>
  );
}
