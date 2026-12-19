/** A file's size as people read it ("240 KB", "1.2 MB"), in the app's language. */
export class FileSizeFormatter {
  constructor(private readonly language: string) {}

  format(bytes: number): string {
    const [value, unit] = bytes >= 1_000_000 ? [bytes / 1_000_000, "megabyte"] : [Math.max(1, Math.round(bytes / 1_000)), "kilobyte"];
    return new Intl.NumberFormat(this.language, { style: "unit", unit, unitDisplay: "short", maximumFractionDigits: 1 })
      .format(value);
  }
}
