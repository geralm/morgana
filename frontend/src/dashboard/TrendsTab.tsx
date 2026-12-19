import { useCallback, useEffect, useMemo, useState } from "react";
import { SimpleChart } from "../charts/SimpleChart";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { Field } from "../shell/Field";
import { useI18n } from "../shared/i18n/I18n";
import { useLiveRefresh } from "../shared/LiveRefresh";
import type { ApiError } from "../types/api";
import type { QueryAnswer } from "../types/dashboard";
import { AnalysisCharts } from "./AnalysisCharts";
import { SPENDING_RECORDS } from "./OverviewTab";

const SPANS = [3, 6, 12] as const;
type Grouping = "top_category" | "category" | "merchant" | "account";

/** Trends (FR-DSH-1): spending per month over 3, 6 or 12 months, and spending in a chosen period grouped by
 * category, subcategory, merchant or account. Figures are the query engine's (FR-ANA-4, FR-ANA-9). */
export function TrendsTab() {
  const i18n = useI18n();
  const services = useServices();
  const charts = useMemo(() => new AnalysisCharts((start) => new Intl.DateTimeFormat(i18n.language,
    { month: "short", year: "2-digit", timeZone: "UTC" }).format(new Date(`${start}T00:00:00Z`))), [i18n]);
  const [span, setSpan] = useState<(typeof SPANS)[number]>(6);
  const [net, setNet] = useState(true);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [grouping, setGrouping] = useState<Grouping>("top_category");
  const [months, setMonths] = useState<QueryAnswer | null>(null);
  const [groups, setGroups] = useState<QueryAnswer | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const trend = await services.analysis.compare({ months: span, net });
    if (!trend.ok) {
      setError(trend.error);
      return;
    }
    const first = trend.data.rows[0] as { start: string };
    const last = trend.data.rows[trend.data.rows.length - 1] as { end: string };
    const split = await services.analysis.spending({ date_from: from || first.start, date_to: to || last.end,
                                                     group_by: grouping, net });
    if (!split.ok) {
      setError(split.error);
      return;
    }
    setError(null);
    setMonths(trend.data);
    setGroups(split.data);
  }, [services, span, net, from, to, grouping]);

  useLiveRefresh(SPENDING_RECORDS, () => void load());
  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="trends">
      <div className="row wrap">
        <div className="segmented" role="radiogroup" aria-label={i18n.t("trends.span")}>
          {SPANS.map((n) => (
            <button key={n} type="button" role="radio" aria-checked={span === n} className={span === n ? "current" : ""}
              onClick={() => setSpan(n)}>{i18n.t("trends.months", { count: n })}</button>
          ))}
        </div>
        <label className="inline">
          <input type="checkbox" checked={!net} onChange={(e) => setNet(!e.target.checked)} />
          {i18n.t("trends.gross")}
        </label>
      </div>
      <ErrorText error={error} />
      {months && <SimpleChart chart={charts.perPeriod(months, i18n.t("trends.perMonth", { count: span }))} />}
      <h2>{i18n.t("trends.split")}</h2>
      <div className="filters">
        <Field label={i18n.t("filters.from")}><input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label={i18n.t("filters.to")}><input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
        <Field label={i18n.t("trends.groupBy")}>
          <select value={grouping} onChange={(e) => setGrouping(e.target.value as Grouping)}>
            {(["top_category", "category", "merchant", "account"] as const).map((g) => (
              <option key={g} value={g}>{i18n.t(`trends.by.${g}`)}</option>
            ))}
          </select>
        </Field>
      </div>
      {!from && !to && <small className="muted">{i18n.t("trends.wholeSpan")}</small>}
      {groups && groups.rows.length > 0 && <SimpleChart chart={charts.perGroup(groups, i18n.t(`trends.by.${grouping}`), undefined,
        grouping.includes("category") ? i18n.t("movement.noCategory") : undefined)} />}
      {groups && groups.rows.length === 0 && <p className="muted">{i18n.t("trends.nothing")}</p>}
    </div>
  );
}
