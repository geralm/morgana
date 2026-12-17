import { useEffect, useMemo, useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { CategoryLabels } from "../shared/CategoryLabels";
import { useI18n } from "../shared/i18n/I18n";
import { useMessageText } from "../shared/i18n/MessageText";
import type { ApiError, CardSource, ReviewCard } from "../types/api";

const SKIP = "skip";

/** Classification cards shown as one batch (FR-REV-6, DL-76): grouped by the suggested category, each
 * product with its text as read and a category picker set to the suggestion; "Confirm all" sends every row
 * that has a choice in one decision. The server applies it as one operation and refuses it whole if a card
 * changed meanwhile (OPS-4). Decided rows show what was chosen. */
export function ClassificationBatch({ cards, source, onChanged, isOutdated }: {
  cards: ReviewCard[];
  source: CardSource;
  onChanged: (card: ReviewCard) => void;
  isOutdated?: (card: ReviewCard) => boolean;
}) {
  const i18n = useI18n();
  const words = useMessageText();
  const services = useServices();
  const [labels, setLabels] = useState<CategoryLabels | null>(null);
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    void services.catalog.listCached().then((result) => {
      if (result.ok) setLabels(new CategoryLabels(result.data.categories));
    });
  }, [services]);

  const isOpen = (card: ReviewCard) => card.status === "open" && !(isOutdated?.(card) ?? false);
  const choice = (card: ReviewCard) => choices[card.id] ?? card.classification?.suggested_category_id ?? "";
  const groups = useMemo(() => {
    const byKey = new Map<string, ReviewCard[]>();
    for (const card of cards) {
      const key = card.classification?.suggested_category_id ?? "";
      byKey.set(key, [...(byKey.get(key) ?? []), card]);
    }
    return [...byKey.entries()].sort(([a], [b]) => (a === "" ? 1 : b === "" ? -1 : 0));
  }, [cards]);
  const ready = cards.filter((card) => isOpen(card) && choice(card) !== "");

  function optionId(card: ReviewCard): string {
    const chosen = choice(card);
    if (chosen === SKIP) return SKIP;
    return chosen === card.classification?.suggested_category_id ? "suggested" : `category:${chosen}`;
  }

  async function confirmAll() {
    setBusy(true);
    setError(null);
    const result = await services.review.resolveBatch(ready.map((card) => ({ card, optionId: optionId(card) })), source);
    setBusy(false);
    if (result.ok) {
      result.data.cards.forEach(onChanged);
      setChoices({});
    } else {
      setError(result.error);
      const current = result.error.details.card as ReviewCard | undefined;
      if (current) onChanged(current);
    }
  }

  const assignable = labels?.assignable() ?? [];
  const openCount = cards.filter(isOpen).length;
  return (
    <section className="review-card classification-batch" aria-label={i18n.t("batch.title", { count: cards.length })}>
      <h3>{i18n.t("batch.title", { count: cards.length })}</h3>
      {openCount > 0 && <p className="muted">{i18n.t("batch.hint")}</p>}
      {groups.map(([key, rows]) => (
        <div key={key || "none"} className="batch-group">
          <h4>{key ? labels?.label(key) || i18n.t("batch.inactive") : i18n.t("batch.noSuggestion")}</h4>
          <ul className="batch-rows">
            {rows.map((card) => (
              <li key={card.id} className="batch-row">
                <span className="batch-text">
                  {words.text(card.classification?.text ?? card.title)}
                  {card.classification?.suggestion && isOpen(card) && (
                    <small className="muted"> · {i18n.t(`batch.source.${card.classification.suggestion}`)}</small>
                  )}
                </span>
                {isOpen(card) ? (
                  <select aria-label={i18n.t("batch.categoryOf", { text: words.text(card.classification?.text ?? card.title) })}
                    value={choice(card)} disabled={busy}
                    onChange={(e) => setChoices((current) => ({ ...current, [card.id]: e.target.value }))}>
                    <option value="">{i18n.t("batch.choose")}</option>
                    {assignable.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                    <option value={SKIP}>{i18n.t("batch.skip")}</option>
                  </select>
                ) : (
                  <span className="card-state">
                    {card.status === "resolved" ? `✓ ${words.text(card.resolution?.label)}${card.resolution?.decided_by === "agent"
                      ? ` · ${i18n.t("card.decidedByAgent")}` : ""}`
                      : card.status === "dismissed" ? i18n.t("card.dismissed") : i18n.t("card.updatedBelow")}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
      {openCount > 0 && (
        <div className="row">
          <button type="button" className="primary" disabled={busy || ready.length === 0} onClick={() => void confirmAll()}>
            {i18n.t("batch.confirmAll", { count: ready.length })}
          </button>
        </div>
      )}
      <ErrorText error={error} />
    </section>
  );
}
