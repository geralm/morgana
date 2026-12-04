import { useState, type FormEvent } from "react";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError, Capability, CapabilityView, ProviderKind } from "../types/api";
import { useServices } from "./AppServices";
import { ErrorText } from "./ErrorText";

const PROVIDERS: ProviderKind[] = ["openai", "anthropic", "local"];

/** One capability's provider (A22, AD-10). The key is sent once and only ever shown masked;
 * leaving it empty keeps the saved key (DL-45). */
export function ProviderForm({ capability, current, onSaved, onSkip }: {
  capability: Capability;
  current: CapabilityView | null;
  onSaved: () => void;
  onSkip?: () => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [provider, setProvider] = useState<ProviderKind>(current?.provider ?? "openai");
  const [model, setModel] = useState(current?.model ?? "");
  const [apiKey, setApiKey] = useState("");
  const [endpoint, setEndpoint] = useState(current?.endpoint ?? "");
  const [priceIn, setPriceIn] = useState(current?.price_in_per_million ?? "");
  const [priceOut, setPriceOut] = useState(current?.price_out_per_million ?? "");
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const isLocal = provider === "local";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const result = await services.setup.configure({
      [capability]: {
        provider,
        model: model.trim(),
        endpoint: isLocal ? endpoint.trim() : null,
        api_key: apiKey.trim() || null,
        price_in_per_million: priceIn.trim() || null,
        price_out_per_million: priceOut.trim() || null,
      },
    });
    setBusy(false);
    setApiKey("");
    if (result.ok) {
      onSaved();
    } else {
      setError(result.error);
    }
  }

  return (
    <form onSubmit={submit} className="form">
      <label>
        {i18n.t("provider.kind")}
        <select value={provider} onChange={(e) => setProvider(e.target.value as ProviderKind)}>
          {PROVIDERS.map((kind) => (
            <option key={kind} value={kind}>
              {i18n.t(`provider.kind.${kind}`)}
            </option>
          ))}
        </select>
      </label>
      <label>
        {i18n.t("provider.model")}
        <input required value={model} onChange={(e) => setModel(e.target.value)} autoComplete="off" />
      </label>
      {isLocal && (
        <label>
          {i18n.t("provider.endpoint")}
          <input type="url" required value={endpoint} onChange={(e) => setEndpoint(e.target.value)} />
          <small className="muted">{i18n.t("provider.endpointHint")}</small>
        </label>
      )}
      <label>
        {i18n.t("provider.apiKey")}
        <input type="password" autoComplete="off" required={!isLocal && !current?.api_key_masked} value={apiKey}
          onChange={(e) => setApiKey(e.target.value)} />
        {current?.api_key_masked && (
          <small className="muted">{i18n.t("provider.apiKeyKeep", { masked: current.api_key_masked })}</small>
        )}
      </label>
      <label>
        {i18n.t("provider.priceIn")}
        <input inputMode="decimal" value={priceIn} onChange={(e) => setPriceIn(e.target.value)} />
      </label>
      <label>
        {i18n.t("provider.priceOut")}
        <input inputMode="decimal" value={priceOut} onChange={(e) => setPriceOut(e.target.value)} />
        <small className="muted">{i18n.t("provider.priceHint")}</small>
      </label>
      <ErrorText error={error} />
      <div className="row">
        <button type="submit" className="primary" disabled={busy}>
          {i18n.t("provider.save")}
        </button>
        {onSkip && (
          <button type="button" onClick={onSkip}>
            {i18n.t("provider.skip")}
          </button>
        )}
      </div>
    </form>
  );
}
