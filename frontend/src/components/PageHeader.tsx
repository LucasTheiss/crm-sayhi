import type { ReactNode } from "react";

type PageHeaderProps = { title: string; description?: ReactNode; children?: ReactNode };

// Título, linha de apoio e, em `children`, a ação principal da tela
export function PageHeader({ title, description, children }: PageHeaderProps) {
  return (
    <header className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1">
      <title>{`${title} · CRM SayHi`}</title>
      {/* a altura do botão: o título fica no mesmo lugar em toda tela, com ação ou sem */}
      <h1 className="flex min-h-9 items-center text-xl font-semibold pointer-coarse:min-h-11">{title}</h1>
      {children}
      {description && <p className="col-span-2 max-w-prose text-muted-foreground">{description}</p>}
    </header>
  );
}
