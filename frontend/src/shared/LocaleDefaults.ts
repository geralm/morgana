/** Setup defaults from the browser (FR-SET-1, DL-38): time zone from Intl, currency from the region.
 *
 * A browser locale carries no currency, so a small region → currency map is used. Unknown regions start on EUR
 * (DL-180); the owner picks another in the selector.
 */
export class LocaleDefaults {
  private static readonly EURO = ["AT", "BE", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR", "IE", "IT", "LT", "LU",
    "LV", "MT", "NL", "PT", "SI", "SK"];
  private static readonly CURRENCY_BY_REGION: Record<string, string> = {
    US: "USD", GB: "GBP", CA: "CAD", AU: "AUD", NZ: "NZD", CH: "CHF", SE: "SEK", NO: "NOK", DK: "DKK", PL: "PLN",
    CZ: "CZK", HU: "HUF", RO: "RON", JP: "JPY", CN: "CNY", IN: "INR", KR: "KRW", BR: "BRL", MX: "MXN", AR: "ARS",
    CL: "CLP", CO: "COP", PE: "PEN", UY: "UYU", ZA: "ZAR", TR: "TRY", IL: "ILS", SG: "SGD", HK: "HKD",
  };

  timezone(): string {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  }

  static readonly FALLBACK_CURRENCY = "EUR";

  currency(languages: readonly string[] = navigator.languages ?? [navigator.language]): string {
    for (const language of languages) {
      const region = this.region(language);
      if (region === null) {
        continue;
      }
      if (LocaleDefaults.EURO.includes(region)) {
        return "EUR";
      }
      const code = LocaleDefaults.CURRENCY_BY_REGION[region];
      if (code !== undefined) {
        return code;
      }
    }
    return LocaleDefaults.FALLBACK_CURRENCY;
  }

  private region(language: string): string | null {
    try {
      return new Intl.Locale(language).maximize().region ?? null;
    } catch {
      return null;
    }
  }
}
