import { useCallback, useEffect, useMemo, useState } from "react";
import { SimpleChart } from "../charts/SimpleChart";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { Field } from "../shell/Field";
import { DateFormatter } from "../shared/DateFormatter";
import { MoneyFormatter } from "../shared/MoneyFormatter";
import { useI18n } from "../shared/i18n/I18n";
import type { MessageKey } from "../shared/i18n/en";
import { useLiveRefresh } from "../shared/LiveRefresh";
import { ProductMarks, type TagMark } from "../shared/ProductMarks";
import type { ApiError } from "../types/api";
import type { QueryAnswer } from "../types/dashboard";
import { SPENDING_RECORDS } from "./OverviewTab";
import { EquivalencesSection } from "../shell/settings/EquivalencesSection";
import { ProductFormView } from "./ProductFormView";

interface ProductRow {
  key: string;
  equivalence_group_id: string | null;
  texts: string[];
  count: number;
  quantity: string;
  amount_minor: number;
  unread: number;
  hint: string | null;
  tags: TagMark[];
}

const BASES = ["paid_unit_price", "listed_unit_price", "per_package", "per_kg", "per_l"] as const;
const PRODUCT_RECORDS = [...SPENDING_RECORDS, "equivalence_group", "equivalence_member", "hint", "item_tag"];

/** DL-121: products ranked by how often they are bought (or by what was spent on them), as the engine's `rank`
 * gives them; a product opens its price history on a basis, with what was left out (FR-ANA-7, FR-CLS-9). */
