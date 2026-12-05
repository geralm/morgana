import { useState } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, Capability, SettingsView } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";
import { ProviderForm } from "../ProviderForm";

/** One capability's provider, key shown masked only (AD-10, A22): the assistant's, or the one that receives
 * photos (AD-20), with where photos and documents go (A24), or the optional one for similar products (DL-78,
 * OpenAI or a local endpoint: Anthropic has no embeddings). Voice arrives with its epic. */
export function ProviderSection({ settings, capability, onChanged }: {
  settings: SettingsView;
  capability: Extract<Capability, "agent" | "vision" | "embeddings">;
  onChanged: () => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const current = settings.capabilities.find((c) => c.capability === capability) ?? null;
  const [error, setError] = useState<ApiError | null>(null);

  async function remove() {
    const result = await services.setup.configure({ [capability]: null });
    if (result.ok) onChanged();
    else setError(result.error);
  }

  return (
    <section className="card">
      <h2>{i18n.t(`settings.provider.${capability}`)}</h2>
      {current === null && <p className="muted">{i18n.t(`settings.providerNone.${capability}`)}</p>}
      {capability === "vision" && <p className="notice">{i18n.t("provider.privacy")}</p>}
      {capability === "embeddings" && <p className="muted">{i18n.t("settings.embeddingsHint")}</p>}
      <ProviderForm key={JSON.stringify(current)} capability={capability} current={current} onSaved={onChanged}
        providers={capability === "embeddings" ? ["openai", "local"] : undefined} />
      {current !== null && (
        <button type="button" className="danger-link" onClick={() => void remove()}>{i18n.t("settings.providerRemove")}</button>
      )}
      <ErrorText error={error} />
    </section>
  );
}
