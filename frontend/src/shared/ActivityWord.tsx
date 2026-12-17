import { useI18n } from "./i18n/I18n";
import { ThinkingDots } from "./ThinkingDots";

/** What the assistant is doing while its reply is not there yet (DL-175): one word that breathes, and fades in anew
 * when the step changes. The step is a key from the server's `activity` event; an unknown key, or none yet, shows
 * the three dots. With "reduce motion" the word stays still. */
/** The steps the server sends (backend `ActivitySteps`). */
const STEPS = ["thinking", "reading_files", "looking_up", "analysing", "calculating", "charting", "exporting",
  "checking_review", "preparing_changes"] as const;
type Step = (typeof STEPS)[number];
const known = (step: string | undefined): step is Step => STEPS.includes(step as Step);

export function ActivityWord({ step }: { step: string | undefined }) {
  const i18n = useI18n();
  if (!known(step)) return <ThinkingDots />;
  return (
    <span className="activity-word" role="status" key={step}>{i18n.t(`chat.activity.${step}`)}</span>
  );
}
