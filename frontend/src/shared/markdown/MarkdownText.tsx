import { Fragment, useMemo, type CSSProperties, type ReactNode } from "react";
import { MarkdownParser, type Align, type Block, type Inline, type ListBlock } from "./MarkdownParser";

const parser = new MarkdownParser();

/** Formatted text (owner testing note 6): renders what MarkdownParser reads as React elements only, never as HTML.
 * Reusable anywhere model text is shown; a wide table scrolls sideways inside its own box. */
export function MarkdownText({ text, className }: { text: string; className?: string }) {
  const blocks = useMemo(() => parser.parse(text), [text]);
  return <div className={className ? `markdown ${className}` : "markdown"}>{blocks.map((b, i) => <BlockView key={i} block={b} />)}</div>;
}

function BlockView({ block }: { block: Block }) {
  switch (block.kind) {
    case "heading": {
      const Tag = `h${Math.min(block.level + 2, 6)}` as "h3" | "h4" | "h5" | "h6";   // below the screen's own headings
      return <Tag><Inlines items={block.content} /></Tag>;
    }
    case "paragraph":
      return <p>{block.lines.map((line, i) => <Fragment key={i}>{i > 0 && <br />}<Inlines items={line} /></Fragment>)}</p>;
    case "list":
      return <ListView list={block} />;
    case "table":
      return (
        <div className="markdown-table" tabIndex={0}>
          <table>
            <thead>
              <tr>{block.header.map((h, i) => <th key={i} style={align(block.align[i])}><Inlines items={h} /></th>)}</tr>
            </thead>
            <tbody>
              {block.rows.map((row, r) => (
                <tr key={r}>{row.map((cell, i) => (
                  <td key={i} style={align(block.align[i])} className={short(cell) || block.align[i] === "right" ? "nowrap" : undefined}>
                    <Inlines items={cell} />
                  </td>
                ))}</tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case "code":
      return <pre><code>{block.text}</code></pre>;
    case "rule":
      return <hr />;
  }
}

function ListView({ list }: { list: ListBlock }) {
  const items = list.items.map((item, i) => (
    <li key={i}><Inlines items={item.content} />{item.children && <ListView list={item.children} />}</li>
  ));
  return list.ordered ? <ol start={list.start}>{items}</ol> : <ul>{items}</ul>;
}

function Inlines({ items }: { items: Inline[] }): ReactNode {
  return items.map((item, i) => {
    switch (item.kind) {
      case "text": return <Fragment key={i}>{item.text}</Fragment>;
      case "strong": return <strong key={i}><Inlines items={item.children} /></strong>;
      case "em": return <em key={i}><Inlines items={item.children} /></em>;
      case "code": return <code key={i}>{item.text}</code>;
    }
  });
}

/** A short cell (an amount, a date, a count) stays on one line; long text wraps. */
function short(cell: Inline[]): boolean {
  return plainLength(cell) <= 16;
}

function plainLength(items: Inline[]): number {
  return items.reduce((n, i) => n + (i.kind === "text" || i.kind === "code" ? i.text.length : plainLength(i.children)), 0);
}

function align(value: Align | undefined): CSSProperties | undefined {
  return value ? { textAlign: value } : undefined;
}
