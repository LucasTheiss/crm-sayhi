import assert from "node:assert/strict";
import { test } from "node:test";
import { z } from "zod";

import { api } from "./api.ts";

function answer(status: number, body: string | null) {
  globalThis.fetch = async () => new Response(body, { status });
}

test("mensagem escrita pela API chega como veio", async () => {
  answer(409, '{"detail":"Já existe uma tag com esse nome"}');
  await assert.rejects(api(z.void(), "/tags"), {
    status: 409,
    message: "Já existe uma tag com esse nome",
  });
});

test("422 do Pydantic e erro sem JSON viram frase em português", async () => {
  answer(422, '{"detail":[{"msg":"String should have at most 100 characters"}]}');
  await assert.rejects(api(z.void(), "/tags"), { status: 422, message: /Revise os campos/ });
  answer(500, "Internal Server Error");
  await assert.rejects(api(z.void(), "/tags"), { status: 500, message: /não conseguiu responder/ });
});

test("sem rede, o erro tem status 0 e guarda a causa", async () => {
  const cause = new TypeError("Failed to fetch");
  globalThis.fetch = async () => {
    throw cause;
  };
  await assert.rejects(api(z.void(), "/tags"), { status: 0, message: /Sem conexão/, cause });
});

test("resposta fora do schema é erro, e 204 sem corpo não é", async () => {
  answer(200, '{"id":"1"}');
  await assert.rejects(api(z.object({ id: z.number() }), "/tags/1"), { message: /não entende/ });
  answer(204, null);
  assert.equal(await api(z.void(), "/tags/1"), undefined);
});
