import assert from "node:assert/strict";
import { test } from "node:test";

import { internalPath } from "./internalPath.ts";

test("caminho do CRM passa", () => {
  for (const path of ["/", "/tags", "/leads?stage=3&page=2"]) assert.equal(internalPath(path), path);
});

test("sem destino, ou com destino de fora, vai para o início", () => {
  const outside = [
    null,
    "",
    "//site.com",
    "/\\site.com",
    "/\t/site.com",
    "/.//site.com",
    "https://site.com/tags",
    "javascript:alert(1)",
    "//",
  ];
  for (const next of outside) assert.equal(internalPath(next), "/", String(next));
});
