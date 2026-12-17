// DL-177: the Terms of Use carry their version as a date on one line; the app records that date as accepted, so the
// line must exist, be a real date and not lie in the future. Run with: pnpm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { TermsDocument } from "../src/legal/TermsDocument.ts";

const text = readFileSync(new URL("../src/legal/TERMS.md", import.meta.url), "utf8");

test("the Terms of Use name one valid version date", () => {
  const version = new TermsDocument(text).version;
  const date = new Date(`${version}T00:00:00Z`);
  assert.equal(date.toISOString().slice(0, 10), version, "a real calendar date");
  assert.ok(date.getTime() <= Date.now(), "not in the future");
  assert.equal(text.match(/\*\*Version /g)?.length, 1, "one version line");
});

test("the body drops the title only", () => {
  const body = new TermsDocument(text).body;
  assert.ok(!body.startsWith("# "));
  assert.ok(body.startsWith("**Version "));
});
