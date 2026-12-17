import { terms } from "../legal/terms";
import { TermsDialog } from "../legal/TermsDialog";
import { AuthFrame } from "./AuthFrame";
import { BrandLogo } from "./BrandLogo";
import { useState, type FormEvent } from "react";
import { BackupErrors } from "../shared/BackupErrors";
import { LocaleDefaults } from "../shared/LocaleDefaults";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError } from "../types/api";
import { Field } from "./Field";
import { useServices } from "./AppServices";
import { ErrorText } from "./ErrorText";
import { CurrencySelect } from "./CurrencySelect";
import { TimezoneSelect } from "./TimezoneSelect";

const defaults = new LocaleDefaults();
const backupErrors = new BackupErrors();
const MIN_PASSWORD = 8;

type Step = "welcome" | "start" | "account";

/** First launch in three steps (DL-180): a welcome, how to start, then the account. Start fresh: email and password
 * (DL-173), currency and time zone chosen from lists (FR-SET-1, DL-38). Restore: a backup with a new email and
 * password (DL-157). Creating the account accepts the Terms of Use (DL-177) and logs the user in. */
export function SetupScreen({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  const [step, setStep] = useState<Step>("welcome");
  const [restoring, setRestoring] = useState(false);

  if (step === "welcome") {
    return (
      <main className="screen welcome">
        <BrandLogo height={64} />
        <p className="welcome-tagline">{i18n.t("welcome.tagline")}</p>
        <button type="button" className="primary welcome-start" onClick={() => setStep("start")}>
          {i18n.t("welcome.start")}
        </button>
      </main>
    );
  }
  if (step === "start") {
    return (
      <AuthFrame>
        <h1 id="setup-start-title">{i18n.t("setup.start")}</h1>
        <form className="form" onSubmit={(e) => { e.preventDefault(); setStep("account"); }}>
          <fieldset className="setup-start" aria-labelledby="setup-start-title">
            <label className="choice">
              <input type="radio" name="start" checked={!restoring} onChange={() => setRestoring(false)} />
              {i18n.t("setup.startFresh")}
            </label>
            <label className="choice">
              <input type="radio" name="start" checked={restoring} onChange={() => setRestoring(true)} />
              {i18n.t("setup.startRestore")}
            </label>
          </fieldset>
          <button type="submit" className="primary">{i18n.t("setup.next")}</button>
        </form>
      </AuthFrame>
    );
  }
  return <AccountStep restoring={restoring} onBack={() => setStep("start")} onDone={onDone} />;
}

function AccountStep({ restoring, onBack, onDone }: { restoring: boolean; onBack: () => void; onDone: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [currency, setCurrency] = useState(defaults.currency());
  const [timezone, setTimezone] = useState(defaults.timezone());
  const [backup, setBackup] = useState<File | null>(null);
  const [error, setError] = useState<ApiError | string | null>(null);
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
      home_currency: currency,
      timezone,
      language: navigator.language || "en",
      terms_version: terms.version,
    });
    setBusy(false);
    if (result.ok) onDone();
    else setError(result.error);
  }

  return (
    <AuthFrame>
      <h1>{i18n.t(restoring ? "setup.startRestore" : "setup.account")}</h1>
      <p className="muted">{i18n.t("setup.intro")}</p>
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
              <CurrencySelect value={currency} onChange={setCurrency} />
            </Field>
            <Field label={i18n.t("setup.timezone")}>
              <TimezoneSelect value={timezone} onChange={setTimezone} />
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
        <div className="row between">
          <button type="button" disabled={busy} onClick={onBack}>{i18n.t("setup.back")}</button>
          <button type="submit" className="primary" disabled={busy || (restoring && !backup)}>
            {busy && restoring ? i18n.t("setup.restoring") : i18n.t(restoring ? "setup.restore" : "setup.create")}
          </button>
        </div>
      </form>
    </AuthFrame>
  );
}
