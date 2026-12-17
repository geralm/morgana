import { useEffect, useRef, useState, type FormEvent } from "react";
import { Icon } from "../../shared/Icon";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";

const MAX_TEXT = 2000;

/** Stars and a few words for the Morgana team (DL-175). One tap on a star is enough to send; the words are optional.
 * Only what is written here goes out, with the app's version and language, plus the anonymous usage details when the
 * owner ticks the box, which starts unticked (DL-178). */
export function FeedbackDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const dialog = useRef<HTMLDialogElement>(null);
  const [rating, setRating] = useState(0);
  const [hover, setHover] = useState(0);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | string | null>(null);
  const [thanked, setThanked] = useState(false);
  const [diagnostics, setDiagnostics] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);

  useEffect(() => {
    if (open && !dialog.current?.open) {
      setRating(0); setText(""); setError(null); setThanked(false); setDiagnostics(false); setPreview(null);
      dialog.current?.showModal();
    } else if (!open && dialog.current?.open) {
      dialog.current.close();
    }
  }, [open]);

  async function send(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const result = await services.feedback.send({
      rating, text, version: __APP_VERSION__, language: i18n.language, include_diagnostics: diagnostics });
    setBusy(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setThanked(true);
    window.setTimeout(onClose, 1600);
  }

  async function showPreview() {
    const result = await services.feedback.diagnostics(__APP_VERSION__, i18n.language);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setPreview(JSON.stringify(result.data.diagnostics, null, 2));
  }

  const shown = hover || rating;
  return (
    <dialog ref={dialog} className="feedback-dialog" aria-labelledby="feedback-title" onClose={onClose}>
      {thanked ? (
        <p className="feedback-thanks" role="status">{i18n.t("feedback.thanks")}</p>
      ) : (
        <form className="form" onSubmit={(e) => void send(e)}>
          <h2 id="feedback-title">{i18n.t("feedback.title")}</h2>
          <div className="stars" role="radiogroup" aria-label={i18n.t("feedback.rating")} onMouseLeave={() => setHover(0)}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} type="button" role="radio" aria-checked={rating === n}
                aria-label={i18n.t("feedback.stars", { count: n })} className={n <= shown ? "on" : ""}
                onMouseEnter={() => setHover(n)} onClick={() => setRating(rating === n ? 0 : n)}>
                <Icon name="star" size={34} />
              </button>
            ))}
          </div>
          <textarea rows={4} maxLength={MAX_TEXT} value={text} placeholder={i18n.t("feedback.placeholder")}
            aria-label={i18n.t("feedback.textLabel")} onChange={(e) => setText(e.target.value)} />
          <label className="feedback-diagnostics">
            <input type="checkbox" checked={diagnostics} onChange={(e) => setDiagnostics(e.target.checked)} />
            {i18n.t("feedback.diagnostics")}
          </label>
          <details className="feedback-diagnostics-what">
            <summary>{i18n.t("feedback.diagnosticsWhat")}</summary>
            <ul>
              {(["1", "2", "3", "4"] as const).map((n) => <li key={n}>{i18n.t(`feedback.diagnosticsLine${n}`)}</li>)}
            </ul>
            {preview === null
              ? <button type="button" className="link" onClick={() => void showPreview()}>{i18n.t("feedback.diagnosticsShow")}</button>
              : <pre className="feedback-diagnostics-json" tabIndex={0}>{preview}</pre>}
          </details>
          <small className="muted">{i18n.t("feedback.privacy")}</small>
          <ErrorText error={error} />
          <div className="row end">
            <button type="button" className="link" onClick={onClose}>{i18n.t("feedback.cancel")}</button>
            <button type="submit" className="primary" disabled={busy || (rating === 0 && !text.trim())}>
              {i18n.t("feedback.send")}
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
}
