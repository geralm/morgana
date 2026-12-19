import { useEffect, useMemo, useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { CategoryLabels } from "../shared/CategoryLabels";
import { DateFormatter } from "../shared/DateFormatter";
import { MoneyFormatter } from "../shared/MoneyFormatter";
import { useI18n } from "../shared/i18n/I18n";
import { useMessageText } from "../shared/i18n/MessageText";
import type { MessageKey } from "../shared/i18n/en";
import type { AgentDecision, ApiError, CardSource, CompletionReport as Report, UndoSummary } from "../types/api";

type DecisionState = "standing" | "reviewed" | "undone" | "gone";

/** FR-MOD-5, DL-104: what the assistant did on its own in Automatic Mode, under its reply. Every figure is
 * copied from the report, which the server read from the stored records (rule 2). Each decision can be
 * reviewed (another option, DL-101) or undone (DL-102) with a preview first.
 * DL-184: it is one quiet line that opens to the whole report, and it starts open only when something waits for
 * the owner (a card, a value left unread, a foreign amount), so routine work does not fill the conversation. */
export function CompletionReport({ report }: { report: Report }) {
  const i18n = useI18n();
  const services = useServices();
  const money = useMemo(() => new MoneyFormatter(i18n.language), [i18n]);
  const dates = useMemo(() => new DateFormatter(i18n.language, null), [i18n]);
  const currency = report.currency ?? "EUR";
  // group → the cards of it the assistant's choice still holds (the others the owner changed)
  const [standing, setStanding] = useState<Map<string, Set<string>> | null>(null);
  const [deleted, setDeleted] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (report.decisions.length === 0) return;
    void services.review.agentDecisions().then((r) => r.ok && setStanding(new Map(r.data.decisions.map((d) =>
      [d.group_id, new Set(d.cards.map((c) => c.review_item_id))]))));
  }, [services, report.decisions.length]);

  const amount = (minor: number | null) => minor === null ? i18n.t("report.pendingAmount") : money.fromMinor(minor, currency);
  const lines: [MessageKey, number][] = [
    ["report.attached", report.attached], ["report.linked", report.linked],
    ["report.byHint", report.classified.by_hint], ["report.byAgent", report.classified.by_agent],
    ["report.pending", report.pending_values], ["report.foreign", report.foreign_pending],
    ["report.changed", report.changed], ["report.cardsOpen", report.cards_open],
  ];
  const waiting = report.cards_open + report.pending_values + report.foreign_pending;
  const done = report.registered.length + report.attached + report.linked + report.changed
    + report.deleted.length + report.decisions.length;
  return (
    <details className="completion-report" aria-label={i18n.t("report.title")} open={waiting > 0}>
      <summary>
        {report.registered.length > 0 ? i18n.t("report.saved", { count: report.registered.length })
          : i18n.t("report.done", { count: done })}
        {waiting > 0 && <> · <span className="pending-flag">{i18n.t("report.waiting", { count: waiting })}</span></>}
        {" · "}<span className="report-open">{i18n.t("report.review")}</span>
      </summary>
      {report.registered.length > 0 && (
        <>
          <p>{i18n.t("report.registered", { count: report.registered.length })}</p>
          <ul className="report-movements">
            {report.registered.map((m) => (
              <li key={m.id}>
                {m.date ? dates.date(m.date) : "—"} · {m.merchant ?? m.note ?? i18n.t(`report.type.${m.type}` as MessageKey)}
                {" · "}{amount(m.amount_minor)}
              </li>
            ))}
          </ul>
        </>
      )}
      <ul className="report-lines">
        {lines.filter(([, n]) => n > 0).map(([key, n]) => <li key={key}>{i18n.t(key, { count: n })}</li>)}
      </ul>
      {report.deleted.map((d) => (
        <div key={d.group_id} className="report-decision">
          <p>{i18n.t("report.deleted", { count: d.records, total: money.fromMinor(d.total_amount_minor, currency) })}
            {d.pending_amounts > 0 && <> · {i18n.t("report.deletedPending", { count: d.pending_amounts })}</>}
            {d.user_reviewed > 0 && <> · {i18n.t("report.deletedReviewed", { count: d.user_reviewed })}</>}
            {d.links_removed > 0 && <> · {i18n.t("report.deletedLinks", { count: d.links_removed })}</>}
          </p>
          {deleted.has(d.group_id) ? <small className="muted">{i18n.t("report.undone")}</small>
            : <UndoButton groupId={d.group_id} currency={currency} onDone={() => setDeleted((s) => new Set([...s, d.group_id]))} />}
        </div>
      ))}
      {report.decisions.length > 0 && (
        <>
          <p className="report-heading">{i18n.t("report.decisions")}</p>
          {report.decisions.map((d) => (
            <Decision key={d.group_id} decision={d} currency={currency} holding={standing?.get(d.group_id) ?? null}
              initial={standing === null ? "standing" : standing.has(d.group_id) ? "standing" : "gone"} />
          ))}
        </>
      )}
    </details>
  );
}

