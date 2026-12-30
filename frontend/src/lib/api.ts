import { z } from "zod";

export class ApiError extends Error {
  status: number; // 0: o pedido não chegou ao servidor

  constructor(status: number, message: string, options?: ErrorOptions) {
    super(message, options);
    this.status = status;
  }
}

// `detail` em texto fomos nós que escrevemos; o 422 do Pydantic manda uma lista, em inglês
const errorBody = z.object({ detail: z.string() });

function errorMessage(status: number, body: unknown) {
  const written = errorBody.safeParse(body).data?.detail;
  if (written) return written;
  return status === 422
    ? "O servidor recusou um dos valores. Revise os campos e tente de novo."
    : "O servidor não conseguiu responder. Espere um instante e tente de novo.";
}

// Único `fetch` do projeto. A sessão é um cookie que nenhum script lê: o navegador o manda sozinho.
// Rota sem corpo (DELETE): api(z.void(), path, { method: "DELETE" })
export async function api<T>(
  schema: z.ZodType<T>,
  path: string,
  { method = "GET", body }: { method?: string; body?: unknown } = {},
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(30_000), // servidor travado vira erro, e não espera sem fim
  }).catch((cause: unknown) => {
    throw new ApiError(0, "Sem conexão com o servidor. Confira a internet e tente de novo.", {
      cause,
    });
  });
  const data: unknown = await response.json().catch(() => undefined);
  if (!response.ok) throw new ApiError(response.status, errorMessage(response.status, data));

  const parsed = schema.safeParse(data);
  if (parsed.success) return parsed.data;
  throw new ApiError(
    response.status,
    "O servidor respondeu algo que esta tela não entende. Recarregue a página.",
    { cause: parsed.error },
  );
}
