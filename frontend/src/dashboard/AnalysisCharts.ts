import type { ChartAttachment } from "../types/api";
import type { QueryAnswer } from "../types/dashboard";

/** Turns query-engine answers into the chat's chart shape (DL-82), so the dashboard draws them with the same
 * `SimpleChart`. It only copies figures, never computes one (rule 2, FR-ANA-9). */
export class AnalysisCharts {
  constructor(private readonly monthLabel: (isoStart: string) => string) {}

  /** `compare` rows: one bar or point per period, the period's spending as the engine gave it. */
  perPeriod(answer: QueryAnswer, title: string, kind: "bar" | "line" = "bar"): ChartAttachment {
    const rows = answer.rows as { start: string; amount_minor: number; pending: number }[];
    return { type: "chart", kind, title, unit: "money", currency: answer.currency,
             labels: rows.map((r) => this.monthLabel(r.start)), values: rows.map((r) => r.amount_minor),
             basis: String(answer.basis), pending: this.pending(answer), missing: 0, data_version: Number(answer.data_version) };
  }

  /** `spending` rows grouped by category, merchant or account: one bar per group, largest first (the first `top`). */
  perGroup(answer: QueryAnswer, title: string, top?: number, noGroup?: string): ChartAttachment {
    const rows = [...(answer.rows as { group: string | null; amount_minor: number }[])]
      .sort((a, b) => b.amount_minor - a.amount_minor).slice(0, top);
    return { type: "chart", kind: "bar", title, unit: "money", currency: answer.currency,
             labels: rows.map((r) => r.group ?? noGroup ?? null), values: rows.map((r) => r.amount_minor),
             basis: String(answer.basis), pending: this.pending(answer), missing: 0,
             data_version: Number(answer.data_version) };
  }

  /** `rank` by product on the amount metric (DL-151): one bar per product, in the engine's order. */
  perProduct(answer: QueryAnswer, title: string): ChartAttachment {
    const rows = answer.rows as { key: string; amount_minor: number }[];
    return { type: "chart", kind: "bar", title, unit: "money", currency: answer.currency,
             labels: rows.map((r) => r.key), values: rows.map((r) => r.amount_minor), basis: String(answer.basis),
             pending: this.pending(answer), missing: 0, data_version: Number(answer.data_version) };
  }

  pending(answer: QueryAnswer): number {
    return Number((answer.excluded_pending as { count?: number } | undefined)?.count ?? 0);
  }
}
