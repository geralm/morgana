import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { SimpleChart } from "../charts/SimpleChart";
import { UndoButton } from "../chat/CompletionReport";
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
  const [renaming, setRenaming] = useState<string | null>(null);
  const [renamed, setRenamed] = useState<{ name: string; groupId: string } | null>(null);
  const [search, setSearch] = useState("");
  const rowKey = (p: ProductRow) => p.equivalence_group_id ?? p.key;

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
  // DL-175: the search only hides rows of the engine's answer; it changes no figure
  const needle = search.trim().toLowerCase();
  const shown = !ranked ? [] : !needle ? ranked.rows
    : ranked.rows.filter((p) => [p.key, ...p.texts].some((t) => t.toLowerCase().includes(needle)));
  return (
    <div className="products">
      <div className="row products-head">
        <label className="products-search">
          {i18n.t("products.search")}
          <input type="search" value={search} placeholder={i18n.t("products.searchHint")}
            onChange={(e) => setSearch(e.target.value)} />
        </label>
        <div className="products-sort">
          <span id="products-sort-label">{i18n.t("products.rankBy")}</span>
          <div className="segmented" role="radiogroup" aria-labelledby="products-sort-label">
            {(["count", "amount"] as const).map((m) => (
              <button key={m} type="button" role="radio" aria-checked={metric === m} className={metric === m ? "current" : ""}
                onClick={() => setMetric(m)}>{i18n.t(`products.metric.${m}`)}</button>
            ))}
          </div>
        </div>
        <button type="button" className="primary" onClick={() => setAdding(true)}>+ {i18n.t("products.add")}</button>
      </div>
      <ErrorText error={error} />
      {ranked && ranked.rows.length === 0 && <p className="muted">{i18n.t("products.none")}</p>}
      {ranked && ranked.rows.length > 0 && shown.length === 0 && <p className="muted">{i18n.t("products.noMatch")}</p>}
      {ranked && shown.length > 0 && (
        // owner testing note 3: one row per product, its figures in columns; the product opens its price history
        <div className="table-scroll table-card">
          <table className="data-table products-table">
            <thead>
              <tr>
                <th scope="col">{i18n.t("products.col.product")}</th>
                <th scope="col" className="num" aria-sort={metric === "count" ? "descending" : undefined}>{i18n.t("products.col.count")}</th>
                <th scope="col" className="num col-quantity">{i18n.t("products.col.quantity")}</th>
                <th scope="col" className="num" aria-sort={metric === "amount" ? "descending" : undefined}>{i18n.t("products.col.amount")}</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((p) => (
                <tr key={rowKey(p)} onClick={() => renaming === null && setOpen(p)}>
                  <th scope="row" className="product-cell">
                    {renaming === rowKey(p) ? (
                      <RenameForm product={p} onCancel={() => setRenaming(null)}
                        onDone={(name, groupId) => { setRenaming(null); setRenamed(groupId ? { name, groupId } : null); void load(); }} />
                    ) : (
                      <span className="product-line">
                        <button type="button" className="link product-name" title={p.texts.join(" · ")}
                          onClick={(e) => { e.stopPropagation(); setOpen(p); }}>{p.key}</button>
                        {p.equivalence_group_id && (
                          <span className="group-mark" role="img" title={`${i18n.t("products.group")}: ${p.texts.join(" · ")}`}
                            aria-label={i18n.t("products.group")}>⧉</span>
                        )}
                        <ProductMarks hint={p.hint} tags={p.tags} compact />
                        <button type="button" className="icon-button rename-button" aria-label={i18n.t("products.renameOf", { name: p.key })}
                          title={i18n.t("products.rename")} onClick={(e) => { e.stopPropagation(); setRenaming(rowKey(p)); }}>
                          <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor"
                            strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4" /></svg>
                        </button>
                      </span>
                    )}
                  </th>
                  <td className="num">{p.count}</td>
                  <td className="num col-quantity">{quantities.format(Number(p.quantity))}</td>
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
      {renamed && (
        <p className="row renamed-note" role="status">
          {i18n.t("products.renamed", { name: renamed.name })}
          <UndoButton groupId={renamed.groupId} currency={ranked?.answer.currency ?? ""} source="dashboard"
            onDone={() => { setRenamed(null); void load(); }} />
        </p>
      )}
      {left > 0 && <small className="muted">{i18n.t("chart.pending", { count: left })}</small>}
      <EquivalencesSection />
    </div>
  );
}

/** DL-155: rename a product in its row. The receipt text is never changed (rule 5): the new name is a product group
 * (FR-CLS-9) holding the product's texts, so the table, charts and chat show it, and it can be undone. A product that is
 * already a group is renamed. */
function RenameForm({ product, onCancel, onDone }: {
  product: ProductRow; onCancel: () => void; onDone: (name: string, groupId: string | null) => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [name, setName] = useState(product.key);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    const wanted = name.trim();
    if (!wanted || wanted === product.key) return onCancel();
    setBusy(true);
    const done = product.equivalence_group_id ? await services.accounts.updateGroup(product.equivalence_group_id, { name: wanted })
      : await services.accounts.createGroup(wanted, product.texts);
    setBusy(false);
    if (!done.ok) return setError(done.error);
    onDone(wanted, done.data.group_id);
  }

  return (
    <form className="rename-form" onSubmit={(e) => void save(e)} onClick={(e) => e.stopPropagation()}>
      <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} autoFocus
        aria-label={i18n.t("products.newNameOf", { name: product.key })}
        onKeyDown={(e) => { if (e.key === "Escape") onCancel(); }} />
      <small className="muted">{i18n.t("products.renameHint", { text: product.texts.join(" · ") })}</small>
      <ErrorText error={error} />
      <span className="row">
        <button type="submit" className="primary" disabled={busy}>{i18n.t("movements.save")}</button>
        <button type="button" className="link" onClick={onCancel}>{i18n.t("products.cancel")}</button>
      </span>
    </form>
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
      {/* DL-155: the receipt texts under the name, and the quantity the compact table leaves out on phones */}
      {(product.equivalence_group_id || product.texts.some((t) => t !== product.key)) &&
        <p className="muted">{i18n.t("products.receiptTexts", { texts: product.texts.join(" · ") })}</p>}
      <p className="muted">{i18n.t("products.boughtSummary", { count: product.count,
        quantity: new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 3 }).format(Number(product.quantity)) })}</p>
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
