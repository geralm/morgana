import { useMemo } from "react";
import { MoneyFormatter } from "../shared/MoneyFormatter";
import { ProductMarks, type TagMark } from "../shared/ProductMarks";
import { useI18n } from "../shared/i18n/I18n";
import type { MessageKey } from "../shared/i18n/en";
import type { QueryAnswer } from "../types/dashboard";

interface PriceChangeRow {
  key: string;
  hint: string | null;
  tags?: TagMark[];
  before_minor: number;
  before_date: string;
  last_minor: number;
  last_date: string;
  last_merchant: string | null;
  change_minor: number;
  change_percent: string;
  basis: string;
}

/** DL-151: products whose price per unit paid changed between their last two purchases, as the engine lists them
 * (largest change first). Up or down is said with an arrow and a sign, never by color alone; nothing is computed.
 * DL-153: each row is compared like for like and says its basis (per kg, per litre, per piece or per unit paid). */
export function PriceChanges({ answer }: { answer: QueryAnswer }) {
  const i18n = useI18n();
  const money = useMemo(() => new MoneyFormatter(i18n.language), [i18n]);
  const percent = useMemo(() => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1,
                                                                         signDisplay: "always" }), [i18n]);
  const date = useMemo(() => new Intl.DateTimeFormat(i18n.language, { day: "numeric", month: "short",
                                                                      timeZone: "UTC" }), [i18n]);
  const rows = answer.rows as unknown as PriceChangeRow[];
  const pending = Number((answer.excluded_pending as { count?: number } | undefined)?.count ?? 0);
  const notComparable = Number(answer.totals.not_comparable ?? 0);
  return (
    <section className="chart" aria-labelledby="price-changes-title">
      <h3 id="price-changes-title" className="chart-title">{i18n.t("overview.priceChanges")}</h3>
      {rows.length === 0 ? <p className="muted">{i18n.t("overview.noPriceChanges")}</p> : (
        <ul className="price-changes">
          {rows.map((r) => {
            const up = r.change_minor > 0;
            return (
              <li key={r.key}>
                <span className="price-change-name">{r.key}<ProductMarks hint={r.hint} tags={r.tags} /></span>
                <span className="price-change-figure">
                  <span aria-hidden="true">{up ? "▲" : "▼"} </span>
                  {percent.format(Number(r.change_percent))} %
                  <span className="sr-only"> {i18n.t(up ? "overview.priceUp" : "overview.priceDown")}</span>
                </span>
                <small className="muted price-change-detail">
                  {i18n.t("overview.priceFromTo", {
                    before: money.fromMinor(r.before_minor, answer.currency), beforeDate: date.format(new Date(`${r.before_date}T00:00:00Z`)),
                    last: money.fromMinor(r.last_minor, answer.currency), lastDate: date.format(new Date(`${r.last_date}T00:00:00Z`)) })}
                  {" · "}{i18n.t(`chart.basis.${r.basis}` as MessageKey)}
                  {r.last_merchant && <> · {r.last_merchant}</>}
                </small>
              </li>
            );
          })}
        </ul>
      )}
      <p className="chart-notes muted">
        <span>{i18n.t("overview.priceLikeForLike")} </span>
        {notComparable > 0 && <span>{i18n.t("overview.priceNotComparable", { count: notComparable })} </span>}
        {pending > 0 && <span>{i18n.t("overview.priceUnread", { count: pending })} </span>}
        <span>{i18n.t("overview.priceAskAssistant")}</span>
      </p>
    </section>
  );
}
