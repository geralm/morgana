/** Amounts for display (frontend.md §6). Amounts arrive as integers (minor units, or millionths for
 * costs); they are turned into decimal strings by moving the decimal point, never by float math. */
export class MoneyFormatter {
  constructor(private readonly locale: string) {}

  /** 1250 EUR → "12,50 €" (exponent from the currency: JPY has none). */
  fromMinor(minor: number, currency: string): string {
    return this.format(this.shift(minor, this.exponent(currency)), currency, this.exponent(currency));
  }

  /** Cost in millionths of the currency (DL-39), shown with up to 4 decimals. */
  fromMicros(micros: number, currency: string): string {
    return this.format(this.shift(micros, 6), currency, Math.max(this.exponent(currency), 4));
  }

  /** 1250 EUR → "12.50": the plain decimal for a form field, which the server reads back into minor units. */
  plain(minor: number, currency: string): string {
    return this.shift(minor, this.exponent(currency));
  }

  exponent(currency: string): number {
    try {
      return new Intl.NumberFormat("en", { style: "currency", currency }).resolvedOptions().maximumFractionDigits ?? 2;
    } catch {
      return 2;
    }
  }

  private shift(value: number, places: number): string {
    const sign = value < 0 ? "-" : "";
    const digits = String(Math.abs(Math.trunc(value))).padStart(places + 1, "0");
    return places === 0 ? sign + digits : `${sign}${digits.slice(0, -places)}.${digits.slice(-places)}`;
  }

  private format(decimal: string, currency: string, maxDigits: number): string {
    try {
      const formatter = new Intl.NumberFormat(this.locale, {
        style: "currency", currency, minimumFractionDigits: Math.min(this.exponent(currency), maxDigits),
        maximumFractionDigits: maxDigits,
      });
      // Intl accepts decimal strings exactly (no float rounding).
      return formatter.format(decimal as unknown as number);
    } catch {
      return `${decimal} ${currency}`;
    }
  }
}
