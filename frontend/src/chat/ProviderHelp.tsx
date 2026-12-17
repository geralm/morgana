import { createContext, useContext } from "react";
import { useI18n } from "../shared/i18n/I18n";
import type { ProviderProblemAttachment } from "../types/api";
import { PROVIDER_HELP, type ProviderReason } from "./ProviderReasons";


/** Opens Settings › AI providers; given by the chat screen. */
export const ProviderSettingsContext = createContext<() => void>(() => {});

/** Inside a reply the AI provider failed (DL-176): "Help ›", closed until asked; the likely cause, then short
 * fixes, a way to the provider settings and where the exact error is written. */
export function ProviderHelp({ problem }: { problem: ProviderProblemAttachment }) {
  const i18n = useI18n();
  const openProviders = useContext(ProviderSettingsContext);
  const reason: ProviderReason = problem.reason in PROVIDER_HELP ? problem.reason as ProviderReason : "unknown";
  const fixes = Array.from({ length: PROVIDER_HELP[reason] }, (_, i) => i + 1);
  return (
    <details className="provider-help">
      <summary>{i18n.t("providerHelp.title")} <span className="provider-help-chevron" aria-hidden="true">›</span></summary>
      <p className="provider-help-cause">{i18n.t(`providerHelp.${reason}.cause`)}</p>
      <ul>
        {fixes.map((n) => <li key={n}>{i18n.t(`providerHelp.${reason}.fix${n}` as `providerHelp.unknown.fix${1 | 2 | 3}`)}</li>)}
      </ul>
      <button type="button" onClick={openProviders}>{i18n.t("providerHelp.open")}</button>
      <small className="muted">{i18n.t("providerHelp.log")} <code>docker compose logs backend</code></small>
    </details>
  );
}
