import { useI18n } from "../shared/i18n/I18n";
import type { ReviewCard } from "../types/api";

/** What the card is based on: the text as read (masked, INV-10). Images arrive with documents in Epic 4. */
export function CardEvidence({ evidence }: { evidence: ReviewCard["evidence"] }) {
  const i18n = useI18n();
  const texts = evidence.filter((e) => e.source_text);
  if (texts.length === 0) {
    return null;
  }
  return (
    <details className="evidence">
      <summary>{i18n.t("card.evidence")}</summary>
      {texts.map((e, index) => (
        <blockquote key={`${e.document_id}-${index}`}>{e.source_text}</blockquote>
      ))}
    </details>
  );
}
