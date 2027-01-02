import { mutationOptions, queryOptions } from "@tanstack/react-query";
import { z } from "zod";

import { api } from "@/lib/api";
import { resource } from "@/lib/resource";

const user = z.object({
  id: z.number(),
  name: z.string(),
  email: z.string(),
  company_id: z.number().nullable(), // superadmin não tem empresa
  role: z.enum(["admin", "user"]),
  is_active: z.boolean(),
});
export type User = z.infer<typeof user>;

export const users = resource("users", user);

export const isCompanyAdmin = (me: User) => me.role === "admin" && me.company_id !== null;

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

// a API responde o mesmo texto exista a conta ou não: a tela não pode revelar quem tem conta
const message = z.object({ detail: z.string() });

export const forgotPasswordInput = loginInput.pick({ email: true });
export type ForgotPasswordInput = z.infer<typeof forgotPasswordInput>;

export const forgotPassword = mutationOptions({
  mutationFn: (body: ForgotPasswordInput) =>
    api(message, "/users/forgot-password", { method: "POST", body }),
});

export const resetPasswordInput = z
  .object({
    password: z.string().min(8, "Use pelo menos 8 caracteres").max(128, "Use até 128 caracteres"),
    repeat: z.string(),
  })
  .refine(({ password, repeat }) => password === repeat, {
    path: ["repeat"],
    message: "As duas senhas estão diferentes",
  });
export type ResetPasswordInput = z.infer<typeof resetPasswordInput>;

export const resetPassword = (token: string) =>
  mutationOptions({
    mutationFn: ({ password }: ResetPasswordInput) =>
      api(z.void(), "/users/reset-password", { method: "POST", body: { token, password } }),
  });

export const changeEmailInput = z.object({
  email: loginInput.shape.email,
  current_password: loginInput.shape.password,
});
export type ChangeEmailInput = z.infer<typeof changeEmailInput>;

export const changeEmail = mutationOptions({
  mutationFn: (body: ChangeEmailInput) =>
    api(message, "/users/me/email/change-request", { method: "POST", body }),
});

export const confirmEmail = mutationOptions({
  mutationFn: (token: string) =>
    api(user, "/users/me/email/confirm", { method: "POST", body: { token } }),
  onSuccess: (me, _token, _result, { client }) => client.setQueryData(meQuery.queryKey, me),
});

export const logout = mutationOptions({
  mutationFn: () => api(z.void(), "/users/logout", { method: "POST" }),
  // recarregar a página esvazia a memória: quem entrar depois não vê nada de quem saiu
  onSuccess: () => window.location.assign("/login"),
});
