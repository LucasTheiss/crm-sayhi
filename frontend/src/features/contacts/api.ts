import { z } from "zod";

import { resource } from "@/lib/resource";

// o que falta vem `null` da API, e o campo vazio do formulário é `""`
const optional = z
  .string()
  .nullable()
  .transform((value) => value ?? "");

const contact = z.object({
  id: z.number(),
  name: z.string(),
  phone: optional,
  email: optional,
  responsible_user_id: z.number(),
  created_at: z.string(),
});
export type Contact = z.infer<typeof contact>;

// mesmos limites de ContactCreate em app/modules/contacts/view.py
export const contactInput = z.object({
  name: z.string().trim().min(1, "Informe o nome").max(200, "Use até 200 caracteres"),
  phone: z.string().trim().max(30, "Use até 30 caracteres"),
  // a API aceita acento e `&`, e o padrão do Zod não: contato que chegou com um e-mail assim não
  // deixaria gravar nem o telefone
  email: z
    .email({ pattern: /^[^\s@]+@[^\s@]+\.[^\s@]+$/, error: "Informe um e-mail como ana@empresa.com.br" })
    .or(z.literal("")),
  responsible_user_id: z.number("Escolha o responsável"),
});
export type ContactInput = z.infer<typeof contactInput>;

export const contacts = resource("contacts", contact);
