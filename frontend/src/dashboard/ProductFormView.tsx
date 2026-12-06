import { useEffect, useState, type FormEvent } from "react";
import { Card } from "../cards/Card";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { Field } from "../shell/Field";
import { CategoryLabels } from "../shared/CategoryLabels";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError, ReviewCard } from "../types/api";
import type { ProductFormBody, WriteResult } from "../types/dashboard";

/** DL-149: add a product bought, from the products table. The server saves it as one expense with that product line,
 * through the same matching, audit and undo as any new movement; a possible duplicate shows its card here. */
export function ProductFormView({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const today = new Date();
  const local = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const [form, setForm] = useState<ProductFormBody>({ name: "", price: "", quantity: "1", date: local, merchant: "", category_id: "" });
  const [currency, setCurrency] = useState("EUR");
  const [categories, setCategories] = useState<CategoryLabels | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [result, setResult] = useState<WriteResult | null>(null);
  const [cards, setCards] = useState<ReviewCard[]>([]);
  const set = (change: Partial<ProductFormBody>) => setForm((f) => ({ ...f, ...change }));

  useEffect(() => {
    void Promise.all([services.settings.get(), services.catalog.list()]).then(([s, c]) => {
      if (s.ok) setCurrency(s.data.home_currency ?? "EUR");
      if (c.ok) setCategories(new CategoryLabels(c.data.categories));
    });
  }, [services]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const body: ProductFormBody = { ...form };
    for (const key of ["quantity", "merchant", "category_id"] as const) if (!body[key]?.trim()) delete body[key];
    const answer = await services.movements.createProduct(body);
    setBusy(false);
    if (!answer.ok) {
      setError(answer.error);
      return;
    }
    if (answer.data.status === "committed" && answer.data.cards.length === 0) {
      onDone();
      return;
    }
    setResult(answer.data);
    setCards(answer.data.cards);
  }

  if (result) {
    return (
      <div className="movement-form">
        <p className={result.status === "no_change" ? "warning" : undefined}>
          {i18n.t(result.status === "no_change" ? "movements.duplicate" : "movements.saved")}
        </p>
        {cards.map((card) => (
          <Card key={card.id} card={card} source="dashboard"
            onChanged={(c) => setCards((list) => list.map((x) => x.id === c.id ? c : x))} />
        ))}
        <button type="button" onClick={onDone}>{i18n.t("products.backToTable")}</button>
      </div>
    );
  }

  return (
    <form className="movement-form" onSubmit={(e) => void submit(e)}>
      <h2>{i18n.t("products.add")}</h2>
      <p className="muted">{i18n.t("products.addHint")}</p>
      <div className="filters">
        <Field label={i18n.t("products.name")}>
          <input required maxLength={200} value={form.name} onChange={(e) => set({ name: e.target.value })} />
        </Field>
        <Field label={i18n.t("products.price", { currency })}>
          <input required inputMode="decimal" value={form.price} onChange={(e) => set({ price: e.target.value })} />
        </Field>
        <Field label={i18n.t("products.quantity")}>
          <input inputMode="decimal" value={form.quantity} onChange={(e) => set({ quantity: e.target.value })} />
        </Field>
        <Field label={i18n.t("movement.date")}>
          <input type="date" required value={form.date} onChange={(e) => set({ date: e.target.value })} />
        </Field>
        <Field label={i18n.t("movement.merchant")}>
          <input maxLength={200} value={form.merchant} onChange={(e) => set({ merchant: e.target.value })} />
        </Field>
        <Field label={i18n.t("movement.category")}>
          <select value={form.category_id} onChange={(e) => set({ category_id: e.target.value })}>
            <option value="">—</option>
            {categories?.assignable().map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
        </Field>
      </div>
      <ErrorText error={error} />
      <div className="row">
        <button type="submit" className="primary" disabled={busy}>{i18n.t("products.save")}</button>
        <button type="button" onClick={onDone}>{i18n.t("products.cancel")}</button>
      </div>
    </form>
  );
}