export function ProductsTab() {
  const i18n = useI18n();
  const services = useServices();
  const money = useMemo(() => new MoneyFormatter(i18n.language), [i18n]);
  const quantities = useMemo(() => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 3 }), [i18n]);
  const [metric, setMetric] = useState<"count" | "amount">("count");
  const [ranked, setRanked] = useState<{ answer: QueryAnswer; rows: ProductRow[] } | null>(null);
  const [open, setOpen] = useState<ProductRow | null>(null);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const answer = await services.analysis.rank({ by: "product", metric, top_n: 100 });
    setError(answer.ok ? null : answer.error);
    if (answer.ok) setRanked({ answer: answer.data, rows: answer.data.rows as unknown as ProductRow[] });
  }, [services, metric]);
  useLiveRefresh(PRODUCT_RECORDS, () => void load());
  useEffect(() => {
    void load();
  }, [load]);

  if (adding) return <ProductFormView onDone={() => { setAdding(false); void load(); }} />;
  if (open && ranked) return <PriceHistory product={open} currency={ranked.answer.currency} onBack={() => setOpen(null)} />;
  const left = ranked ? Number((ranked.answer.excluded_pending as { count?: number }).count ?? 0) : 0;
  return (
    <div className="products">
      <div className="row between products-head">
      <div className="segmented" role="radiogroup" aria-label={i18n.t("products.rankBy")}>
        {(["count", "amount"] as const).map((m) => (
          <button key={m} type="button" role="radio" aria-checked={metric === m} className={metric === m ? "current" : ""}
            onClick={() => setMetric(m)}>{i18n.t(`products.metric.${m}`)}</button>
        ))}
      </div>
        <button type="button" className="primary" onClick={() => setAdding(true)}>+ {i18n.t("products.add")}</button>
      </div>
      <ErrorText error={error} />
      {ranked && ranked.rows.length === 0 && <p className="muted">{i18n.t("products.none")}</p>}
      {ranked && ranked.rows.length > 0 && (
        // owner testing note 3: one row per product, its figures in columns; the product opens its price history
        <div className="table-scroll">
          <table className="data-table products-table">
            <thead>
              <tr>
                <th scope="col">{i18n.t("products.col.product")}</th>
                <th scope="col" className="num" aria-sort={metric === "count" ? "descending" : undefined}>{i18n.t("products.col.count")}</th>
                <th scope="col" className="num">{i18n.t("products.col.quantity")}</th>
                <th scope="col" className="num" aria-sort={metric === "amount" ? "descending" : undefined}>{i18n.t("products.col.amount")}</th>
              </tr>
            </thead>
            <tbody>
              {ranked.rows.map((p) => (
                <tr key={p.equivalence_group_id ?? p.key} onClick={() => setOpen(p)}>
                  <th scope="row">
                    <button type="button" className="link" onClick={(e) => { e.stopPropagation(); setOpen(p); }}>{p.key}</button>
                    <ProductMarks hint={p.hint} tags={p.tags} />
                    {p.equivalence_group_id && <small className="muted">{i18n.t("products.group")}</small>}
                  </th>
                  <td className="num">{p.count}</td>
                  <td className="num">{quantities.format(Number(p.quantity))}</td>
                  <td className="num">
                    {/* FR-ANA-5: purchases whose price could not be read are not in the amount; never shown as 0 */}
                    {p.unread >= p.count ? <span title={i18n.t("products.unreadAll")}>—</span>
                      : money.fromMinor(p.amount_minor, ranked.answer.currency)}
                    {p.unread > 0 && p.unread < p.count && <small className="muted unread-note">{i18n.t("products.unreadSome", { count: p.unread })}</small>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {left > 0 && <small className="muted">{i18n.t("chart.pending", { count: left })}</small>}
      <EquivalencesSection />
    </div>
  );
}

/** One product's price per purchase on a basis (FR-ANA-7). Lines with an unread value or lacking what the basis needs
 * are left out and counted (FR-ANA-5). */
function PriceHistory({ product, currency, onBack }: { product: ProductRow; currency: string; onBack: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const money = useMemo(() => new MoneyFormatter(i18n.language), [i18n]);
  const dates = useMemo(() => new DateFormatter(i18n.language, null), [i18n]);
  const [basis, setBasis] = useState<(typeof BASES)[number]>("paid_unit_price");
  const [answer, setAnswer] = useState<QueryAnswer | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const which = product.equivalence_group_id ? { equivalence_group_id: product.equivalence_group_id }
      : { item_text: product.texts[0] ?? product.key };
    const found = await services.analysis.priceHistory({ basis, ...which });
    setError(found.ok ? null : found.error);
    setAnswer(found.ok ? found.data : null);
  }, [services, product, basis]);
  useLiveRefresh(PRODUCT_RECORDS, () => void load());
  useEffect(() => {
    void load();
  }, [load]);

  const rows = (answer?.rows ?? []) as { date: string; merchant: string | null; text: string; price_minor: number; movement_id: string }[];
  const missing = Number((answer?.excluded_missing_data as { count?: number } | undefined)?.count ?? 0);
  const pending = Number((answer?.excluded_pending as { count?: number } | undefined)?.count ?? 0);
  const totals = (answer?.totals ?? {}) as { min_minor?: number; max_minor?: number; first_minor?: number; last_minor?: number };
  return (
    <div className="price-history">
      <button type="button" className="link" onClick={onBack}>← {i18n.t("products.back")}</button>
      <h2>{product.key}</h2>
      {product.equivalence_group_id && <p className="muted">{product.texts.join(" · ")}</p>}
      <Field label={i18n.t("products.basis")}>
        <select value={basis} onChange={(e) => setBasis(e.target.value as (typeof BASES)[number])}>
          {BASES.map((b) => <option key={b} value={b}>{i18n.t(`chart.basis.${b}` as MessageKey)}</option>)}
        </select>
      </Field>
      <ErrorText error={error} />
      {answer && rows.length > 0 && (
        <>
          <p>{i18n.t("products.range", { min: money.fromMinor(totals.min_minor ?? 0, currency),
                                         max: money.fromMinor(totals.max_minor ?? 0, currency),
                                         first: money.fromMinor(totals.first_minor ?? 0, currency),
                                         last: money.fromMinor(totals.last_minor ?? 0, currency) })}</p>
          <SimpleChart chart={{ type: "chart", kind: "line", title: i18n.t("products.priceOver"), unit: "money", currency,
            labels: rows.map((r) => dates.date(r.date)), values: rows.map((r) => r.price_minor), basis,
            pending, missing, data_version: Number(answer.data_version) }} />
          <table className="price-table">
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}><td>{dates.date(r.date)}</td><td>{r.merchant ?? "—"}</td><td className="num">{money.fromMinor(r.price_minor, currency)}</td></tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {answer && rows.length === 0 && (
        <p className="muted">{i18n.t("products.noPrices")}{" "}
          {pending > 0 && i18n.t("chart.pending", { count: pending })} {missing > 0 && i18n.t("chart.missing", { count: missing })}</p>
      )}
    </div>
  );
}
