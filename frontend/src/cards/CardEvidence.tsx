import { useI18n } from "../shared/i18n/I18n";
import type { ReviewCard } from "../types/api";

/** What the card is based on (NFR-12, DL-60): each line as read (masked, INV-10), and a way back to the original:
 * a photo shows as a thumbnail that opens it; a PDF line opens the file at its page. */
export function CardEvidence({ evidence }: { evidence: ReviewCard["evidence"] }) {
  const i18n = useI18n();
  const shown = evidence.filter((e) => e.source_text || e.thumbnail);
  if (shown.length === 0) {
    return null;
  }
  const photos = [...new Set(evidence.filter((e) => e.thumbnail).map((e) => e.document_id))];
  return (
    <details className="evidence">
      <summary>{i18n.t("card.evidence")}</summary>
      {photos.map((id) => (
        <a key={id} href={EvidenceLink.file(id)} target="_blank" rel="noopener noreferrer" aria-label={i18n.t("card.openPhoto")}>
          <img src={EvidenceLink.file(id)} alt={i18n.t("card.openPhoto")} className="thumb" loading="lazy" />
        </a>
      ))}
      {shown.filter((e) => e.source_text).map((e, index) => (
        <blockquote key={`${e.document_id}-${index}`}>
          {e.source_text}
          {!e.thumbnail && e.page !== null && (
            <>
              {" "}
              <a href={EvidenceLink.page(e.document_id, e.page)} target="_blank" rel="noopener noreferrer" className="link">
                {i18n.t("card.openPage", { page: e.page })}
              </a>
            </>
          )}
        </blockquote>
      ))}
    </details>
  );
}

/** Links to an original file (`GET /api/documents/{id}/file`); `#page=` opens a PDF at that page. */
export class EvidenceLink {
  static file(documentId: string): string {
    return `/api/documents/${encodeURIComponent(documentId)}/file`;
  }

  static page(documentId: string, page: number): string {
    return `${EvidenceLink.file(documentId)}#page=${page}`;
  }
}
