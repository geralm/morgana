// DL-174: Enter sends from a keyboard-first device and never from a touch screen, where it breaks the line and the
// send button sends. Shift+Enter and a word still being composed by an input method never send.
import assert from "node:assert/strict";
import { test } from "node:test";
import { EnterKeyPolicy } from "../src/chat/EnterKeyPolicy.ts";

const enter = { key: "Enter", shiftKey: false, isComposing: false };

test("with a keyboard, Enter sends and Shift+Enter breaks the line", () => {
  const policy = new EnterKeyPolicy(true);
  assert.equal(policy.sends(enter), true);
  assert.equal(policy.sends({ ...enter, shiftKey: true }), false);
  assert.equal(policy.sends({ ...enter, key: "a" }), false);
  assert.equal(policy.hint, "send");
});

test("on a touch screen, Enter never sends", () => {
  const policy = new EnterKeyPolicy(false);
  assert.equal(policy.sends(enter), false);
  assert.equal(policy.sends({ ...enter, shiftKey: true }), false);
  assert.equal(policy.hint, "enter");
});

test("Enter while an input method composes a word does not send", () => {
  assert.equal(new EnterKeyPolicy(true).sends({ ...enter, isComposing: true }), false);
});
