import { useCallback, useEffect, useState } from "react";
import { Card } from "../cards/Card";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError, CardEvent, ReviewCard } from "../types/api";

/** The review queue (frontend.md §3, FR-REV-1, FR-REV-6): the same cards as the chat, newest version
 * of each. Classification cards can be confirmed together, each with its first option; a batch with
 * anything else is refused by the server. Cards decided here stay visible until the screen is left. */
export function ReviewQueueScreen({ onBack }: { onBack: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [cards, setCards] = useState<ReviewCard[] | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const result = await services.review.list();
    if (result.ok) {
      setCards([...result.data.cards].reverse());
    } else {
      setError(result.error);
    }
  }, [services]);

  const onCard = useCallback((card: ReviewCard) => {
    setCards((current) => {
      if (current === null) return current;
      const known = current.find((c) => c.id === card.id);
      if (known && known.version > card.version) return current;
      return known ? current.map((c) => (c.id === card.id ? card : c)) : [card, ...current];
    });
    if (card.status !== "open") {
      setSelected((current) => {
        const next = new Set(current);
        next.delete(card.id);
        return next;
      });
    }
  }, []);

  useEffect(() => {
    void load();
    const offCreated = services.events.on("card_created", (data) => onCard((data as CardEvent).card));
    const offUpdated = services.events.on("card_updated", (data) => onCard((data as CardEvent).card));
    return () => {
      offCreated();
      offUpdated();
    };
  }, [services, load, onCard]);

  function toggle(card: ReviewCard) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(card.id)) next.delete(card.id);
      else next.add(card.id);
      return next;
    });
  }

  async function confirmSelected() {
    const choices = (cards ?? [])
      .filter((c) => selected.has(c.id))
      .flatMap((card) => {
        const option = card.options.find((o) => o.primary) ?? card.options[0];
        return option ? [{ card, optionId: option.id }] : [];
      });
    setBusy(true);
    setError(null);
    const result = await services.review.resolveBatch(choices, "dashboard");
    setBusy(false);
    if (result.ok) {
      result.data.cards.forEach(onCard);
      setSelected(new Set());
    } else {
      setError(result.error);
      void load();
    }
  }

  const open = (cards ?? []).filter((c) => c.status === "open");
  return (
    <main className="screen review-queue">
      <div className="row between">
        <h1>{i18n.t("review.title")}</h1>
        <button type="button" className="link" onClick={onBack}>{i18n.t("settings.back")}</button>
      </div>
      {cards !== null && open.length === 0 && <p className="muted">{i18n.t("review.empty")}</p>}
      {selected.size > 0 && (
        <div className="row bulk">
          <button type="button" className="primary" disabled={busy} onClick={() => void confirmSelected()}>
            {i18n.t("review.confirmSelected", { count: selected.size })}
          </button>
        </div>
      )}
      <ErrorText error={error} />
      <ol className="list cards">
        {(cards ?? []).map((card) => (
          <li key={card.id}>
            {card.batchable && card.status === "open" && (
              <label className="inline">
                <input type="checkbox" checked={selected.has(card.id)} onChange={() => toggle(card)} />
                {i18n.t("review.select")}
              </label>
            )}
            <Card card={card} source="dashboard" onChanged={onCard} onDismiss />
          </li>
        ))}
      </ol>
    </main>
  );
}
