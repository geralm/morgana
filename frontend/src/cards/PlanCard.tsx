import { createContext, useContext, useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { useI18n } from "../shared/i18n/I18n";
import { useMessageText } from "../shared/i18n/MessageText";
import type { ApiError, Mode, PlanStep, ReviewCard } from "../types/api";

/** Tells the chat the mode the owner chose on a plan card: it stays (FR-MOD-4). */
export const ChatModeContext = createContext<(mode: Mode) => void>(() => {});

/** A plan (FR-MOD-2, api.md §4 `type: "plan"`): its summary and steps; while a draft, Automatic · Pilot · keep
 * refining (the composer answers this plan, DL-110). Once it ran: how, and what became of each step (DL-114). */
export function PlanCard({ card, outdated, onChanged, onAnswer }: {
  card: ReviewCard;
  outdated: boolean;
  onChanged: (card: ReviewCard) => void;
  onAnswer?: (card: ReviewCard) => void;
}) {
  const i18n = useI18n();
  const words = useMessageText();
  const services = useServices();
  const setMode = useContext(ChatModeContext);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const open = card.status === "open" && !outdated;
  const steps = card.plan?.steps ?? [];

  async function run(mode: "automatic" | "pilot") {
    setBusy(true);
    setError(null);
    const result = await services.plans.run(card, mode);
    setBusy(false);
    if (result.ok) {
      setMode(result.data.mode);
      result.data.cards.forEach(onChanged);
      return;
    }
    const current = result.error.details.card as ReviewCard | undefined;
    if (current) onChanged(current);
    setError(result.error);
  }

  return (
    <article className={`review-card plan-card ${open ? "" : "closed"}`} aria-label={words.text(card.title)}>
      <h3>{words.text(card.title)}</h3>
      {card.body !== null && words.text(card.body) && <p className="card-body">{words.text(card.body)}</p>}
      <ol className="plan-steps">
        {steps.map((step) => (
          <li key={step.step_id}>
            <span>{step.description}</span>
            {step.outcome && <small className={`plan-step-state ${step.outcome.status}`}> · {outcome(step, (key) => i18n.t(key))}</small>}
          </li>
        ))}
      </ol>
      {outdated && <p className="muted card-state">{i18n.t("card.updatedBelow")}</p>}
      {!outdated && card.status === "resolved" && <p className="card-state">✓ {words.text(card.resolution?.label)}</p>}
      {open && (
        <div className="row wrap">
          {card.options.filter((o) => o.id !== "refine").map((option) => (
            <button key={option.id} type="button" className={option.primary ? "primary" : ""} disabled={busy}
              onClick={() => void run(option.id as "automatic" | "pilot")}>
              {words.text(option.label)}
            </button>
          ))}
          {onAnswer && card.options.some((o) => o.id === "refine") && (
            <button type="button" disabled={busy} onClick={() => onAnswer(card)}>
              {words.text(card.options.find((o) => o.id === "refine")!.label)}
            </button>
          )}
        </div>
      )}
      <ErrorText error={error} />
    </article>
  );
}

function outcome(step: PlanStep, t: (key: "plan.step.done" | "plan.step.proposed" | "plan.step.nochange" | "plan.step.invalidated" | "plan.step.skipped" | "plan.step.failed") => string): string {
  const o = step.outcome!;
  if (o.status === "done") {
    return t(o.result === "proposed" ? "plan.step.proposed" : o.result === "no_change" ? "plan.step.nochange" : "plan.step.done");
  }
  return t(`plan.step.${o.status}`);
}
