import { useCallback, useEffect, useMemo, useState } from "react";
import { CategoryLabels } from "../../shared/CategoryLabels";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, ApiResult, HintEntry } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";

/** Learned categories (FR-CLS-6, DL-80): what each product text or shop is classified as, how many times
 * the owner confirmed it, with change and forget. Neither touches a record (INV-6). */
export function HintsSection() {
  const i18n = useI18n();
  const services = useServices();
  const [hints, setHints] = useState<HintEntry[] | null>(null);
  const [labels, setLabels] = useState<CategoryLabels | null>(null);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const [found, catalog] = await Promise.all([services.catalog.hints(), services.catalog.list()]);
    if (found.ok) setHints(found.data.hints);
    else setError(found.error);
    if (catalog.ok) setLabels(new CategoryLabels(catalog.data.categories));
  }, [services]);

  useEffect(() => {
    void load();
  }, [load]);

  async function run(call: Promise<ApiResult<unknown>>) {
    const result = await call;
    setError(result.ok ? null : result.error);
    if (result.ok) await load();
  }

  const wanted = filter.trim().toLowerCase();
  const shown = useMemo(() => (hints ?? []).filter((h) => !wanted || h.text.includes(wanted)
    || (labels?.label(h.category_id) ?? "").toLowerCase().includes(wanted)), [hints, labels, wanted]);
  const assignable = labels?.assignable() ?? [];

  return (
    <section className="card">
      <h2>{i18n.t("settings.hints")}</h2>
      <p className="muted">{i18n.t("settings.hintsHint")}</p>
      <ErrorText error={error} />
      {hints === null ? (
        <p className="muted">{i18n.t("app.loading")}</p>
      ) : hints.length === 0 ? (
        <p className="muted">{i18n.t("settings.hintsEmpty")}</p>
      ) : (
        <>
          <input type="search" aria-label={i18n.t("settings.hintsFilter")} placeholder={i18n.t("settings.hintsFilter")}
            value={filter} onChange={(e) => setFilter(e.target.value)} />
          <ul className="list hints">
            {shown.map((hint) => {
              const text = hint.key_type === "merchant" ? i18n.t("settings.hintShop", { text: hint.text }) : hint.text;
              const current = assignable.some((c) => c.id === hint.category_id);
              return (
                <li key={hint.id}>
                  <div className="row between">
                    <span className="hint-text">{text}</span>
                    <small className="muted">{i18n.t("settings.hintConfirmed", { count: hint.confirmations })}</small>
                  </div>
                  <div className="row hint-actions">
                    <select aria-label={i18n.t("settings.hintCategoryOf", { text })} value={hint.category_id}
                      onChange={(e) => void run(services.catalog.changeHint(hint.id, e.target.value))}>
                      {!current && <option value={hint.category_id}>{labels?.label(hint.category_id) || i18n.t("batch.inactive")}</option>}
                      {assignable.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                    </select>
                    <button type="button" className="link" onClick={() => void run(services.catalog.deleteHint(hint.id))}>
                      {i18n.t("settings.hintDelete")}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </section>
  );
}
