import { useCallback, useEffect, useMemo, useState } from "react";
import { SimpleChart } from "../charts/SimpleChart";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { MoneyFormatter } from "../shared/MoneyFormatter";
import { useI18n } from "../shared/i18n/I18n";
import { useLiveRefresh } from "../shared/LiveRefresh";
import type { ApiError, ReviewCountEvent } from "../types/api";
import type { QueryAnswer } from "../types/dashboard";
import { AnalysisCharts } from "./AnalysisCharts";

export const SPENDING_RECORDS = ["movement", "item", "link", "category"] as const;

/** DL-119: net spending this month, by top-level category, net spending per month for the last 6 months, and the open
 * review and unprocessed counts. Every figure is the query engine's answer to the same call the assistant makes
 * (`compare_periods` for 6 months, `query_spending` for the month), so chat and dashboard agree (FR-ANA-9). */
export function OverviewTab({ onReview, onUnprocessed }: { onReview: () => void; onUnprocessed: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const money = useMemo(() => new MoneyFormatter(i18n.language), [i18n]);
  const charts = useMemo(() => new AnalysisCharts((start) => new Intl.DateTimeFormat(i18n.language,
    { month: "short", year: "2-digit", timeZone: "UTC" }).format(new Date(`${start}T00:00:00Z`))), [i18n]);
  const [months, setMonths] = useState<QueryAnswer | null>(null);
  const [month, setMonth] = useState<QueryAnswer | null>(null);
  const [counts, setCounts] = useState<{ reviews: number; unprocessed: number }>({ reviews: 0, unprocessed: 0 });
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const trend = await services.analysis.compare({ months: 6 });
    if (!trend.ok) {
      setError(trend.error);
      return;
    }
    const current = trend.data.rows[trend.data.rows.length - 1] as { start: string; end: string };
    const byCategory = await services.analysis.spending({ date_from: current.start, date_to: current.end,
                                                          group_by: "top_category" });
    if (!byCategory.ok) {
      setError(byCategory.error);
      return;
    }
    setError(null);
    setMonths(trend.data);
    setMonth(byCategory.data);
  }, [services]);
  const loadCounts = useCallback(async () => {
    const [reviews, unprocessed] = await Promise.all([services.review.list(), services.unprocessed.list("open")]);
    setCounts({ reviews: reviews.ok ? reviews.data.cards.length : 0,
                unprocessed: unprocessed.ok ? unprocessed.data.open_count : 0 });
  }, [services]);

  useLiveRefresh(SPENDING_RECORDS, () => void load());
  useLiveRefresh(["unprocessed_item"], () => void loadCounts());
  useEffect(() => {
    void load();
    void loadCounts();
    return services.events.on("review_count_changed",
      (data) => setCounts((c) => ({ ...c, reviews: (data as ReviewCountEvent).open })));
  }, [services, load, loadCounts]);

  // The month's figure is the last row of the 6-month comparison: whole movements, as the chart below and the
  // assistant's "how much this month" count it. The category split counts product by product (FR-ANA-2), so its
  // sum can differ when a product line could not be read; its own left-out count is shown under it.
  const current = months ? months.rows[months.rows.length - 1] as { amount_minor: number; pending: number } : null;
  const total = current ? current.amount_minor : null;
  const pending = current ? current.pending : 0;
  return (
    <div className="overview">
      <ErrorText error={error} />
      <div className="stat-row">
        <section className="stat" aria-label={i18n.t("overview.thisMonth")}>
          <h2>{i18n.t("overview.thisMonth")}</h2>
          <p className="stat-value">{total === null || !months ? "…" : money.fromMinor(total, months.currency)}</p>
          <small className="muted">{i18n.t("chart.basis.net")}
            {pending > 0 && <> · {i18n.t("chart.pending", { count: pending })}</>}</small>
        </section>
        <button type="button" className="stat" onClick={onReview}>
          <h2>{i18n.t("overview.reviews")}</h2>
          <p className="stat-value">{counts.reviews}</p>
        </button>
        <button type="button" className={`stat ${counts.unprocessed > 0 ? "warn" : ""}`} onClick={onUnprocessed}>
          <h2>{i18n.t("overview.unprocessed")}</h2>
          <p className="stat-value">{counts.unprocessed}</p>
        </button>
      </div>
      {month && month.rows.length > 0 && <SimpleChart chart={charts.perGroup(month, i18n.t("overview.byCategory"))} />}
      {month && month.rows.length === 0 && <p className="muted">{i18n.t("overview.nothingThisMonth")}</p>}
      {months && <SimpleChart chart={charts.perPeriod(months, i18n.t("overview.trend"), "line")} />}
    </div>
  );
}
