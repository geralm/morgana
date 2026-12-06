/** The small part of Markdown the assistant writes (owner testing note 6): headings, paragraphs, bullet and numbered
 * lists (one nested level), tables, code blocks and rules; inside them bold, italic and inline code. The result is a
 * plain tree that MarkdownText turns into React elements: raw HTML is never produced, so any model text is safe.
 * Unfinished syntax (a reply still streaming) is shown as written. */

export type Inline =
  | { kind: "text"; text: string }
  | { kind: "strong"; children: Inline[] }
  | { kind: "em"; children: Inline[] }
  | { kind: "code"; text: string };

export type Align = "left" | "center" | "right" | null;

export interface ListItem {
  content: Inline[];
  children: ListBlock | null;
}

export interface ListBlock {
  kind: "list";
  ordered: boolean;
  start: number;
  items: ListItem[];
}

export type Block =
  | { kind: "heading"; level: number; content: Inline[] }
  | { kind: "paragraph"; lines: Inline[][] }
  | ListBlock
  | { kind: "table"; header: Inline[][]; align: Align[]; rows: Inline[][][] }
  | { kind: "code"; text: string }
  | { kind: "rule" };

export class MarkdownParser {
  private static readonly HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
  private static readonly ITEM = /^(\s*)([-*+]|(\d{1,9})[.)])\s+(.*)$/;
  private static readonly RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
  private static readonly FENCE = /^\s*```/;
  private static readonly SEPARATOR = /^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$/;

  parse(source: string): Block[] {
    const lines = source.replace(/\r\n?/g, "\n").split("\n");
    const blocks: Block[] = [];
    let i = 0;
    while (i < lines.length) {
      const line = this.at(lines, i);
      if (line.trim() === "") { i += 1; continue; }
      if (MarkdownParser.FENCE.test(line)) { i = this.code(lines, i, blocks); continue; }
      const heading = MarkdownParser.HEADING.exec(line);
      if (heading) { blocks.push({ kind: "heading", level: (heading[1] ?? "").length, content: this.inline((heading[2] ?? "")) }); i += 1; continue; }
      if (MarkdownParser.RULE.test(line)) { blocks.push({ kind: "rule" }); i += 1; continue; }
      if (this.isTableStart(lines, i)) { i = this.table(lines, i, blocks); continue; }
      if (MarkdownParser.ITEM.test(line)) { i = this.list(lines, i, blocks); continue; }
      i = this.paragraph(lines, i, blocks);
    }
    return blocks;
  }

  /** Bold (`**x**` or `__x__`), italic (`*x*`), inline code (`` `x` ``); an unclosed marker stays as text. */
  inline(text: string): Inline[] {
    const out: Inline[] = [];
    let plain = "";
    let i = 0;
    const flush = () => { if (plain) { out.push({ kind: "text", text: plain }); plain = ""; } };
    while (i < text.length) {
      const rest = text.slice(i);
      if (rest.startsWith("`")) {
        const end = text.indexOf("`", i + 1);
        if (end > i + 1) { flush(); out.push({ kind: "code", text: text.slice(i + 1, end) }); i = end + 1; continue; }
      }
      const strong = rest.startsWith("**") ? "**" : rest.startsWith("__") ? "__" : null;
      if (strong) {
        const end = text.indexOf(strong, i + 2);
        if (end > i + 2) { flush(); out.push({ kind: "strong", children: this.inline(text.slice(i + 2, end)) }); i = end + 2; continue; }
      }
      if (rest.startsWith("*") && !rest.startsWith("**") && rest.length > 1 && rest[1] !== " ") {
        const end = this.closingStar(text, i + 1);
        if (end > i + 1) { flush(); out.push({ kind: "em", children: this.inline(text.slice(i + 1, end)) }); i = end + 1; continue; }
      }
      plain += text[i];
      i += 1;
    }
    flush();
    return out;
  }

  /** The line at `i`, or "" past the end. */
  private at(lines: string[], i: number): string {
    return lines[i] ?? "";
  }

  private closingStar(text: string, from: number): number {
    for (let j = from; j < text.length; j += 1) {
      if (text[j] === "*" && text[j + 1] !== "*" && text[j - 1] !== " " && text[j - 1] !== "*") return j;
      if (text[j] === "*" && text[j + 1] === "*") j += 1;
    }
    return -1;
  }

  private code(lines: string[], start: number, blocks: Block[]): number {
    const body: string[] = [];
    let i = start + 1;
    while (i < lines.length && !MarkdownParser.FENCE.test(this.at(lines, i))) { body.push(this.at(lines, i)); i += 1; }
    blocks.push({ kind: "code", text: body.join("\n") });
    return i + 1;
  }

  private isTableStart(lines: string[], i: number): boolean {
    return this.at(lines, i).includes("|") && i + 1 < lines.length && this.at(lines, i + 1).includes("-")
      && MarkdownParser.SEPARATOR.test(this.at(lines, i + 1));
  }

  private table(lines: string[], start: number, blocks: Block[]): number {
    const header = this.cells(this.at(lines, start));
    const align = this.cells(this.at(lines, start + 1)).map((c): Align => {
      const left = c.startsWith(":"), right = c.endsWith(":");
      return left && right ? "center" : right ? "right" : left ? "left" : null;
    });
    const rows: Inline[][][] = [];
    let i = start + 2;
    while (i < lines.length && this.at(lines, i).trim() !== "" && this.at(lines, i).includes("|")) {
      const cells = this.cells(this.at(lines, i));
      rows.push(header.map((_, k) => this.inline(cells[k] ?? "")));
      i += 1;
    }
    blocks.push({ kind: "table", header: header.map((h) => this.inline(h)), align, rows });
    return i;
  }

  private cells(line: string): string[] {
    let row = line.trim();
    if (row.startsWith("|")) row = row.slice(1);
    if (row.endsWith("|") && !row.endsWith("\\|")) row = row.slice(0, -1);
    return row.split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
  }

  private list(lines: string[], start: number, blocks: Block[]): number {
    const first = MarkdownParser.ITEM.exec(this.at(lines, start))!;
    const baseIndent = (first[1] ?? "").length;
    const top: ListBlock = { kind: "list", ordered: first[3] !== undefined, start: Number(first[3] ?? 1), items: [] };
    let i = start;
    while (i < lines.length) {
      const line = this.at(lines, i);
      if (line.trim() === "") {
        const next = this.at(lines, i + 1);
        if (next !== undefined && MarkdownParser.ITEM.test(next)) { i += 1; continue; }
        break;
      }
      const item = MarkdownParser.ITEM.exec(line);
      if (!item) {
        const last = top.items[top.items.length - 1];
        if (!last || !/^\s+/.test(line)) break;
        last.content.push({ kind: "text", text: " " }, ...this.inline(line.trim()));   // a wrapped item line
        i += 1;
        continue;
      }
      const indent = (item[1] ?? "").length;
      const ordered = item[3] !== undefined;
      if (indent > baseIndent && top.items.length > 0) {
        const parent = top.items[top.items.length - 1]!;
        parent.children ??= { kind: "list", ordered, start: Number(item[3] ?? 1), items: [] };
        parent.children.items.push({ content: this.inline((item[4] ?? "")), children: null });
      } else {
        if (ordered !== top.ordered) break;
        top.items.push({ content: this.inline((item[4] ?? "")), children: null });
      }
      i += 1;
    }
    blocks.push(top);
    return i;
  }

  private paragraph(lines: string[], start: number, blocks: Block[]): number {
    const out: Inline[][] = [];
    let i = start;
    while (i < lines.length) {
      const line = this.at(lines, i);
      if (line.trim() === "" || MarkdownParser.HEADING.test(line) || MarkdownParser.FENCE.test(line)
        || MarkdownParser.ITEM.test(line) || MarkdownParser.RULE.test(line) || this.isTableStart(lines, i)) break;
      out.push(this.inline(line.trim()));
      i += 1;
    }
    blocks.push({ kind: "paragraph", lines: out });
    return i;
  }
}
