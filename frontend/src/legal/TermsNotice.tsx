import { useEffect, useState } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { useServices } from "../shell/AppServices";
import { terms } from "./terms";
import { TermsDialog } from "./TermsDialog";

/** DL-177: one line above every screen when the Terms of Use in this build are newer than the ones the user accepted
 * (or none were recorded, on an instance set up before them). Opening them records the acceptance. */
export function TermsNotice() {
  const i18n = useI18n();
  const services = useServices();
  const [outdated, setOutdated] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    void services.auth.me().then((r) => r.ok && setOutdated(r.data.terms_accepted?.version !== terms.version));
  }, [services]);

  function read() {
    setOpen(true);
    void services.auth.acceptTerms(terms.version).then((r) => r.ok && setOutdated(false));
  }

  if (!outdated && !open) return null;
  return (
    <>
      {outdated && (
        <div className="terms-notice" role="status">
          <span>{i18n.t("terms.changed", { version: terms.version })}</span>
          <button type="button" className="link" onClick={read}>{i18n.t("terms.read")}</button>
        </div>
      )}
      <TermsDialog open={open} onClose={() => setOpen(false)} />
    </>
  );
}
