import { useCallback, useEffect, useMemo, useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { useI18n } from "../shared/i18n/I18n";
import { DateFormatter } from "../shared/DateFormatter";
import type { ApiError, UnprocessedItem } from "../types/api";

/** The unprocessed list (FR-ERR-2, DL-95): each input or page that could not be processed, with its reason, and
 * the three ways out: Retry (only the missing parts, DL-93), Mark as entered after typing the data in the chat
 * (DL-92), or Dismiss. Every choice can be undone from the history (FR-EDT-3). */
export function UnprocessedScreen({ onBack }: { onBack: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const dates = useMemo(() => new DateFormatter(i18n.language, null), [i18n]);
  const [items, setItems] = useState<UnprocessedItem[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const result = await services.unprocessed.list("open");
    if (result.ok) setItems(result.data.items);
    else setError(result.error);
  }, [services]);

  useEffect(() => {
    void load();
  }, [load]);

  async function act(item: UnprocessedItem, action: "retry" | "resolve" | "dismiss") {
    setBusy(item.id);
    setError(null);
    const result = await services.unprocessed[action](item.id);
    setBusy(null);
    if (!result.ok) {
      setError(result.error);
    } else if (action === "retry") {
      setNotes((n) => ({ ...n, [item.id]: i18n.t("unprocessed.retried") }));
    }
    await load();
  }

  return (
    <div className="screen unprocessed-screen">
      <header className="row between">
        <h1>{i18n.t("unprocessed.title")}</h1>
        <button type="button" className="link" onClick={onBack}>{i18n.t("unprocessed.back")}</button>
      </header>
      <ErrorText error={error} />
      {Object.values(notes).length > 0 && <p className="muted" role="status">{Object.values(notes).at(-1)}</p>}
      {items === null ? <p className="muted">{i18n.t("app.loading")}</p>
        : items.length === 0 ? <p className="muted empty">{i18n.t("unprocessed.empty")}</p> : (
          <>
            <p className="muted hint">{i18n.t("unprocessed.enterHint")}</p>
            <ul className="unprocessed-list">
              {items.map((item) => (
                <li key={item.id} className="review-card">
                  <h3>
                    {item.document_id && item.has_file ? (
                      <a href={`/api/documents/${encodeURIComponent(item.document_id)}/file`} target="_blank"
                        rel="noopener noreferrer">{item.filename ?? "—"}</a>
                    ) : (item.filename ?? "—")}
                    {" · "}{item.part === "whole" ? i18n.t("unprocessed.whole") : item.part}
                  </h3>
                  <p>{item.reason_text}</p>
                  <small className="muted">{dates.dateTime(item.created_at)}</small>
                  {!item.has_file && <p className="muted">{i18n.t("unprocessed.noFile")}</p>}
                  <div className="row wrap">
                    {item.has_file && (
                      <button type="button" className="primary" disabled={busy !== null}
                        onClick={() => void act(item, "retry")}>{i18n.t("unprocessed.retry")}</button>
                    )}
                    <button type="button" disabled={busy !== null}
                      onClick={() => void act(item, "resolve")}>{i18n.t("unprocessed.enter")}</button>
                    <button type="button" disabled={busy !== null}
                      onClick={() => void act(item, "dismiss")}>{i18n.t("unprocessed.dismiss")}</button>
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
    </div>
  );
}
