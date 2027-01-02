import { keepPreviousData, mutationOptions, queryOptions } from "@tanstack/react-query";
import { z } from "zod";

import { api } from "@/lib/api";

// `name` é o caminho na API e a chave no cache: gravou, o QueryClient refaz as buscas dela (main.tsx)
export function resource<T>(name: string, schema: z.ZodType<T>) {
  // busca e página são parâmetros da API; ao trocar, a lista anterior fica à vista até a nova chegar
  const page = (params: Record<string, string>) =>
    queryOptions({
      queryKey: [name, params],
      queryFn: () => api(z.array(schema), `/${name}?${new URLSearchParams(params)}`),
      placeholderData: keepPreviousData,
    });

  return {
    page,
    // shortcut: 200 é o máximo que a API manda por vez; lista que passar disso precisa de páginas
    list: page({ limit: "200" }),
    save: (id?: number) =>
      mutationOptions({
        mutationKey: [name],
        mutationFn: (body: object) =>
          id === undefined
            ? api(schema, `/${name}`, { method: "POST", body })
            : api(schema, `/${name}/${id}`, { method: "PATCH", body }),
      }),
    remove: (id: number) =>
      mutationOptions({
        mutationKey: [name],
        mutationFn: () => api(z.void(), `/${name}/${id}`, { method: "DELETE" }),
      }),
  };
}