/** One decision: its question(s) and the option chosen, with Review and Undo while it still stands. */
function Decision({ decision, currency, initial, holding }: {
  decision: AgentDecision; currency: string; initial: DecisionState; holding: Set<string> | null;
}) {
  const i18n = useI18n();
  const words = useMessageText();
  const [state, setState] = useState<DecisionState>(initial);
  const [reviewing, setReviewing] = useState(false);
  useEffect(() => setState((s) => (s === "standing" ? initial : s)), [initial]);

  return (
    <div className="report-decision">
      <ul>
        {decision.cards.map((c) => (
          <li key={c.review_item_id}>
            <span>{words.text(c.title)}</span>{c.body !== null && <small className="muted"> {words.text(c.body)}</small>}
            <span className="card-state"> → {c.chosen !== null ? words.text(c.chosen) : "—"}</span>
            {state === "standing" && holding !== null && !holding.has(c.review_item_id) && (
              <small className="muted"> · {i18n.t("report.cardChanged")}</small>
            )}
          </li>
        ))}
      </ul>
      {state === "reviewed" && <small className="muted">{i18n.t("report.reviewed")}</small>}
      {state === "undone" && <small className="muted">{i18n.t("report.undone")}</small>}
      {state === "gone" && <small className="muted">{i18n.t("report.gone")}</small>}
      {state === "standing" && !reviewing && (
        <div className="row">
          <button type="button" onClick={() => setReviewing(true)}>{i18n.t("report.review")}</button>
          <UndoButton groupId={decision.group_id} currency={currency} onDone={() => setState("undone")} />
        </div>
      )}
      {state === "standing" && reviewing && (
        <Review decision={decision} onCancel={() => setReviewing(false)}
          onDone={() => { setReviewing(false); setState("reviewed"); }} />
      )}
    </div>
  );
}

