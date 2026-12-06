/** Dates and times for display, in the owner's time zone (DL-26). */
export class DateFormatter {
  constructor(
    private readonly locale: string,
    private readonly timeZone: string | null,
  ) {}

  dateTime(iso: string): string {
    return new Intl.DateTimeFormat(this.locale, {
      dateStyle: "medium", timeStyle: "short", timeZone: this.timeZone ?? undefined,
    }).format(new Date(iso));
  }

  date(isoDate: string): string {
    // A business date (YYYY-MM-DD) has no time zone: format it as is.
    return new Intl.DateTimeFormat(this.locale, { dateStyle: "medium", timeZone: "UTC" }).format(
      new Date(`${isoDate}T00:00:00Z`),
    );
  }

  currentMonth(): string {
    const parts = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", timeZone: this.timeZone ?? undefined })
      .formatToParts(new Date());
    const year = parts.find((p) => p.type === "year")?.value ?? "1970";
    const month = parts.find((p) => p.type === "month")?.value ?? "01";
    return `${year}-${month}`;
  }
}
