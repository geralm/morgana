import { createContext, useContext, useState } from "react";
import { useServices } from "../shell/AppServices";
import { useI18n } from "../shared/i18n/I18n";
import type { UnprocessedNotice as Notice } from "../types/api";

/** The open unprocessed items as the chat knows them now, so a notice in an old reply shows what is still open. */
export interface UnprocessedState {
  open: Set<string>;
  refresh: () => void;
  showList: () => void;
}
export const UnprocessedContext = createContext<UnprocessedState>({ open: new Set(), refresh: () => {}, showList: () => {} });

/** FR-ERR-3: what was not processed, under the reply, whatever the assistant wrote. An item still open can be
 * retried from here (DL-93: the original is sent again in the chat); others show that they were handled. */
export function UnprocessedNotice({ notice }: { notice: Notice }) {
  const i18n = useI18n();
  const services = useServices();
  const state = useContext(UnprocessedContext);
  const [busy, setBusy] = useState<string | null>(null);
  const [sent, setSent] = useState<Set<string>>(new Set());

  async function retry(id: string) {
    setBusy(id);
    const result = await services.unprocessed.retry(id);
    setBusy(null);
    if (result.ok) setSent((s) => new Set([...s, id]));
    state.refresh();
  }

  return (
    <div className="unprocessed-notice" role="status">
      <strong>{i18n.t("unprocessed.notice")}</strong>
      <ul>
        {notice.items.map((item) => {
          const open = state.open.has(item.unprocessed_id) && !sent.has(item.unprocessed_id);
          return (
            <li key={item.unprocessed_id}>
              <span className="unprocessed-what">
                {item.filename ?? "—"} · {item.part === "whole" ? i18n.t("unprocessed.whole") : item.part}
              </span>
              <span className="muted">{item.reason_text}</span>
              {sent.has(item.unprocessed_id) ? <small className="muted">{i18n.t("unprocessed.retried")}</small>
                : !open ? <small className="muted">{i18n.t("unprocessed.handled")}</small>
                  : item.has_file && (
                    <button type="button" disabled={busy !== null}
                      onClick={() => void retry(item.unprocessed_id)}>{i18n.t("unprocessed.retry")}</button>
                  )}
            </li>
          );
        })}
      </ul>
      <button type="button" className="link" onClick={state.showList}>{i18n.t("unprocessed.openList")}</button>
    </div>
  );
}
