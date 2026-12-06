import { useRef, useState } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, PurgePreview } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";

/** DL-152: delete all data (operations.md §7 scope `account`, FR-DEL-1, FR-DEL-2, FR-DEL-5). The dialog shows what
 * will go, offers the full export first, and deletes only when the owner types the word (DELETE / BORRAR). The
 * server checks the word again; after it the app starts over at first-launch setup. */
export function DangerZone() {
  const i18n = useI18n();
  const services = useServices();
  const dialog = useRef<HTMLDialogElement>(null);
  const [preview, setPreview] = useState<PurgePreview | null>(null);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const word = i18n.t("danger.word");

  async function open() {
    setError(null);
    setTyped("");
    const prepared = await services.settings.preparePurge();
    if (!prepared.ok) {
      setError(prepared.error);
      return;
    }
    setPreview(prepared.data);
    dialog.current?.showModal();
  }

  function close() {
    dialog.current?.close();
    setPreview(null);
  }

  async function confirm() {
    if (!preview || typed !== word) return;
    setBusy(true);
    const done = await services.settings.confirmPurge(preview.id, typed);
    setBusy(false);
    if (!done.ok) {
      setError(done.error);
      return;
    }
    window.location.assign("/");   // the instance is empty: the app opens at first-launch setup
  }

  return (
    <section className="card danger-zone" aria-labelledby="danger-title">
      <h2 id="danger-title">{i18n.t("danger.title")}</h2>
      <p>{i18n.t("danger.text")}</p>
      {!preview && <ErrorText error={error} />}
      <button type="button" className="danger" onClick={() => void open()}>{i18n.t("danger.button")}</button>
      <dialog ref={dialog} className="danger-dialog" aria-labelledby="danger-dialog-title" onClose={() => setPreview(null)}>
        {preview && (
          <form method="dialog" className="form" onSubmit={(e) => { e.preventDefault(); void confirm(); }}>
            <h2 id="danger-dialog-title">{i18n.t("danger.dialogTitle")}</h2>
            <p>{i18n.t("danger.summary", { movements: preview.movements, documents: preview.documents,
                                           messages: preview.messages })}</p>
            <p><strong>{i18n.t("danger.cannotUndo")}</strong></p>
            <div className="danger-export">
              <p>{i18n.t("danger.exportFirst")}</p>
              <a className="button" href="/api/full-export" download>{i18n.t("danger.export")}</a>
            </div>
            <label className="field">
              <span>{i18n.t("danger.typeWord", { word })}</span>
              <input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" autoCapitalize="characters"
                spellCheck={false} aria-describedby="danger-word-hint" />
              <small id="danger-word-hint" className="muted">{i18n.t("danger.wordHint", { word })}</small>
            </label>
            <ErrorText error={error} />
            <div className="row">
              <button type="submit" className="danger" disabled={busy || typed !== word}>
                {busy ? i18n.t("danger.deleting") : i18n.t("danger.confirm")}
              </button>
              <button type="button" onClick={close} autoFocus>{i18n.t("danger.cancel")}</button>
            </div>
          </form>
        )}
      </dialog>
    </section>
  );
}
