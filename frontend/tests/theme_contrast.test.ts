// DL-172: every text of the dark theme reads at 4.5:1 or more, and every mark at 3:1 or more, against the lightest
// colour that can be behind it, gradients included (WCAG 1.4.3, 1.4.11). Colours are read from theme.css itself.
// Run with Node's own test runner (no dependency): pnpm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const css = readFileSync(new URL("../src/theme/theme.css", import.meta.url), "utf8");
const declared = new Map([...css.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map((m) => [m[1]!, m[2]!.trim()]));

type Rgb = [number, number, number];
function hex(value: string): Rgb {
  const h = value.slice(1);
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as Rgb;
}
/** A token's colour: a hex code, another token, or a color-mix of two over sRGB. */
function colour(value: string): Rgb {
  const v = value.trim();
  if (v.startsWith("#")) return hex(v);
  const ref = /^var\((--[\w-]+)\)$/.exec(v);
  if (ref) return colour(declared.get(ref[1]!) ?? assert.fail(`${ref[1]} is not declared`));
  const mix = /^color-mix\(in srgb, (.+) (\d+)%, (.+)\)$/.exec(v);
  if (mix) {
    const [a, share, b] = [colour(mix[1]!), Number(mix[2]) / 100, colour(mix[3]!)];
    return a.map((c, i) => Math.round(c * share + b[i]! * (1 - share))) as Rgb;
  }
  return assert.fail(`not a colour: ${v}`);
}
const token = (name: string) => colour(`var(${name})`);
/** Where a gradient is behind text, its lightest point counts. */
const glowPeak = () => colour("color-mix(in srgb, var(--brand-4) 60%, var(--brand-2))");
function luminance([r, g, b]: Rgb): number {
  const lin = (c: number) => { const s = c / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}
function contrast(a: Rgb, b: Rgb): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}

const BACKGROUNDS = {
  card: () => token("--bg"),
  surface: () => token("--surface"),
  "owner message": () => token("--user"),
  "backdrop and hero, lightest stop": () => token("--brand-3"),
};

test("text roles read at 4.5:1 on every background", () => {
  for (const text of ["--text", "--muted", "--link"]) {
    for (const [where, bg] of Object.entries(BACKGROUNDS)) {
      const ratio = contrast(token(text), bg());
      assert.ok(ratio >= 4.5, `${text} on ${where}: ${ratio.toFixed(2)}:1`);
    }
  }
  assert.ok(contrast(token("--text"), glowPeak()) >= 4.5, "the current place's name on its glow");
});

test("text on fills and status text read at 4.5:1", () => {
  const pairs: [string, Rgb, Rgb][] = [
    ["text on the accent gradient, light end", token("--accent-text"), token("--brand-6")],
    ["text on the accent gradient, dark end", token("--accent-text"), token("--brand-5")],
    ["accent text on cards", token("--accent"), token("--bg")],
    ["error on cards", token("--error"), token("--bg")],
    ["error on its soft badge", token("--error"), token("--error-soft")],
    ["warning on cards", token("--warning"), token("--bg")],
    ["warning on a hero card", token("--warning"), token("--brand-3")],
    ["income on cards", token("--positive"), token("--bg")],
    ["text on the badge", token("--on-badge"), token("--badge")],
    ["text on the danger button", token("--on-danger"), token("--danger-bg")],
  ];
  for (const [what, fg, bg] of pairs) {
    const ratio = contrast(fg, bg);
    assert.ok(ratio >= 4.5, `${what}: ${ratio.toFixed(2)}:1`);
  }
});

// DL-174: the logo sits on the side menu, which is --bg.
test("marks read at 3:1 on cards", () => {
  for (const mark of ["--chart", "--chart-line", "--accent", "--border-strong", "--logo"]) {
    const ratio = contrast(token(mark), token("--bg"));
    assert.ok(ratio >= 3, `${mark}: ${ratio.toFixed(2)}:1`);
  }
});
