import { useState } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, SettingsView } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";
import { ProviderForm } from "../ProviderForm";

/** The agent capability's provider, key shown masked only (AD-10, A22). Other capabilities arrive with their epics. */
export function ProviderSection({ settings, onChanged }: { settings: SettingsView; onChanged: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const current = settings.capabilities.find((c) => c.capability === "agent") ?? null;
  const [error, setError] = useState<ApiError | null>(null);

  async function remove() {
    const result = await services.setup.configure({ agent: null });
    if (result.ok) onChanged();
    else setError(result.error);
  }

  return (
    <section className="card">
      <h2>{i18n.t("settings.provider")}</h2>
      {current === null && <p className="muted">{i18n.t("settings.providerNone")}</p>}
      <ProviderForm key={JSON.stringify(current)} capability="agent" current={current} onSaved={onChanged} />
      {current !== null && (
        <button type="button" className="danger-link" onClick={() => void remove()}>{i18n.t("settings.providerRemove")}</button>
      )}
      <ErrorText error={error} />
    </section>
  );
}
