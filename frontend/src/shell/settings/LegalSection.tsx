import { changelog } from "../../legal/changelog";
import { REPOSITORY_URL, terms } from "../../legal/terms";
import { MarkdownText } from "../../shared/markdown/MarkdownText";
import { useI18n } from "../../shared/i18n/I18n";

/** Settings › Licensing and terms (DL-177): the license, the brand policy and the Terms of Use this build carries, then
 * what changed in each release (DL-184). */
export function LegalSection() {
  const i18n = useI18n();
  return (
    <section className="card">
      <h2>{i18n.t("legal.title")}</h2>
      <p>
        {i18n.t("legal.license")}{" "}
        <a href={`${REPOSITORY_URL}/blob/main/LICENSE.md`} target="_blank" rel="noreferrer">FSL-1.1-ALv2</a>
        {" · "}
        <a href={`${REPOSITORY_URL}/blob/main/docs/TRADEMARKS.md`} target="_blank" rel="noreferrer">{i18n.t("legal.trademarks")}</a>
      </p>
      <p className="muted">{i18n.t("legal.version", { version: __APP_VERSION__ })}</p>
      <h3>{i18n.t("terms.title")}</h3>
      {i18n.language !== "en" && <p className="muted">{i18n.t("terms.englishOnly")}</p>}
      <div className="terms-text"><MarkdownText text={terms.body} /></div>
      <h3>{i18n.t("legal.changelog")}</h3>
      <div className="terms-text"><MarkdownText text={changelog} /></div>
    </section>
  );
}
