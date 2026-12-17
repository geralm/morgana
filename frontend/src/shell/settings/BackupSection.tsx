import { useRef, useState } from "react";
import { BackupErrors } from "../../shared/BackupErrors";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, RestorePreview } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";

const errors = new BackupErrors();

/** DL-157: download a full backup, or restore one over the current data. The backup is checked whole and summarised
 * against the current data before anything changes; the owner types the word (RESTORE / RESTAURAR) to replace. The
 * password, logins and saved API keys stay. */
export function BackupSection() {
  const i18n = useI18n();
  const services = useServices();
  const dialog = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<RestorePreview | null>(null);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const word = i18n.t("backup.word");

  async function chosen(file: File | undefined) {
    if (!file) return;
    setError(null);
    setTyped("");
    setChecking(true);
    const prepared = await services.settings.prepareRestore(file);
    setChecking(false);
    if (picker.current) picker.current.value = "";
    if (!prepared.ok) {
      setError(errors.explain(prepared.error, i18n));
      return;
    }
    setPreview(prepared.data);
    dialog.current?.showModal();
  }

  function close() {
    dialog.current?.close();
    setPreview(null);
    setError(null);
  }

  async function confirm() {
    if (!preview || typed !== word) return;
    setBusy(true);
    const done = await services.settings.confirmRestore(preview.id, typed);
    setBusy(false);
    if (!done.ok) {
      setError(errors.explain(done.error, i18n));
      return;
    }
    window.location.assign("/");   // every screen reads the restored data from the start
  }

  const made = preview?.created_at ? new Date(preview.created_at).toLocaleString(i18n.language) : null;

  return (
    <section className="card" aria-labelledby="backup-title">
      <h2 id="backup-title">{i18n.t("backup.title")}</h2>
      <p>{i18n.t("backup.text")}</p>
      <div className="row wrap">
        <a className="button" href="/api/full-export" download>{i18n.t("backup.download")}</a>
        <button type="button" disabled={checking} onClick={() => picker.current?.click()}>
          {checking ? i18n.t("backup.checking") : i18n.t("backup.restore")}
        </button>
        <input ref={picker} type="file" accept=".mor,.zip,application/zip" hidden aria-hidden="true" tabIndex={-1}
          onChange={(e) => void chosen(e.target.files?.[0])} />
      </div>
      <small className="muted">{i18n.t("backup.keysNote")}</small>
      {!preview && <ErrorText error={error} />}
      <dialog ref={dialog} className="danger-dialog" aria-labelledby="restore-dialog-title" onClose={() => setPreview(null)}>
        {preview && (
          <form method="dialog" className="form" onSubmit={(e) => { e.preventDefault(); void confirm(); }}>
            <h2 id="restore-dialog-title">{i18n.t("backup.dialogTitle")}</h2>
            {made && <p className="muted">{i18n.t("backup.madeOn", { date: made })}</p>}
            <p>{i18n.t("backup.holds", { movements: preview.backup.movements, documents: preview.backup.documents,
                                         messages: preview.backup.messages, files: preview.backup.files })}</p>
            <p>{i18n.t("backup.replaces", { movements: preview.current.movements, documents: preview.current.documents,
                                            messages: preview.current.messages })}</p>
            <p><strong>{i18n.t("backup.cannotUndo")}</strong></p>
            <div className="danger-export">
              <p>{i18n.t("backup.exportFirst")}</p>
              <a className="button" href="/api/full-export" download>{i18n.t("backup.download")}</a>
            </div>
            <label className="field">
              <span>{i18n.t("danger.typeWord", { word })}</span>
              <input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" autoCapitalize="characters"
                spellCheck={false} aria-describedby="restore-word-hint" />
              <small id="restore-word-hint" className="muted">{i18n.t("danger.wordHint", { word })}</small>
            </label>
            <ErrorText error={error} />
            <div className="row">
              <button type="submit" className="danger" disabled={busy || typed !== word}>
                {busy ? i18n.t("backup.restoring") : i18n.t("backup.confirm")}
              </button>
              <button type="button" onClick={close} autoFocus>{i18n.t("danger.cancel")}</button>
            </div>
          </form>
        )}
      </dialog>
    </section>
  );
}
