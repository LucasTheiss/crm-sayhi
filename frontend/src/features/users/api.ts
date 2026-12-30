import { mutationOptions, queryOptions } from "@tanstack/react-query";
import { z } from "zod";

import { api } from "@/lib/api";

const user = z.object({
  id: z.number(),
  name: z.string(),
  email: z.string(),
  company_id: z.number().nullable(), // superadmin não tem empresa
  role: z.enum(["admin", "user"]),
});
export type User = z.infer<typeof user>;

// `null`: ninguém entrou. Quem põe o `null` é o tratamento do 401, em main.tsx.
export const meQuery = queryOptions({
  queryKey: ["users", "me"],
  queryFn: (): Promise<User | null> => api(user, "/users/me"),
});

export const loginInput = z.object({
  email: z.email("Informe um e-mail como ana@empresa.com.br"),
  password: z.string().min(1, "Informe a senha").max(128, "Use até 128 caracteres"),
});
export type LoginInput = z.infer<typeof loginInput>;

export const login = mutationOptions({
  // a resposta traz um token, para integração: a tela fica só com o cookie
  mutationFn: (body: LoginInput) => api(z.unknown(), "/users/login", { method: "POST", body }),
  // Apaga tudo o que a sessão anterior buscou, que podia ser de outra pessoa, e busca quem entrou.
  // Com `clear()` a tela de login continuaria presa à consulta apagada e não veria a nova.
  onSuccess: (_data, _body, _result, { client }) =>
    client.resetQueries(undefined, { throwOnError: true }),
});

export const logout = mutationOptions({
  mutationFn: () => api(z.void(), "/users/logout", { method: "POST" }),
  // recarregar a página esvazia a memória: quem entrar depois não vê nada de quem saiu
  onSuccess: () => window.location.assign("/login"),
});
