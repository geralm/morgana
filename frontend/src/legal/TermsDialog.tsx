import { useEffect, useRef } from "react";
import { MarkdownText } from "../shared/markdown/MarkdownText";
import { useI18n } from "../shared/i18n/I18n";
import { terms } from "./terms";

/** The Terms of Use in a dialog (DL-177): from the setup screen and from the "terms changed" notice. */
export function TermsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const i18n = useI18n();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open && !dialog.current?.open) {
      dialog.current?.showModal();
      // start at the title: the browser would focus, and scroll to, the Close button at the end
      dialog.current?.querySelector<HTMLElement>("#terms-title")?.focus();
      if (dialog.current) dialog.current.scrollTop = 0;
    }
    else if (!open && dialog.current?.open) dialog.current.close();
  }, [open]);
  return (
    <dialog ref={dialog} className="terms-dialog" aria-labelledby="terms-title" onClose={onClose}>
      <h2 id="terms-title" tabIndex={-1}>{i18n.t("terms.title")}</h2>
      {i18n.language !== "en" && <p className="muted">{i18n.t("terms.englishOnly")}</p>}
      <div className="terms-text"><MarkdownText text={terms.body} /></div>
      <div className="row end">
        <button type="button" className="primary" onClick={onClose}>{i18n.t("terms.close")}</button>
      </div>
    </dialog>
  );
}
