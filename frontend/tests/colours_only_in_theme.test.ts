// DL-172: theme/theme.css is the one place for colours. No other stylesheet or component holds a colour code,
// so changing the brand is one file. Run with Node's own test runner (no dependency): pnpm test
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const SRC = new URL("../src/", import.meta.url).pathname;
const COLOUR = /#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b|\b(?:rgba?|hsla?)\(/;

function files(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === "fonts" ? [] : files(path);
    return /\.(css|tsx?)$/.test(entry.name) ? [path] : [];
  });
}

test("colour codes live only in theme.css", () => {
  const found = files(SRC).filter((path) => !path.endsWith("theme/theme.css")).flatMap((path) =>
    readFileSync(path, "utf8").split("\n").flatMap((line, i) => COLOUR.test(line) ? [`${path.slice(SRC.length)}:${i + 1}: ${line.trim()}`] : []));
  assert.deepEqual(found, []);
});
