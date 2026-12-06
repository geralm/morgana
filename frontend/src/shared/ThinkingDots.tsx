import { useI18n } from "./i18n/I18n";

/** Three pulsing dots: the assistant is working on a message or a file (owner testing note 7). Screen readers hear
 * one "Thinking…"; with "reduce motion" the dots stay still. */
export function ThinkingDots() {
  const i18n = useI18n();
  return (
    <span className="thinking-dots" role="status" aria-label={i18n.t("chat.thinkingLabel")}>
      <span aria-hidden="true" /><span aria-hidden="true" /><span aria-hidden="true" />
    </span>
  );
}
