import { useState, type FormEvent } from "react";
import { Card } from "../cards/Card";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { Field } from "../shell/Field";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError, ReviewCard } from "../types/api";
import type { MovementDetail, MovementFormBody, MovementType, WriteResult } from "../types/dashboard";
import { MOVEMENT_TYPES, type MovementContext } from "./MovementsTab";

/** FR-DSH-2: add a movement, or edit one (`movement` given). Amounts are typed as text in the home currency and read
 * by the server into minor units (rule 7). Adding runs the chat's matching (DL-120): an exact duplicate is reported as
 * already registered, an uncertain one shows its "Is this the same purchase?" card here. An edit sends only what
 * changed. */
export function MovementFormView({ context, movement, onDone, onOpen }: {
  context: MovementContext;
  movement?: MovementDetail;
  onDone: () => void;
  onOpen?: (id: string) => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const start: MovementFormBody = movement ? {
    type: movement.type, amount: movement.amount_minor === null ? "" : context.money.plain(movement.amount_minor, context.currency),
    date: movement.date ?? "", merchant: movement.merchant ?? "", note: movement.note ?? "",
    account_id: movement.account_id, counter_account_id: movement.counter_account_id ?? "", category_id: movement.category_id ?? "",
  } : { type: "expense", amount: "", date: "", merchant: "", note: "",
        account_id: context.accounts.find((a) => a.default)?.id ?? "", counter_account_id: "", category_id: "" };
  const [form, setForm] = useState<MovementFormBody>(start);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [result, setResult] = useState<WriteResult | null>(null);
  const [cards, setCards] = useState<ReviewCard[]>([]);
  const set = (change: Partial<MovementFormBody>) => setForm((f) => ({ ...f, ...change }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const body: MovementFormBody = {};
    for (const [key, value] of Object.entries(form) as [keyof MovementFormBody, string][]) {
      if (movement ? value !== start[key] : value !== "") (body as Record<string, string>)[key] = value;
    }
    const answer = movement ? await services.movements.update(movement.id, body) : await services.movements.create(body);
    setBusy(false);
    if (!answer.ok) {
      setError(answer.error);
      return;
    }
    if (movement || (answer.data.status === "committed" && answer.data.cards.length === 0)) {
      onDone();
      return;
    }
    setResult(answer.data);
    setCards(answer.data.cards);
  }

  if (result) {
    const matching = result.details.matching;
    return (
      <div className="movement-form">
        {result.status === "no_change" && (
          <p className="warning">{i18n.t("movements.duplicate")}{" "}
            {matching?.attached_to.map((id) => onOpen
              ? <button key={id} type="button" className="link" onClick={() => onOpen(id)}>{i18n.t("movements.openExisting")}</button>
              : null)}
          </p>
        )}
        {result.status !== "no_change" && <p>{i18n.t("movements.saved")}</p>}
        {cards.map((card) => (
          <Card key={card.id} card={card} source="dashboard"
            onChanged={(c) => setCards((list) => list.map((x) => x.id === c.id ? c : x))} />
        ))}
        <button type="button" onClick={onDone}>{i18n.t("movements.backToList")}</button>
      </div>
    );
  }

  const transfer = form.type === "transfer";
  return (
    <form className="movement-form" onSubmit={(e) => void submit(e)}>
      <h2>{movement ? i18n.t("movements.edit") : i18n.t("movements.add")}</h2>
      <div className="filters">
        <Field label={i18n.t("movement.type")}>
          <select value={form.type} onChange={(e) => set({ type: e.target.value as MovementType })}>
            {MOVEMENT_TYPES.map((t) => <option key={t} value={t}>{i18n.t(`movement.type.${t}`)}</option>)}
          </select>
        </Field>
        <Field label={i18n.t("movement.amount", { currency: context.currency })}>
          <input inputMode="decimal" required={!movement} value={form.amount} onChange={(e) => set({ amount: e.target.value })} />
        </Field>
        <Field label={i18n.t("movement.date")}>
          <input type="date" required={!movement} value={form.date} onChange={(e) => set({ date: e.target.value })} />
        </Field>
        <Field label={i18n.t("movement.merchant")}>
          <input value={form.merchant} maxLength={200} onChange={(e) => set({ merchant: e.target.value })} />
        </Field>
        <Field label={i18n.t("movement.account")}>
          <select value={form.account_id} onChange={(e) => set({ account_id: e.target.value })}>
            {context.accounts.filter((a) => a.active || a.id === form.account_id)
              .map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </Field>
        {transfer && (
          <Field label={i18n.t("movement.counterAccount")}>
            <select value={form.counter_account_id} onChange={(e) => set({ counter_account_id: e.target.value })}>
              <option value="">—</option>
              {context.accounts.filter((a) => a.active && a.id !== form.account_id)
                .map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </Field>
        )}
        <Field label={i18n.t("movement.category")}>
          <select value={form.category_id} onChange={(e) => set({ category_id: e.target.value })}>
            <option value="">{i18n.t("movement.noCategory")}</option>
            {context.categories.assignable().map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
        </Field>
      </div>
      <Field label={i18n.t("movement.note")}>
        <input value={form.note} maxLength={500} onChange={(e) => set({ note: e.target.value })} />
      </Field>
      <ErrorText error={error} />
      <div className="row">
        <button type="submit" className="primary" disabled={busy}>{i18n.t("movements.save")}</button>
        <button type="button" className="link" disabled={busy} onClick={onDone}>{i18n.t("report.cancel")}</button>
      </div>
    </form>
  );
}
