import { z } from "zod";

import { resource } from "@/lib/resource";

// a API guarda a cor como veio, e `#16A34A` é o verde da paleta
const tag = z.object({ id: z.number(), name: z.string(), color: z.string().toLowerCase() });
export type Tag = z.infer<typeof tag>;

// mesmos limites de TagCreate em app/modules/tags/view.py
export const tagInput = z.object({
  name: z.string().trim().min(1, "Informe o nome").max(100, "Use até 100 caracteres"),
  color: z.string(),
});
export type TagInput = z.infer<typeof tagInput>;

export const tags = resource("tags", tag);
