import { useQuery } from "@tanstack/react-query";
import { CircleUserRound, ContactRound, type LucideIcon, SettingsIcon } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, Navigate, Outlet, useLocation, useNavigationType } from "react-router";
import { cn } from "cn";

import { PageHeader } from "@/components/PageHeader";
import { PendingButton } from "@/components/PendingButton";
import { settings } from "@/components/SettingsLayout";
import { Skeleton } from "@/components/ui/skeleton";
import { isCompanyAdmin, meQuery } from "@/features/users/api";

type NavItem = {
  label: string;
  icon: LucideIcon;
  paths: string[]; // abre a primeira, e fica ativo em todas
  admin?: boolean;
};

const items: NavItem[] = [
  { label: "Contatos", icon: ContactRound, paths: ["/contacts"] },
  { label: "Ajustes", icon: SettingsIcon, paths: settings.map(({ to }) => to), admin: true },
  { label: "Conta", icon: CircleUserRound, paths: ["/account"] },
];

const itemStyle = "flex flex-1 flex-col items-center gap-1 py-2 text-xs md:flex-none md:last:mt-auto";

export function AppShell() {
  const me = useQuery(meQuery);
  const { pathname, search, hash } = useLocation();
  const navigation = useNavigationType();
  const main = useRef<HTMLElement>(null);
  const shown = useRef(pathname);

  // Ao trocar de tela, quem usa teclado ou leitor de tela continua no conteúdo, e não no topo da página.
  useEffect(() => {
    // redirecionamento faz parte de abrir a tela: o foco fica no começo, como em qualquer página
    if (shown.current !== pathname && navigation !== "REPLACE") {
      main.current?.focus({ preventScroll: true });
      if (navigation === "PUSH") window.scrollTo(0, 0);
    }
    shown.current = pathname;
  }, [pathname, navigation]);

  if (me.data === null) {
    const next = pathname + search;
    const query = next === "/" ? "" : `?next=${encodeURIComponent(next)}`;
    // o `#` do link de e-mail leva o token: continua depois do `#`, que não vai ao servidor
    return <Navigate to={`/login${query}${hash}`} replace />;
  }
  const isAdmin = me.data && isCompanyAdmin(me.data);
  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <a
        href="#content"
        className="sr-only z-20 rounded-lg bg-card font-medium focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:px-3 focus:py-2"
        onClick={(event) => {
          event.preventDefault(); // trocaria o `#` do endereço
          main.current?.focus();
        }}
      >
        Pular para o conteúdo
      </a>
      <nav
        aria-label="Principal"
        className="sticky bottom-0 z-10 order-last flex shrink-0 bg-sidebar pb-[env(safe-area-inset-bottom)] text-sidebar-foreground md:top-0 md:order-none md:h-dvh md:w-20 md:flex-col md:py-3"
      >
        <img src="/hand.svg" alt="CRM SayHi" className="mx-auto mb-3 size-10 max-md:hidden" />
        {items.map(({ label, icon: Icon, paths, admin }) => {
          const active = paths.includes(pathname);
          if (admin && !isAdmin) {
            return (
              me.isPending && (
                <div key={label} className={itemStyle}>
                  <Skeleton className="h-8 w-12 rounded-lg bg-sidebar-accent" />
                  <Skeleton className="my-0.5 h-3 w-10 bg-sidebar-accent" />
                </div>
              )
            );
          }
          return (
            <Link
              key={label}
              to={paths[0]}
              aria-current={active ? "page" : undefined}
              className={cn(itemStyle, "group outline-none aria-[current=page]:text-sidebar-accent-foreground")}
            >
              <span
                className={cn(
                  "flex h-8 w-12 items-center justify-center rounded-lg ring-sidebar-ring transition-colors group-focus-visible:ring-2",
                  active ? "bg-sidebar-primary text-sidebar-primary-foreground" : "group-hover:bg-sidebar-accent",
                )}
              >
                <Icon aria-hidden className="size-5" />
              </span>
              {label}
            </Link>
          );
        })}
      </nav>
      <main
        ref={main}
        id="content"
        tabIndex={-1}
        className="flex min-w-0 flex-1 flex-col gap-6 p-4 outline-none sm:p-6"
      >
        {me.isError && !me.data ? (
          <div role="alert" className="flex flex-col items-start gap-4">
            <PageHeader title="Não foi possível abrir o CRM" description={me.error.message} />
            <PendingButton
              variant="outline"
              pending={me.isFetching}
              pendingLabel="Tentando…"
              onClick={() => me.refetch()}
            >
              Tentar de novo
            </PendingButton>
          </div>
        ) : (
          <Outlet />
        )}
      </main>
    </div>
  );
}
