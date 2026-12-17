import { useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { useI18n } from "../shared/i18n/I18n";
import { useMessageText } from "../shared/i18n/MessageText";
import type { ApiError, CardSource, ReviewCard } from "../types/api";
import { CardEvidence } from "./CardEvidence";
import { PlanCard } from "./PlanCard";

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
  if (card.type === "plan") {
    return <PlanCard card={card} outdated={outdated} onChanged={onChanged} onAnswer={onAnswer} />;
  }
  return <ReviewItemCard card={card} source={source} outdated={outdated} onChanged={onChanged} onAnswer={onAnswer}
    onDismiss={onDismiss} />;
}

function ReviewItemCard({ card, source, outdated, onChanged, onAnswer, onDismiss }: {
  card: ReviewCard;
  source: CardSource;
  outdated: boolean;
  onChanged: (card: ReviewCard) => void;
  onAnswer?: (card: ReviewCard) => void;
  onDismiss?: boolean;
}) {
  const i18n = useI18n();
  const words = useMessageText();
  const services = useServices();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const open = card.status === "open" && !outdated;
  const [reviewing, setReviewing] = useState(false);
  const [conflict, setConflict] = useState<string | null>(null);
  const revisable = !outdated && card.revisable === true && card.kind !== "classification";

  /** DL-101: another option on a card the assistant decided; after `undo_conflicts`, again with confirmation. */
  async function revise(optionId: string, confirm = false) {
    setBusy(true);
    setError(null);
    const result = await services.review.revise(card, optionId, source, confirm);
    setBusy(false);
    if (result.ok) {
      setReviewing(false);
      setConflict(null);
      result.data.cards.forEach(onChanged);
    } else if (result.error.code === "undo_conflicts") {
      setConflict(optionId);
    } else {
      const current = result.error.details.card as ReviewCard | undefined;
      if (current) onChanged(current);
      setError(result.error);
    }
  }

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
    <article className={`review-card ${open ? "" : "closed"}`} aria-label={words.text(card.title)}>
      <h3>{words.text(card.title)}</h3>
      {card.body !== null && words.text(card.body) && <p className="card-body">{words.text(card.body)}</p>}
      {card.warning && <p className="warning">{card.warning}</p>}
      <CardEvidence evidence={card.evidence} />
      {outdated && <p className="muted card-state">{i18n.t("card.updatedBelow")}</p>}
      {!outdated && card.status === "resolved" && (
        <p className="card-state">✓ {card.resolution?.label != null ? words.text(card.resolution.label) : card.resolution?.decision}
          {card.resolution?.decided_by === "agent" && <small className="muted"> · {i18n.t("card.decidedByAgent")}</small>}
        </p>
      )}
      {revisable && !reviewing && (
        <div className="row">
          <button type="button" disabled={busy} onClick={() => setReviewing(true)}>{i18n.t("report.review")}</button>
        </div>
      )}
      {revisable && reviewing && (
        <div className="row wrap">
          {card.options.map((option) => (
            <button key={option.id} type="button" disabled={busy || option.id === card.resolution?.option_id}
              onClick={() => void revise(option.id)}>
              {words.text(option.label)}{option.id === card.resolution?.option_id ? ` (${i18n.t("report.agentChoice")})` : ""}
            </button>
          ))}
          <button type="button" className="link" disabled={busy} onClick={() => setReviewing(false)}>{i18n.t("report.cancel")}</button>
        </div>
      )}
      {conflict && (
        <p className="warning">{i18n.t("report.conflict")}{" "}
          <button type="button" disabled={busy} onClick={() => void revise(conflict, true)}>{i18n.t("report.overwrite")}</button>
        </p>
      )}
      {!outdated && card.status === "dismissed" && <p className="muted card-state">{i18n.t("card.dismissed")}</p>}
      {open && (
        <div className="row">
          {card.options.map((option) => (
            <button key={option.id} type="button" className={option.primary ? "primary" : ""} disabled={busy}
              onClick={() => void decide(() => services.review.resolve(card, option.id, source))}>
              {words.text(option.label)}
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
