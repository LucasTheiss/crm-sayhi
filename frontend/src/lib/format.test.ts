import assert from "node:assert/strict";
import { test } from "node:test";

import { formatDate, phoneHref } from "./format.ts";

test("data sai em dia/mês/ano, no fuso de quem lê", () => {
  process.env.TZ = "America/Sao_Paulo";
  assert.equal(formatDate("2026-12-31T01:30:00Z"), "30/12/2026");
  process.env.TZ = "UTC";
  assert.equal(formatDate("2027-01-02T01:30:00.123456Z"), "02/01/2027");
});

test("o link de telefone leva só o primeiro número", () => {
  const cases = {
    "(47) 99999-1234": "tel:47999991234",
    "+55 (47) 99999-1234": "tel:+5547999991234",
    "\u202a+55 47 99777-1234\u202c": "tel:+5547997771234", // copiado dos Contatos do Mac
    "(47) 3333-4444 ramal 21": "tel:4733334444",
    "99651-2020 / 99651-3030": "tel:996512020",
    "recado com a mãe 3344-5566": "tel:33445566",
    "ramal 21": undefined,
    "": undefined,
  };
  for (const [phone, href] of Object.entries(cases)) assert.equal(phoneHref(phone), href, phone);
});
