// DL-184: once the provider lists its models, the model Morgana suggests is preselected, unless the owner already
// chose one. Run with: pnpm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { ModelSuggestion } from "../src/shell/ModelSuggestion.ts";

const listed = [{ id: "gpt-6-mini", accepts_images: null }, { id: "gpt-6-sol", accepts_images: null, recommended: true }];

test("the suggested model is preselected when none is chosen", () => {
  assert.equal(new ModelSuggestion().pick(listed, ""), "gpt-6-sol");
});

test("a model the owner chose is kept", () => {
  assert.equal(new ModelSuggestion().pick(listed, "gpt-6-mini"), "gpt-6-mini");
});

test("no suggestion in the list leaves the choice to the owner", () => {
  assert.equal(new ModelSuggestion().pick([listed[0]], ""), "");
});
