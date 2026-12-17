/** The Terms of Use text (src/legal/TERMS.md, DL-177) and its version: the date in its "**Version YYYY-MM-DD**" line.
 * Kept free of build-tool imports so the Node tests can read it. */
export class TermsDocument {
  private static readonly VERSION = /^\*\*Version (\d{4}-\d{2}-\d{2})\*\*$/m;

  readonly text: string;

  constructor(text: string) {
    this.text = text;
  }

  get version(): string {
    const found = TermsDocument.VERSION.exec(this.text);
    if (!found?.[1]) throw new Error("TERMS.md has no **Version YYYY-MM-DD** line");
    return found[1];
  }

  /** The text without its title line, for a place that shows its own title. */
  get body(): string {
    return this.text.replace(/^# .*\n+/, "");
  }
}
