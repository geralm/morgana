// DL-180, FR-SET-1: the setup currency starts on the browser region's currency, and on EUR when the browser names
// no region the app knows. Run with: pnpm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { LocaleDefaults } from "../src/shared/LocaleDefaults.ts";

const defaults = new LocaleDefaults();

test("the browser's region picks the currency", () => {
  assert.equal(defaults.currency(["es-MX"]), "MXN");
  assert.equal(defaults.currency(["de-DE"]), "EUR");
  assert.equal(defaults.currency(["en-GB"]), "GBP");
  assert.equal(defaults.currency(["xx-AQ", "ja-JP"]), "JPY");     // the first language with a known region wins
});

test("no known region starts on EUR", () => {
  assert.equal(defaults.currency(["xx-AQ"]), "EUR");
  assert.equal(defaults.currency(["not a language"]), "EUR");
  assert.equal(defaults.currency([]), "EUR");
});
