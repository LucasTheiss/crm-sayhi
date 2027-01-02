import assert from "node:assert/strict";
import { test } from "node:test";

import { onlyChanged } from "./onlyChanged.ts";

const tag = { name: "VIP", color: "#16a34a" };

test("manda só o campo em que a pessoa mexeu", () => {
  assert.deepEqual(onlyChanged(tag, { name: true }), { name: "VIP" });
});

test("sem mudança não há o que mandar", () => {
  assert.deepEqual(onlyChanged(tag, {}), {});
});

test("campo esvaziado de propósito vai junto", () => {
  assert.deepEqual(onlyChanged({ name: "Ana", phone: "" }, { phone: true }), { phone: "" });
});
