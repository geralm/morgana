import { useI18n } from "../../shared/i18n/I18n";

/** Settings › Licensing and terms (DL-175): a placeholder until the terms, licensing and IP specification is written;
 * no legal text is invented here. */
export function LegalSection() {
  const i18n = useI18n();
  return (
    <section className="card">
      <h2>{i18n.t("legal.title")}</h2>
      <p>{i18n.t("legal.preparing")}</p>
      <p className="muted">{i18n.t("legal.version", { version: __APP_VERSION__ })}</p>
    </section>
  );
}
