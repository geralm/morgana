// Owner testing note 6: MarkdownParser reads the Markdown the assistant writes into a plain tree; HTML is kept as
// text (it never becomes an element), and unfinished syntax of a streaming reply is shown as written.
// Run with Node's own test runner (no dependency): pnpm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { MarkdownParser } from "../src/shared/markdown/MarkdownParser.ts";

const parser = new MarkdownParser();

test("a table keeps its columns, alignment and inline bold", () => {
  const [intro, table] = parser.parse(
    "Estos son los gastos:\n\n| Fecha | Comercio | Importe |\n|---|:---:|---:|\n| 4 dic. | **ALDI** | 14,54 € |\n| 3 dic. | Delhaize |");
  assert.equal(intro?.kind, "paragraph");
  assert.ok(table?.kind === "table");
  assert.deepEqual(table.align, [null, "center", "right"]);
  assert.deepEqual(table.header.map((h) => h[0]), [{ kind: "text", text: "Fecha" }, { kind: "text", text: "Comercio" },
                                                    { kind: "text", text: "Importe" }]);
  assert.deepEqual(table.rows[0]?.[1], [{ kind: "strong", children: [{ kind: "text", text: "ALDI" }] }]);
  assert.deepEqual(table.rows[1]?.[2], []);   // a short row is padded, never shifted
});

test("lists: numbered with a nested bullet list, then the numbering continues", () => {
  const [list] = parser.parse("1. Uno\n2. Dos\n   - sub a\n   - sub b\n3. Tres");
  assert.ok(list?.kind === "list" && list.ordered);
  assert.equal(list.items.length, 3);
  assert.deepEqual(list.items[1]?.children?.items.map((i) => i.content), [[{ kind: "text", text: "sub a" }],
                                                                         [{ kind: "text", text: "sub b" }]]);
});

test("headings, rules, italic and inline code", () => {
  const blocks = parser.parse("## Resumen\n---\nTexto *importante* y `code`");
  assert.deepEqual(blocks.map((b) => b.kind), ["heading", "rule", "paragraph"]);
  assert.ok(blocks[2]?.kind === "paragraph");
  assert.deepEqual(blocks[2].lines[0]?.map((i) => i.kind), ["text", "em", "text", "code"]);
});

test("HTML stays text and never becomes an element", () => {
  const [p] = parser.parse("<img src=x onerror=alert(1)> **ok** <script>x</script>");
  assert.ok(p?.kind === "paragraph");
  const kinds = new Set(JSON.stringify(p).match(/"kind":"[a-z]+"/g));
  assert.deepEqual([...kinds].sort(), ['"kind":"paragraph"', '"kind":"strong"', '"kind":"text"']);
  assert.equal(p.lines[0]?.[0]?.kind === "text" && p.lines[0][0].text, "<img src=x onerror=alert(1)> ");
});

test("unfinished syntax while streaming, and a lone star, are shown as written", () => {
  assert.deepEqual(parser.parse("Has gastado **8,36"), [{ kind: "paragraph", lines: [[{ kind: "text", text: "Has gastado **8,36" }]] }]);
  assert.deepEqual(parser.parse("3 x 2*1L leche"), [{ kind: "paragraph", lines: [[{ kind: "text", text: "3 x 2*1L leche" }]] }]);
  assert.equal(parser.parse("| Fecha | Importe |\n|---|")[0]?.kind, "table");
});
