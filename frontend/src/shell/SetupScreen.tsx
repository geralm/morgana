import { useState, type FormEvent } from "react";
import { LocaleDefaults } from "../shared/LocaleDefaults";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError, Persistence } from "../types/api";
import { useServices } from "./AppServices";
import { ErrorText } from "./ErrorText";

const defaults = new LocaleDefaults();
const MIN_PASSWORD = 8;

/** First launch (FR-SET-1, DL-37, DL-38): password, store, currency and time zone. Logs the owner in. */
export function SetupScreen({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [persistence, setPersistence] = useState<Persistence>("csv");
  const [currency, setCurrency] = useState(defaults.currency());
  const [timezone, setTimezone] = useState(defaults.timezone());
  const [error, setError] = useState<ApiError | string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== repeat) {
      setError(i18n.t("setup.passwordMismatch"));
      return;
    }
    setBusy(true);
    setError(null);
    const result = await services.setup.createOwner({
      password,
      persistence,
      home_currency: currency.trim().toUpperCase(),
      timezone: timezone.trim() || null,
    });
    setBusy(false);
    if (result.ok) {
      onDone();
    } else {
      setError(result.error);
    }
  }

  return (
    <main className="screen narrow">
      <h1>{i18n.t("setup.title")}</h1>
      <p className="muted">{i18n.t("setup.intro")}</p>
      <form onSubmit={submit} className="form">
        <label>
          {i18n.t("setup.password")}
          <input type="password" autoComplete="new-password" required minLength={MIN_PASSWORD} value={password}
            onChange={(e) => setPassword(e.target.value)} />
          <small className="muted">{i18n.t("setup.passwordHint")}</small>
        </label>
        <label>
          {i18n.t("setup.passwordRepeat")}
          <input type="password" autoComplete="new-password" required value={repeat}
            onChange={(e) => setRepeat(e.target.value)} />
        </label>
        <fieldset>
          <legend>{i18n.t("setup.storage")}</legend>
          {(["csv", "sqlite"] as const).map((kind) => (
            <label key={kind} className="choice">
              <input type="radio" name="persistence" value={kind} checked={persistence === kind}
                onChange={() => setPersistence(kind)} />
              {i18n.t(kind === "csv" ? "setup.storage.csv" : "setup.storage.sqlite")}
            </label>
          ))}
          <small className="muted">{i18n.t("setup.storageHint")}</small>
        </fieldset>
        <label>
          {i18n.t("setup.currency")}
          <input required maxLength={3} minLength={3} autoCapitalize="characters" value={currency}
            onChange={(e) => setCurrency(e.target.value.toUpperCase())} />
          <small className="muted">{i18n.t("setup.currencyHint")}</small>
        </label>
        <label>
          {i18n.t("setup.timezone")}
          <input value={timezone} onChange={(e) => setTimezone(e.target.value)} />
        </label>
        <ErrorText error={error} />
        <button type="submit" className="primary" disabled={busy}>
          {i18n.t("setup.create")}
        </button>
      </form>
    </main>
  );
}
