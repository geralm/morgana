import { useCallback, useEffect, useState } from "react";
import { Card } from "../cards/Card";
import { ClassificationBatch } from "../cards/ClassificationBatch";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError, CardEvent, ReviewCard } from "../types/api";

/** The review queue (frontend.md §3, FR-REV-1, FR-REV-6): the same cards as the chat, newest version
 * of each. Classification cards are shown together as one batch to change and confirm at once (DL-76);
 * the other cards one by one. Cards decided here stay visible until the screen is left. */
export function ReviewQueueScreen({ onBack }: { onBack: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [cards, setCards] = useState<ReviewCard[] | null>(null);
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

  const open = (cards ?? []).filter((c) => c.status === "open");
  const batch = (cards ?? []).filter((c) => c.kind === "classification");
  return (
    <main className="screen review-queue">
      <div className="row between">
        <h1>{i18n.t("review.title")}</h1>
        <button type="button" className="link" onClick={onBack}>{i18n.t("settings.back")}</button>
      </div>
      {cards !== null && open.length === 0 && <p className="muted">{i18n.t("review.empty")}</p>}
      <ErrorText error={error} />
      {batch.length > 0 && <ClassificationBatch cards={batch} source="dashboard" onChanged={onCard} />}
      <ol className="list cards">
        {(cards ?? []).filter((card) => card.kind !== "classification").map((card) => (
          <li key={card.id}>
            <Card card={card} source="dashboard" onChanged={onCard} onDismiss />
          </li>
        ))}
      </ol>
    </main>
  );
}
