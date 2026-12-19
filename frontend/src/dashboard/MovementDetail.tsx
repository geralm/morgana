import { useCallback, useEffect, useState, type FormEvent } from "react";
import { EvidenceLink } from "../cards/CardEvidence";
import { UndoButton } from "../chat/CompletionReport";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { Field } from "../shell/Field";
import { useI18n } from "../shared/i18n/I18n";
import { useLiveRefresh } from "../shared/LiveRefresh";
import type { MessageKey } from "../shared/i18n/en";
import type { ApiError } from "../types/api";
import type { HistoryEntry, ItemCheck, ItemFormBody, MovementBrief, MovementDetail, MovementItem, WriteResult } from "../types/dashboard";
import { HistoryFields } from "./HistoryFields";
import { MovementFormView } from "./MovementForm";
import { MOVEMENT_RECORDS, type MovementContext } from "./MovementsTab";

/** FR-DSH-1, FR-DSH-2, FR-EDT-3: one movement with its products, discounts, the evidence each value was read from,
 * its links and its history. Every change is a dashboard write through the operations layer (rule 1); history
 * entries can be undone by group (FR-EDT-3) and the movement returned to an earlier version (FR-EDT-4). */
export function MovementDetailView({ id, context, onBack, onOpen }: {
  id: string;
  context: MovementContext;
  onBack: () => void;
  onOpen: (id: string) => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [movement, setMovement] = useState<MovementDetail | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const found = await services.movements.get(id);
    if (found.ok) setMovement(found.data.movement);
    setError(found.ok ? null : found.error);
  }, [services, id]);
  useLiveRefresh(MOVEMENT_RECORDS, () => void load());
  useEffect(() => {
    setEditing(false);
    void load();
  }, [load]);

  async function write(run: () => Promise<{ ok: boolean; error?: ApiError }>) {
    setBusy(true);
    const answer = await run();
    setBusy(false);
    setDeleting(false);
    setError(answer.ok ? null : answer.error ?? null);
    void load();
  }

  if (!movement) return <><button type="button" className="link" onClick={onBack}>← {i18n.t("movements.backToList")}</button><ErrorText error={error} /></>;
  if (editing) return <MovementFormView context={context} movement={movement} onDone={() => { setEditing(false); void load(); }} />;

  const show = (minor: number | null) => minor === null ? i18n.t("value.unread") : context.money.fromMinor(minor, context.currency);
  const deleted = movement.lifecycle === "deleted";
  const evidenceOf = (itemId: string | null) => movement.evidence.filter((e) => e.item_id === itemId);
  return (
    <div className="movement-detail">
      <button type="button" className="link" onClick={onBack}>← {i18n.t("movements.backToList")}</button>
      <header className="detail-head">
        <h2>{movement.merchant ?? movement.note ?? i18n.t(`movement.type.${movement.type}`)}</h2>
        <p className={`detail-amount ${movement.amount_status === "pending" ? "pending-value" : ""}`}>{show(movement.amount_minor)}</p>
        {deleted && <p className="warning">{i18n.t("movement.deletedLong")}</p>}
      </header>
      <dl className="facts">
        <Fact label={i18n.t("movement.type")} value={i18n.t(`movement.type.${movement.type}`)} pending={movement.type_status === "pending"} />
        <Fact label={i18n.t("movement.date")} value={movement.date ? context.dates.date(movement.date) : null} pending={movement.date_status === "pending"} />
        <Fact label={i18n.t("movement.merchant")} value={movement.merchant} pending={movement.merchant_status === "pending"} />
        <Fact label={i18n.t("movement.account")} value={movement.account} />
        {movement.counter_account && <Fact label={i18n.t("movement.counterAccount")} value={movement.counter_account} />}
        <Fact label={i18n.t("movement.category")} value={context.categories.label(movement.category_id) || movement.category}
          pending={movement.category_status === "pending"} />
        {movement.tags.length > 0 && <Fact label={i18n.t("movement.tags")} value={movement.tags.map((t) => context.categories.label(t)).join(", ")} />}
        {movement.note && <Fact label={i18n.t("movement.note")} value={movement.note} />}
        {movement.original_amount_text && <Fact label={i18n.t("movement.asRead")} value={movement.original_amount_text} />}
      </dl>
      <Evidence list={evidenceOf(null)} />
      <div className="row wrap">
        {!deleted && <button type="button" disabled={busy} onClick={() => setEditing(true)}>{i18n.t("movements.edit")}</button>}
        {!deleted && !deleting && <button type="button" className="danger-link" disabled={busy} onClick={() => setDeleting(true)}>{i18n.t("movements.delete")}</button>}
        {deleting && <>
          <span>{i18n.t("movements.deleteAsk")}</span>
          <button type="button" className="primary" disabled={busy} onClick={() => void write(() => services.movements.remove(movement.id))}>{i18n.t("movements.delete")}</button>
          <button type="button" className="link" onClick={() => setDeleting(false)}>{i18n.t("report.cancel")}</button>
        </>}
        {deleted && <button type="button" disabled={busy} onClick={() => void write(() => services.movements.restore(movement.id))}>{i18n.t("movements.restore")}</button>}
      </div>
      <ErrorText error={error} />

      {movement.items.length > 0 && (
        <section>
          <h3>{i18n.t("movement.products")}</h3>
          <ul className="item-list">
            {movement.items.map((item) => <ItemRow key={item.id} item={item} context={context} readOnly={deleted}
              evidence={evidenceOf(item.id)} onSaved={() => void load()} />)}
          </ul>
        </section>
      )}
      {movement.discounts.length > 0 && (
        <section>
          <h3>{i18n.t("movement.discounts")}</h3>
          <ul>{movement.discounts.map((d) => <li key={d.id}>{d.text ?? "—"}: {show(d.amount_minor)}</li>)}</ul>
        </section>
      )}
      <Links movement={movement} context={context} onOpen={onOpen} onChanged={() => void load()} />
      <History movement={movement} context={context} onChanged={() => void load()} />
    </div>
  );
}

