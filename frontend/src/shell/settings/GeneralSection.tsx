import { useState, type FormEvent } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, CardLanguage, SettingsChange, SettingsView } from "../../types/api";

const LANGUAGES: CardLanguage[] = ["en", "es"];
import { Field } from "../Field";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";

/** Default account, home currency (FR-SET-3 warning), time zone, card language (FR-SET-2, DL-48). The mode is in the chat header. */
export function GeneralSection({ settings, onChanged }: { settings: SettingsView; onChanged: (s: SettingsView) => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [account, setAccount] = useState(settings.default_account_id ?? "");
  const [currency, setCurrency] = useState(settings.home_currency ?? "");
  const [timezone, setTimezone] = useState(settings.timezone ?? "");
  const [language, setLanguage] = useState<CardLanguage>(settings.language);
  const [error, setError] = useState<ApiError | null>(null);
  const [confirm, setConfirm] = useState<ApiError | null>(null);
  const [saved, setSaved] = useState(false);

  async function save(confirmCurrency: boolean) {
    const change: SettingsChange = {};
    if (account && account !== settings.default_account_id) change.default_account_id = account;
    if (currency && currency !== settings.home_currency) change.home_currency = currency.toUpperCase();
    if (timezone && timezone !== settings.timezone) change.timezone = timezone;
    if (language !== settings.language) change.language = language;
    if (confirmCurrency) change.confirm_currency_change = true;
    setError(null);
    setSaved(false);
    const result = await services.settings.update(change);
    if (result.ok) {
      setConfirm(null);
      setSaved(true);
      onChanged(result.data);
    } else if (result.error.code === "confirmation_required") {
      setConfirm(result.error);
    } else {
      setError(result.error);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void save(false);
  }

  return (
    <section className="card">
      <h2>{i18n.t("settings.general")}</h2>
      <form className="form" onSubmit={submit}>
        <Field label={i18n.t("settings.defaultAccount")} hint={i18n.t("settings.defaultAccountHint")}>
          <select value={account} onChange={(e) => setAccount(e.target.value)}>
            {settings.accounts.map((a) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>
        </Field>
        <Field label={i18n.t("setup.currency")}>
          <input maxLength={3} minLength={3} value={currency} onChange={(e) => setCurrency(e.target.value.toUpperCase())} />
        </Field>
        <Field label={i18n.t("setup.timezone")}>
          <input value={timezone} onChange={(e) => setTimezone(e.target.value)} />
        </Field>
        <Field label={i18n.t("settings.language")} hint={i18n.t("settings.languageHint")}>
          <select value={language} onChange={(e) => setLanguage(e.target.value as CardLanguage)}>
            {LANGUAGES.map((code) => (
              <option key={code} value={code}>{i18n.t(`language.${code}`)}</option>
            ))}
          </select>
        </Field>
        <p className="muted">{i18n.t("settings.storage", { persistence: settings.persistence === "csv" ? "CSV" : "SQLite" })}</p>
        {confirm && (
          <div className="warning" role="alert">
            <p>{confirm.message}</p>
            <button type="button" onClick={() => void save(true)}>{i18n.t("settings.currencyConfirm")}</button>
          </div>
        )}
        <ErrorText error={error} />
        {saved && <p className="muted" role="status">{i18n.t("settings.saved")}</p>}
        <button type="submit" className="primary">{i18n.t("settings.save")}</button>
      </form>
    </section>
  );
}
