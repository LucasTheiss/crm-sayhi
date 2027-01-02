import { mutationOptions, queryOptions } from "@tanstack/react-query";
import { z } from "zod";

import { api } from "@/lib/api";

// Cadastro simples de um módulo: lista curta, criar, editar e excluir.
// `name` é o caminho na API e a chave no cache. Gravou, o QueryClient refaz as buscas dela (main.tsx).
export function resource<T>(name: string, schema: z.ZodType<T>) {
  return {
    list: queryOptions({
      queryKey: [name],
      // shortcut: 200 é o máximo que a API manda por vez; lista que passar disso precisa de páginas
      queryFn: () => api(z.array(schema), `/${name}?limit=200`),
    }),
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