function Fact({ label, value, pending = false }: { label: string; value: string | null | undefined; pending?: boolean }) {
  const i18n = useI18n();
  return (
    <div className={pending ? "pending-value" : ""}>
      <dt>{label}</dt>
      <dd>{value || (pending ? i18n.t("value.unread") : "—")}{pending && value ? ` · ${i18n.t("value.pendingShort")}` : ""}</dd>
    </div>
  );
}

/** The words each value was read from, with a link to the original file (FR-EXT-5, rule 5). */
function Evidence({ list }: { list: MovementDetail["evidence"] }) {
  const i18n = useI18n();
  if (list.length === 0) return null;
  return (
    <details className="evidence">
      <summary>{i18n.t("card.evidence")}</summary>
      {list.map((e) => (
        <blockquote key={e.id}>
          <small className="muted">{e.field}</small> {e.source_text ?? ""}{" "}
          <a className="link" target="_blank" rel="noopener noreferrer"
            href={e.page ? EvidenceLink.page(e.document_id, e.page) : EvidenceLink.file(e.document_id)}>{i18n.t("movement.original")}</a>
        </blockquote>
      ))}
    </details>
  );
}

const CHECK_DELAY_MS = 400;

/** A product line; "Edit" changes its amounts, quantity or category (FR-DSH-2; the category teaches the hint, FR-DSH-4). */
function ItemRow({ item, context, readOnly, evidence, onSaved }: {
  item: MovementItem; context: MovementContext; readOnly: boolean; evidence: MovementDetail["evidence"]; onSaved: () => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const plain = (minor: number | null) => minor === null ? "" : context.money.plain(minor, context.currency);
  const start: Required<Omit<ItemFormBody, "tag_ids">> = { line_total: plain(item.line_total_minor),
    unit_price: plain(item.unit_price_minor), quantity: item.quantity ?? "", category_id: item.category_id ?? "" };
  const [form, setForm] = useState<typeof start | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [check, setCheck] = useState<ItemCheck | null>(null);
  // DL-184: a quantity or unit price that could not be read, saved still empty, is "not known" (DL-154), so it
  // stops waiting; any other field is sent only when changed.
  const waiting = { quantity: item.quantity_status === "pending", unit_price: item.unit_price_status === "pending" };
  const changed = (f: typeof start) => {
    const body: ItemFormBody = {};
    for (const key of Object.keys(start) as (keyof typeof start)[]) {
      const unknown = (key === "quantity" || key === "unit_price") && waiting[key] && !f[key].trim();
      if (f[key] !== start[key] || unknown) body[key] = f[key];
    }
    return body;
  };

  // DL-154: the server reads the values as they are typed (the same reading as saving), so a problem shows under
  // its field before Save, and a quantity × unit price that does not match the line total is a warning.
  const formKey = form ? JSON.stringify(changed(form)) : null;
  useEffect(() => {
    if (!form || formKey === "{}") {
      setCheck(null);
      return;
    }
    const timer = window.setTimeout(async () => {
      const answer = await services.movements.checkItem(item.id, changed(form));
      setCheck(answer.ok ? answer.data : null);
    }, CHECK_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [formKey, services, item.id]);
  const fieldError = (name: "line_total" | "unit_price" | "quantity") => {
    const code = check?.fields[name];
    return code ? i18n.t(`item.error.${code}` as MessageKey) : undefined;
  };
  const blocked = Boolean(check && Object.keys(check.fields).length > 0);
  const show = (minor: number | null) => minor === null ? i18n.t("value.unread") : context.money.fromMinor(minor, context.currency);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!form || blocked) return;
    const answer = await services.movements.updateItem(item.id, changed(form));
    setError(answer.ok ? null : answer.error);
    if (answer.ok) {
      setForm(null);
      setCheck(null);
      onSaved();
    }
  }

  return (
    <li className="item-row">
      <div className="row between">
        <span>{item.text}{item.package_size && <small className="muted"> · {item.package_size}</small>}</span>
        <strong className={item.line_total_status === "pending" ? "pending-value" : ""}>{show(item.line_total_minor)}</strong>
      </div>
      <small className="muted">
        {(item.quantity || waiting.quantity || waiting.unit_price) && <>
          <span className={waiting.quantity ? "pending-value" : ""}>{item.quantity ?? i18n.t("value.unread")}</span>
          {" × "}<span className={waiting.unit_price ? "pending-value" : ""}>{show(item.unit_price_minor)}</span> · </>}
        {item.discount_minor ? <>{i18n.t("movement.discount")} {show(item.discount_minor)} · </> : null}
        {context.categories.label(item.category_id) || item.category || i18n.t("movement.noCategory")}
        {item.decided_by === "agent" && <> · {i18n.t("card.decidedByAgent")}</>}
      </small>
      <Evidence list={evidence} />
      {!readOnly && form === null && <button type="button" className="link" onClick={() => setForm(start)}>{i18n.t("movements.editProduct")}</button>}
      {form && (
        <form className="item-form" onSubmit={(e) => void save(e)}>
          <div className="filters">
            <Field label={i18n.t("item.lineTotal")} error={fieldError("line_total")}><input inputMode="decimal" value={form.line_total} onChange={(e) => setForm({ ...form, line_total: e.target.value })} /></Field>
            <Field label={i18n.t("item.unitPrice")} error={fieldError("unit_price")} hint={i18n.t("item.emptyHint")}><input inputMode="decimal" value={form.unit_price} onChange={(e) => setForm({ ...form, unit_price: e.target.value })} /></Field>
            <Field label={i18n.t("item.quantity")} error={fieldError("quantity")} hint={i18n.t("item.emptyHint")}><input inputMode="decimal" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} /></Field>
            <Field label={i18n.t("movement.category")}>
              <select value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
                <option value="">{i18n.t("movement.noCategory")}</option>
                {context.categories.assignable().map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
              </select>
            </Field>
          </div>
          {check?.expected_minor != null && check.line_total_minor != null && (
            <p className="item-warning" role="status">{i18n.t("item.totalMismatch", {
              expected: show(check.expected_minor), total: show(check.line_total_minor) })}</p>
          )}
          <ErrorText error={error} />
          <div className="row">
            <button type="submit" className="primary" disabled={blocked}>{i18n.t("movements.save")}</button>
            <button type="button" className="link" onClick={() => { setForm(null); setError(null); setCheck(null); }}>{i18n.t("report.cancel")}</button>
          </div>
        </form>
      )}
    </li>
  );
}

/** Refund and reimbursement links (FR-LNK): open the other movement, unlink, or link a refund or reimbursement to its
 * expense. Over the VAL-2 limit the server refuses; the owner may confirm (DL-8). */
function Links({ movement, context, onOpen, onChanged }: {
  movement: MovementDetail; context: MovementContext; onOpen: (id: string) => void; onChanged: () => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [search, setSearch] = useState<string | null>(null);
  const [found, setFound] = useState<MovementBrief[]>([]);
  const [overLimit, setOverLimit] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const linkable = movement.type === "refund" || movement.type === "reimbursement";
  const kind = movement.type === "refund" ? "refund_of" : "reimbursement_of";

  useEffect(() => {
    if (search === null) return;
    const timer = window.setTimeout(() => {
      void services.movements.list({ type: "expense", text: search || undefined }).then((r) => r.ok && setFound(r.data.movements.slice(0, 10)));
    }, 250);
    return () => window.clearTimeout(timer);
  }, [services, search]);

  async function run(answer: Promise<{ ok: true; data: WriteResult } | { ok: false; error: ApiError }>, expenseId?: string) {
    const result = await answer;
    if (!result.ok && result.error.details.rule === "VAL-2" && expenseId) {
      setOverLimit(expenseId);
      setError(result.error);
      return;
    }
    setError(result.ok ? null : result.error);
    if (result.ok) {
      setSearch(null);
      setOverLimit(null);
      onChanged();
    }
  }

  if (movement.links.length === 0 && !linkable) return null;
  const brief = (m: MovementBrief | null) => m ? `${m.merchant ?? m.note ?? i18n.t(`movement.type.${m.type}`)} · ${m.date ? context.dates.date(m.date) : "—"} · ${m.amount_minor === null ? i18n.t("value.unread") : context.money.fromMinor(m.amount_minor, context.currency)}` : "—";
  return (
    <section>
      <h3>{i18n.t("movement.links")}</h3>
      <ul>
        {movement.links.map((l) => (
          <li key={l.id} className="row wrap">
            <span>{i18n.t(`link.${l.kind}.${l.role}` as MessageKey)}</span>
            {l.other && <button type="button" className="link" onClick={() => onOpen(l.other!.id)}>{brief(l.other)}</button>}
            {movement.lifecycle === "active" && <button type="button" className="danger-link" onClick={() => void run(services.movements.unlink(l.id))}>{i18n.t("movements.unlink")}</button>}
          </li>
        ))}
      </ul>
      {linkable && movement.lifecycle === "active" && search === null && (
        <button type="button" onClick={() => setSearch("")}>{i18n.t("movements.linkTo")}</button>
      )}
      {search !== null && (
        <div className="link-picker">
          <Field label={i18n.t("movements.findExpense")}><input type="search" value={search} onChange={(e) => setSearch(e.target.value)} /></Field>
          <ul>
            {found.map((m) => (
              <li key={m.id}>
                <button type="button" className="link" onClick={() => void run(services.movements.link(kind, movement.id, m.id), m.id)}>{brief(m)}</button>
              </li>
            ))}
          </ul>
          <button type="button" className="link" onClick={() => { setSearch(null); setOverLimit(null); setError(null); }}>{i18n.t("report.cancel")}</button>
        </div>
      )}
      <ErrorText error={error} />
      {overLimit && (
        <button type="button" className="primary" onClick={() => void run(services.movements.link(kind, movement.id, overLimit, true))}>
          {i18n.t("movements.linkAnyway")}
        </button>
      )}
    </section>
  );
}

/** FR-EDT-3: every change to this movement and its parts, newest first; Undo per change (the whole group, with a preview,
 * DL-102); "Back to this version" returns the movement to an earlier state (FR-EDT-4), shown first, applied on confirm. */
function History({ movement, context, onChanged }: { movement: MovementDetail; context: MovementContext; onChanged: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [revert, setRevert] = useState<{ version: number; preview: WriteResult } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const fields = new HistoryFields(context, (key) => i18n.t(key));
  const groups = movement.history.reduce<HistoryEntry[][]>((list, e) => {
    const last = list[list.length - 1];
    if (last && last[0]!.group_id === e.group_id) last.push(e); else list.push([e]);
    return list;
  }, []);

  async function revertTo(version: number, preview: boolean) {
    const answer = await services.history.revert("movement", movement.id, version, preview);
    setError(answer.ok ? null : answer.error);
    if (!answer.ok) return;
    if (preview) setRevert({ version, preview: answer.data });
    else {
      setRevert(null);
      onChanged();
    }
  }

  return (
    <section>
      <h3>{i18n.t("movement.history")}</h3>
      <ol className="history">
        {groups.map((group) => {
          const first = group[0]!;
          const own = group.find((e) => e.record_type === "movement" && e.record_id === movement.id && e.version !== null);
          return (
            <li key={first.group_id + first.id} className={first.undone ? "undone" : ""}>
              <div className="row between wrap">
                <strong>{first.group_label ?? i18n.t(`history.action.${first.action}` as MessageKey)}</strong>
                <small className="muted">{context.dates.dateTime(first.at)} · {i18n.t(`history.actor.${first.actor}` as MessageKey)}</small>
              </div>
              <ul className="history-changes">
                {group.map((e) => (
                  <li key={e.id}>
                    <small>{i18n.t(`history.action.${e.action}` as MessageKey)} · {i18n.t(`history.record.${e.record_type}` as MessageKey)}
                      {Object.entries(e.changes).map(([field, change]) => (
                        <span key={field}> · {fields.name(field)}: {fields.value(field, change.before)} → {fields.value(field, change.after)}</span>
                      ))}
                    </small>
                  </li>
                ))}
              </ul>
              {first.undone ? <small className="muted">{i18n.t("report.undone")}</small> : (
                <div className="row wrap">
                  <UndoButton groupId={first.group_id} currency={context.currency} source="dashboard" onDone={onChanged} />
                  {own && own.version !== movement.version && movement.lifecycle === "active" && (
                    <button type="button" className="link" onClick={() => void revertTo(own.version!, true)}>{i18n.t("history.backTo", { version: own.version! })}</button>
                  )}
                </div>
              )}
              {revert && own && revert.version === own.version && (
                <div className="report-undo">
                  <p>{i18n.t("history.revertPreview", { count: revert.preview.changes.length })}</p>
                  <div className="row">
                    <button type="button" className="primary" onClick={() => void revertTo(revert.version, false)}>{i18n.t("history.revertConfirm")}</button>
                    <button type="button" className="link" onClick={() => setRevert(null)}>{i18n.t("report.cancel")}</button>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ol>
      <ErrorText error={error} />
    </section>
  );
}
