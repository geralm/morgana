import { useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError, CardSource, ReviewCard } from "../types/api";
import { CardEvidence } from "./CardEvidence";

/** One card for chat and dashboard (frontend.md §5, api.md §4). Options are buttons; an outdated
 * version is read-only with "Updated below"; a decided card shows the decision. A tap on a version
 * the server no longer has returns the current card, which goes to `onChanged` (OPS-4). */
export function Card({ card, source, outdated = false, onChanged, onAnswer, onDismiss }: {
  card: ReviewCard;
  source: CardSource;
  outdated?: boolean;
  onChanged: (card: ReviewCard) => void;
  onAnswer?: (card: ReviewCard) => void;
  onDismiss?: boolean;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const open = card.status === "open" && !outdated;

  async function decide(run: () => ReturnType<typeof services.review.dismiss>) {
    setBusy(true);
    setError(null);
    const result = await run();
    setBusy(false);
    if (result.ok) {
      result.data.cards.forEach(onChanged);
      return;
    }
    const current = result.error.details.card as ReviewCard | undefined;
    if (current) {
      onChanged(current);
    }
    setError(result.error);
  }

  return (
    <article className={`review-card ${open ? "" : "closed"}`} aria-label={card.title}>
      <h3>{card.title}</h3>
      {card.body && <p className="card-body">{card.body}</p>}
      {card.warning && <p className="warning">{card.warning}</p>}
      <CardEvidence evidence={card.evidence} />
      {outdated && <p className="muted card-state">{i18n.t("card.updatedBelow")}</p>}
      {!outdated && card.status === "resolved" && (
        <p className="card-state">✓ {card.resolution?.label ?? card.resolution?.decision}</p>
      )}
      {!outdated && card.status === "dismissed" && <p className="muted card-state">{i18n.t("card.dismissed")}</p>}
      {open && (
        <div className="row">
          {card.options.map((option) => (
            <button key={option.id} type="button" className={option.primary ? "primary" : ""} disabled={busy}
              onClick={() => void decide(() => services.review.resolve(card, option.id, source))}>
              {option.label}
            </button>
          ))}
          {card.allows_text_reply && onAnswer && (
            <button type="button" className="link" disabled={busy} onClick={() => onAnswer(card)}>
              {i18n.t("card.answerInWords")}
            </button>
          )}
          {onDismiss && (
            <button type="button" className="link" disabled={busy}
              onClick={() => void decide(() => services.review.dismiss(card, source))}>
              {i18n.t("card.dismiss")}
            </button>
          )}
        </div>
      )}
      <ErrorText error={error} />
    </article>
  );
}
