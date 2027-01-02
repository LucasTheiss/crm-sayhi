import { useQuery } from "@tanstack/react-query";
import { Navigate, NavLink, Outlet } from "react-router";

import { isCompanyAdmin, meQuery } from "@/features/users/api";

export const settings = [
  { to: "/tags", label: "Tags" },
  { to: "/loss_reasons", label: "Motivos de perda" },
];

// Ajustes: só o administrador da empresa entra. A lista de telas fica ao lado a partir de 1024 px.
export function SettingsLayout() {
  const { data: me } = useQuery(meQuery);

  if (me && !isCompanyAdmin(me)) return <Navigate to="/" replace />;
  return (
    <div className="flex flex-col gap-6 lg:flex-row lg:gap-8">
      <nav aria-label="Ajustes" className="-mx-4 overflow-x-auto px-4 sm:-mx-6 sm:px-6 lg:mx-0 lg:w-44 lg:shrink-0 lg:px-0">
        <ul className="flex w-max gap-1 lg:w-full lg:flex-col">
          {settings.map(({ to, label }) => (
            <li key={to}>
              <NavLink
                to={to}
                className="flex h-9 items-center rounded-lg px-3 whitespace-nowrap text-muted-foreground outline-none hover:bg-foreground/5 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset aria-[current=page]:bg-foreground/5 aria-[current=page]:font-medium aria-[current=page]:text-foreground pointer-coarse:h-11"
              >
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="flex min-w-0 max-w-3xl flex-1 flex-col gap-6">
        <Outlet />
      </div>
    </div>
  );
}
