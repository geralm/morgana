import { SimpleChart } from "../charts/SimpleChart";
import { UnprocessedNotice } from "../unprocessed/UnprocessedNotice";
import { CompletionReport } from "./CompletionReport";
import { CustomCalculation } from "./CustomCalculation";
import { useI18n } from "../shared/i18n/I18n";
import type { MessageAttachment } from "../types/api";

/** A provider problem is shown inside the reply's bubble instead (MessageList, DL-176).
 * Charts, Excel downloads, custom calculations (FR-ANA-3), the Automatic completion report (FR-MOD-5) and the "not processed" notice of an assistant reply (DL-83, FR-ERR-3). The download is a plain same-origin link: the
 * session cookie authorizes it and the file never passes through scripts. */
export function MessageAttachments({ attachments }: { attachments: MessageAttachment[] }) {
  const i18n = useI18n();
  return (
    <div className="reply-attachments">
      {attachments.map((a, i) => a.type === "chart" ? <SimpleChart key={i} chart={a} />
        : a.type === "unprocessed" ? <UnprocessedNotice key={i} notice={a} />
        : a.type === "report" ? <CompletionReport key={i} report={a} />
        : a.type === "custom_calculation" ? <CustomCalculation key={i} calc={a} />
        : a.type === "provider_problem" ? null : (
        <div key={i} className="export-link">
          <a href={`/api/exports/${encodeURIComponent(a.export_id)}`} download={a.filename}>
            {i18n.t("export.download", { filename: a.filename })}
          </a>
          <small className="muted">
            {i18n.t("export.summary", { movements: a.movements, products: a.products })}
            {a.with_pending > 0 && <> · {i18n.t("export.pending", { count: a.with_pending })}</>}
          </small>
        </div>
      ))}
    </div>
  );
}
