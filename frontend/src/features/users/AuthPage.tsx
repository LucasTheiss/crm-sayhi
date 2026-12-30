import type { ReactNode } from "react";

type AuthPageProps = { title: string; description?: ReactNode; children: ReactNode };

// Moldura das páginas sem sessão: fundo tinta nos dois temas e a logo inteira, que só aparece aqui.
export function AuthPage({ title, description, children }: AuthPageProps) {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-8 bg-sidebar p-4">
      <title>{`${title} · CRM SayHi`}</title>
      <img src="/logo.svg" alt="SayHi" width={693} height={373} className="h-16 w-auto" />
      <div className="flex w-full max-w-90 flex-col gap-6 rounded-xl bg-card p-6">
        <header className="flex flex-col gap-1">
          <h1 className="text-xl font-semibold">{title}</h1>
          {description && <p className="text-muted-foreground">{description}</p>}
        </header>
        {children}
      </div>
    </main>
  );
}
