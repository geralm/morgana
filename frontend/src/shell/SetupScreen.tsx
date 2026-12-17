import { terms } from "../legal/terms";
import { TermsDialog } from "../legal/TermsDialog";
import { AuthFrame } from "./AuthFrame";
import { useState, type FormEvent } from "react";
import { BackupErrors } from "../shared/BackupErrors";
import { LocaleDefaults } from "../shared/LocaleDefaults";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError } from "../types/api";
import { Field } from "./Field";
import { useServices } from "./AppServices";
import { ErrorText } from "./ErrorText";

const defaults = new LocaleDefaults();
const backupErrors = new BackupErrors();
const MIN_PASSWORD = 8;

/** First launch (FR-SET-1, DL-37, DL-38): email and password (DL-173), currency and time zone. Logs the user in.
 * Or restore a backup (DL-157): the backup's data with a new email and password. */
export function SetupScreen({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [currency, setCurrency] = useState(defaults.currency());
  const [timezone, setTimezone] = useState(defaults.timezone());
  const [error, setError] = useState<ApiError | string | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [backup, setBackup] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [showTerms, setShowTerms] = useState(false);   // DL-177

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== repeat) {
      setError(i18n.t("setup.passwordMismatch"));
      return;
    }
    setBusy(true);
    setError(null);
    if (restoring) {
      if (!backup) return;
      const restored = await services.setup.restore(backup, email, password, terms.version);
      setBusy(false);
      if (restored.ok) onDone();
      else setError(backupErrors.explain(restored.error, i18n));
      return;
    }
    const result = await services.setup.createOwner({
      email,
      password,
      home_currency: currency.trim().toUpperCase(),
      timezone: timezone.trim() || null,
      language: navigator.language || "en",
      terms_version: terms.version,
    });
    setBusy(false);
    if (result.ok) {
      onDone();
    } else {
      setError(result.error);
    }
  }

  return (
    <AuthFrame>
      <h1>{i18n.t("setup.title")}</h1>
      <p className="muted">{i18n.t("setup.intro")}</p>
      <fieldset className="setup-start">
        <legend>{i18n.t("setup.start")}</legend>
        <label className="choice">
          <input type="radio" name="start" checked={!restoring} onChange={() => { setRestoring(false); setError(null); }} />
          {i18n.t("setup.startFresh")}
        </label>
        <label className="choice">
          <input type="radio" name="start" checked={restoring} onChange={() => { setRestoring(true); setError(null); }} />
          {i18n.t("setup.startRestore")}
        </label>
      </fieldset>
      <form onSubmit={submit} className="form">
        {restoring && (
          <Field label={i18n.t("setup.backupFile")} hint={i18n.t("setup.backupHint")}>
            <input type="file" required accept=".mor,.zip,application/zip"
              onChange={(e) => setBackup(e.target.files?.[0] ?? null)} />
          </Field>
        )}
        <Field label={i18n.t("setup.email")} hint={i18n.t("setup.emailHint")}>
          <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label={i18n.t(restoring ? "setup.newPassword" : "setup.password")} hint={i18n.t("setup.passwordHint")}>
          <input type="password" autoComplete="new-password" required minLength={MIN_PASSWORD} value={password}
            onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Field label={i18n.t("setup.passwordRepeat")}>
          <input type="password" autoComplete="new-password" required value={repeat}
            onChange={(e) => setRepeat(e.target.value)} />
        </Field>
        {!restoring && (
          <>
            <Field label={i18n.t("setup.currency")} hint={i18n.t("setup.currencyHint")}>
              <input required maxLength={3} minLength={3} autoCapitalize="characters" value={currency}
                onChange={(e) => setCurrency(e.target.value.toUpperCase())} />
            </Field>
            <Field label={i18n.t("setup.timezone")}>
              <input value={timezone} onChange={(e) => setTimezone(e.target.value)} />
            </Field>
          </>
        )}
        {restoring && <p className="muted">{i18n.t("setup.restoreNote")}</p>}
        <ErrorText error={error} />
        <p className="terms-accept">
          {i18n.t("setup.termsBefore")}{" "}
          <button type="button" className="link" onClick={() => setShowTerms(true)}>{i18n.t("terms.title")}</button>
          {i18n.t("setup.termsAfter")}
        </p>
        <TermsDialog open={showTerms} onClose={() => setShowTerms(false)} />
        <button type="submit" className="primary" disabled={busy || (restoring && !backup)}>
          {busy && restoring ? i18n.t("setup.restoring") : i18n.t(restoring ? "setup.restore" : "setup.create")}
        </button>
      </form>
    </AuthFrame>
  );
}
