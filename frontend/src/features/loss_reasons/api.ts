import { z } from "zod";

import { resource } from "@/lib/resource";

const lossReason = z.object({ id: z.number(), name: z.string() });
export type LossReason = z.infer<typeof lossReason>;

// mesmos limites de LossReasonCreate em app/modules/loss_reasons/view.py
export const lossReasonInput = z.object({
  name: z.string().trim().min(1, "Informe o nome").max(100, "Use até 100 caracteres"),
});
export type LossReasonInput = z.infer<typeof lossReasonInput>;

export const lossReasons = resource("loss_reasons", lossReason);
