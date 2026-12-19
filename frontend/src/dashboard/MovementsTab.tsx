import { useCallback, useEffect, useMemo, useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { Field } from "../shell/Field";
import { CategoryLabels } from "../shared/CategoryLabels";
import { DateFormatter } from "../shared/DateFormatter";
import { MoneyFormatter } from "../shared/MoneyFormatter";
import { useI18n } from "../shared/i18n/I18n";
import { useLiveRefresh } from "../shared/LiveRefresh";
import type { ApiError } from "../types/api";
import type { AccountView, MovementFilters, MovementRow, MovementStatus, MovementType } from "../types/dashboard";
import { MovementDetailView } from "./MovementDetail";
import { MovementFormView } from "./MovementForm";

export const MOVEMENT_TYPES: MovementType[] = ["expense", "refund", "income", "transfer", "reimbursement"];
export const MOVEMENT_RECORDS = ["movement", "item", "link", "evidence", "movement_tag", "item_tag", "receipt_discount"] as const;

/** What the movement views share: names and formats, read once when the tab opens. */
export interface MovementContext {
  currency: string;
  money: MoneyFormatter;
  dates: DateFormatter;
  categories: CategoryLabels;
  accounts: AccountView[];
}

const STATUSES: (MovementStatus | undefined)[] = [undefined, "to_confirm", "confirmed"];

/** DL-184: how many of a movement's needed values are given, as a bar and as text (colour is never the only
 * signal): green when complete, blue while values wait, yellow under 10%. The counts come from the server. */
export function CompletionBar({ resolved, needed }: { resolved: number; needed: number }) {
  const i18n = useI18n();
  const percent = needed === 0 ? 100 : Math.floor((resolved / needed) * 100);
  const tone = percent >= 100 ? "done" : percent < 10 ? "low" : "waiting";
  const label = i18n.t("movements.completion", { resolved, needed, percent });
  return (
    <span className={`completion completion-${tone}`} role="img" aria-label={label}>
      <span className="completion-track"><span className="completion-fill" style={{ width: `${percent}%` }} /></span>
      <small>{resolved} / {needed} · {percent}%</small>
    </span>
  );
}

/** FR-DSH-1, DL-123: every movement, newest first, 50 at a time, with filters by date, type, account, category and
 * text; the selector shows all, those to confirm or the confirmed ones (DL-184), beside a link to the documents
 * still waiting; a movement opens its detail; "Add" opens the form (FR-DSH-2). */
export function MovementsTab({ onUnprocessed }: { onUnprocessed: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [context, setContext] = useState<MovementContext | null>(null);
  const [filters, setFilters] = useState<MovementFilters>({});
  const [rows, setRows] = useState<MovementRow[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [unread, setUnread] = useState(0);

  const loadUnread = useCallback(() => {
    void services.unprocessed.list("open").then((r) => r.ok && setUnread(r.data.open_count));
  }, [services]);
  useLiveRefresh(["unprocessed_item"], loadUnread);
  useEffect(loadUnread, [loadUnread]);

  useEffect(() => {
    void Promise.all([services.settings.get(), services.catalog.list(), services.accounts.list()]).then(([s, c, a]) => {
      if (!s.ok || !c.ok || !a.ok) {
        setError(!s.ok ? s.error : !c.ok ? c.error : !a.ok ? a.error : null);
        return;
      }
      setContext({ currency: s.data.home_currency ?? "EUR", money: new MoneyFormatter(i18n.language),
                   dates: new DateFormatter(i18n.language, s.data.timezone ?? null),
                   categories: new CategoryLabels(c.data.categories), accounts: a.data.accounts });
    });
  }, [services, i18n]);

  const load = useCallback(async (offset = 0) => {
    const page = await services.movements.list(filters, offset);
    if (!page.ok) {
      setError(page.error);
      return;
    }
    setError(null);
    setRows((current) => offset === 0 ? page.data.movements : [...current, ...page.data.movements]);
    setNext(page.data.next_offset);
  }, [services, filters]);

  useLiveRefresh(MOVEMENT_RECORDS, () => void load());
  useEffect(() => {
    void load();
  }, [load]);

  const set = (change: Partial<MovementFilters>) => setFilters((f) => ({ ...f, ...change }));
  const categories = useMemo(() => context?.categories.assignable() ?? [], [context]);
  if (!context) return <ErrorText error={error} />;
  if (open) return <MovementDetailView id={open} context={context} onBack={() => setOpen(null)} onOpen={setOpen} />;
  if (adding) return <MovementFormView context={context} onDone={() => { setAdding(false); void load(); }}
    onOpen={(id) => { setAdding(false); setOpen(id); }} />;

  return (
    <div className="movements">
      <div className="row between">
        <button type="button" className="primary" onClick={() => setAdding(true)}>{i18n.t("movements.add")}</button>
      </div>
      <div className="row between status-row">
        <div className="segmented" role="radiogroup" aria-label={i18n.t("movements.status")}>
          {STATUSES.map((status) => (
            <button key={status ?? "all"} type="button" role="radio" aria-checked={filters.status === status}
              className={filters.status === status ? "current" : ""} onClick={() => set({ status })}>{i18n.t(`movements.status.${status ?? "all"}`)}</button>
          ))}
        </div>
        {unread > 0 && <button type="button" className="link" onClick={onUnprocessed}>
          {i18n.t("movements.unread", { count: unread })}</button>}
      </div>
      <details className="filter-box">
        <summary>{i18n.t("movements.filters")}</summary>
        <div className="filters">
          <Field label={i18n.t("filters.text")}>
            <input type="search" value={filters.text ?? ""} onChange={(e) => set({ text: e.target.value || undefined })} />
          </Field>
          <Field label={i18n.t("filters.from")}>
            <input type="date" value={filters.date_from ?? ""} onChange={(e) => set({ date_from: e.target.value || undefined })} />
          </Field>
          <Field label={i18n.t("filters.to")}>
            <input type="date" value={filters.date_to ?? ""} onChange={(e) => set({ date_to: e.target.value || undefined })} />
          </Field>
          <Field label={i18n.t("movement.type")}>
            <select value={filters.type ?? ""} onChange={(e) => set({ type: (e.target.value || undefined) as MovementType | undefined })}>
              <option value="">{i18n.t("filters.any")}</option>
              {MOVEMENT_TYPES.map((t) => <option key={t} value={t}>{i18n.t(`movement.type.${t}`)}</option>)}
            </select>
          </Field>
          <Field label={i18n.t("movement.account")}>
            <select value={filters.account_id ?? ""} onChange={(e) => set({ account_id: e.target.value || undefined })}>
              <option value="">{i18n.t("filters.any")}</option>
              {context.accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </Field>
          <Field label={i18n.t("movement.category")}>
            <select value={filters.category_id ?? ""} onChange={(e) => set({ category_id: e.target.value || undefined })}>
              <option value="">{i18n.t("filters.any")}</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
            </select>
          </Field>
        </div>
        <label className="inline"><input type="checkbox" checked={filters.include_deleted ?? false}
          onChange={(e) => set({ include_deleted: e.target.checked || undefined })} />{i18n.t("filters.deleted")}</label>
      </details>
      <ErrorText error={error} />
      {rows.length === 0 && !error && <p className="muted">{i18n.t("movements.none")}</p>}
      <ul className="movement-list">
        {rows.map((m) => (
          <li key={m.id}>
            <button type="button" className={`movement-row ${m.lifecycle === "deleted" ? "deleted" : ""}`} onClick={() => setOpen(m.id)}>
              <span className="movement-main">
                <strong>{m.merchant ?? m.note ?? i18n.t(`movement.type.${m.type}`)}</strong>
                <small className="muted">
                  {m.date ? context.dates.date(m.date) : i18n.t("value.unread")} · {i18n.t(`movement.type.${m.type}`)}
                  {m.category && <> · {context.categories.label(m.category_id) || m.category}</>}
                  {m.item_count > 0 && <> · {i18n.t("movements.products", { count: m.item_count })}</>}
                </small>
                {m.lifecycle === "active" && <CompletionBar resolved={m.resolved} needed={m.needed} />}
              </span>
              <span className="movement-side">
                <span className={`amount ${m.type === "expense" ? "" : "in"}`}>
                  {m.amount_minor === null ? i18n.t("value.unread") : context.money.fromMinor(m.amount_minor, context.currency)}
                </span>
                {m.pending && <small className="pending-flag">{i18n.t("value.pendingShort")}</small>}
                {m.lifecycle === "deleted" && <small className="muted">{i18n.t("movement.deleted")}</small>}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {next !== null && <button type="button" onClick={() => void load(next)}>{i18n.t("movements.more")}</button>}
    </div>
  );
}