/** DL-101: pick another option. A match or reference shows the card's options; a product, a category. */
function Review({ decision, onDone, onCancel }: { decision: AgentDecision; onDone: () => void; onCancel: () => void }) {
  const i18n = useI18n();
  const words = useMessageText();
  const services = useServices();
  const [labels, setLabels] = useState<CategoryLabels | null>(null);
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [conflict, setConflict] = useState<{ id: string; version: number; option: string } | null>(null);
  const classification = decision.kind === "classification";

  useEffect(() => {
    if (!classification) return;
    void services.catalog.listCached().then((r) => r.ok && setLabels(new CategoryLabels(r.data.categories)));
  }, [services, classification]);

  async function revise(id: string, version: number, option: string, confirm = false) {
    setBusy(true);
    setError(null);
    const result = await services.review.revise({ id, version }, option, "chat", confirm);
    setBusy(false);
    if (result.ok) {
      setConflict(null);
      if (!classification || decision.cards.length === 1) onDone();
      else setPicked((p) => ({ ...p, [id]: `done:${option}` }));
      return;
    }
    if (result.error.code === "undo_conflicts") setConflict({ id, version, option });
    else setError(result.error);
  }

  return (
    <div className="report-review">
      {classification ? (
        <ul>
          {decision.cards.map((c) => (
            <li key={c.review_item_id} className="batch-row">
              <span className="batch-text">{words.text(c.title)}</span>
              {picked[c.review_item_id]?.startsWith("done:") ? <small className="muted">✓</small> : (
                <>
                  <select aria-label={words.text(c.title)} value={picked[c.review_item_id] ?? ""} disabled={busy}
                    onChange={(e) => setPicked((p) => ({ ...p, [c.review_item_id]: e.target.value }))}>
                    <option value="">{i18n.t("batch.choose")}</option>
                    {(labels?.assignable() ?? []).map((cat) => <option key={cat.id} value={cat.id}>{cat.label}</option>)}
                  </select>
                  <button type="button" disabled={busy || !picked[c.review_item_id]}
                    onClick={() => void revise(c.review_item_id, c.version ?? 1, `category:${picked[c.review_item_id]}`)}>
                    {i18n.t("report.apply")}
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      ) : decision.cards.map((c) => (
        <div key={c.review_item_id} className="row wrap">
          {(c.options ?? []).map((o) => (
            <button key={o.id} type="button" disabled={busy || words.text(o.label) === words.text(c.chosen)}
              onClick={() => void revise(c.review_item_id, c.version ?? 1, o.id)}>
              {words.text(o.label)}{words.text(o.label) === words.text(c.chosen) ? ` (${i18n.t("report.agentChoice")})` : ""}
            </button>
          ))}
        </div>
      ))}
      {conflict && (
        <p className="warning">{i18n.t("report.conflict")}{" "}
          <button type="button" disabled={busy}
            onClick={() => void revise(conflict.id, conflict.version, conflict.option, true)}>{i18n.t("report.overwrite")}</button>
        </p>
      )}
      <button type="button" className="link" disabled={busy} onClick={onCancel}>{i18n.t("report.cancel")}</button>
      <ErrorText error={error} />
    </div>
  );
}

/** DL-102: Undo shows what it would change first (nothing is written); when later changes would be
 * overwritten the server answers `undo_conflicts` and the owner confirms again (§6). */
export function UndoButton({ groupId, currency, onDone, source = "chat" }: {
  groupId: string; currency: string; onDone: () => void; source?: CardSource;
}) {
  const i18n = useI18n();
  const services = useServices();
  const money = useMemo(() => new MoneyFormatter(i18n.language), [i18n]);
  const [preview, setPreview] = useState<UndoSummary | null>(null);
  const [conflict, setConflict] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function run(options: { preview?: boolean; confirm?: boolean }) {
    setBusy(true);
    setError(null);
    const result = await services.review.undoGroup(groupId, options, source);
    setBusy(false);
    if (result.ok) {
      if (options.preview) setPreview(result.data.summary);
      else onDone();
    } else if (result.error.code === "undo_conflicts") {
      setConflict(true);
    } else if (result.error.code === "already_undone") {
      onDone();
    } else {
      setError(result.error);
    }
  }

  if (preview === null) {
    return <button type="button" disabled={busy} onClick={() => void run({ preview: true })}>{i18n.t("report.undo")}</button>;
  }
  return (
    <div className="report-undo">
      <p>{i18n.t("report.undoPreview", { count: preview.records_affected,
        total: money.fromMinor(preview.total_amount_minor, currency) })}
        {preview.links_removed > 0 && <> · {i18n.t("report.deletedLinks", { count: preview.links_removed })}</>}
      </p>
      {conflict && <p className="warning">{i18n.t("report.conflict")}</p>}
      <div className="row">
        <button type="button" className="primary" disabled={busy} onClick={() => void run({ confirm: conflict })}>
          {conflict ? i18n.t("report.overwrite") : i18n.t("report.confirmUndo")}
        </button>
        <button type="button" className="link" disabled={busy} onClick={() => { setPreview(null); setConflict(false); }}>
          {i18n.t("report.cancel")}
        </button>
      </div>
      <ErrorText error={error} />
    </div>
  );
}
