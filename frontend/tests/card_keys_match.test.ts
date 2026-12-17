// DL-171: the backend sends card text as keys (CardKey in backend/openapi.json); the frontend words each one in
// English and Spanish. A key on one side only would show as a bare key. Run with: pnpm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { cardsEn } from "../src/shared/i18n/cards.en.ts";
import { cardsEs } from "../src/shared/i18n/cards.es.ts";

const schema = JSON.parse(readFileSync(new URL("../../backend/openapi.json", import.meta.url), "utf8"));

test("the backend's card keys and both wordings hold the same keys", () => {
  const backend = [...schema.components.schemas.CardKey.enum].sort();
  assert.deepEqual(Object.keys(cardsEn).sort(), backend);
  assert.deepEqual(Object.keys(cardsEs).sort(), backend);
});
