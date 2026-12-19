import { useEffect, useRef, useState, type FormEvent } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { KeyMask } from "../shared/KeyMask";
import type { ApiError, Capability, CapabilityView, ModelOption, ProviderKind } from "../types/api";
import { Field } from "./Field";
import { useServices } from "./AppServices";
import { ErrorText } from "./ErrorText";
import { ModelSuggestion } from "./ModelSuggestion";

const PROVIDERS: ProviderKind[] = ["openai", "anthropic", "local"];
const OTHER = "\u0000other";
const LIST_DELAY_MS = 600;
const keyMask = new KeyMask();
const SUGGESTION = new ModelSuggestion();

/** What was saved. The key is only the one the owner just typed; the server never sends a key back (AD-10). */
export interface SavedProvider {
  provider: ProviderKind;
  model: string;
  endpoint: string | null;
  apiKey: string | null;
  priceIn: string | null;
  priceOut: string | null;
}

/** One capability's provider (A22, AD-10). The key is sent once and only ever shown masked;
 * leaving it empty keeps the saved key (DL-45). The model is chosen from the provider's own list, fetched live with
 * the key (DL-143), or typed when the list cannot be loaded or the model is not in it.
 * With `photos` (first setup, DL-180) there are no prices and an optional model for photos follows: same provider,
 * same key, saved in the same request. It starts as the chosen model when that model reads images. */
export function ProviderForm({ capability, current, onSaved, onSkip, providers = PROVIDERS, photos = false }: {
  capability: Capability;
  photos?: boolean;
  providers?: ProviderKind[];
  current: CapabilityView | null;
  onSaved: (saved: SavedProvider) => void;
  onSkip?: () => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [provider, setProvider] = useState<ProviderKind>(current?.provider ?? providers[0] ?? "openai");
  const [model, setModel] = useState(current?.model ?? "");
  const [apiKey, setApiKey] = useState("");
  const [endpoint, setEndpoint] = useState(current?.endpoint ?? "");
  const [priceIn, setPriceIn] = useState(current?.price_in_per_million ?? "");
  const [priceOut, setPriceOut] = useState(current?.price_out_per_million ?? "");
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [models, setModels] = useState<ModelOption[] | null>(null);
  const [listing, setListing] = useState(false);
  const [listError, setListError] = useState<ApiError | null>(null);
  const [typing, setTyping] = useState(false);
  const [photoModel, setPhotoModel] = useState("");
  const [photoTouched, setPhotoTouched] = useState(false);
  const request = useRef(0);
  const isLocal = provider === "local";
  const savedKey = current?.provider === provider && Boolean(current?.api_key_masked);
  const canList = isLocal ? /^https?:\/\/\S+/.test(endpoint.trim()) : apiKey.trim() !== "" || savedKey;

  // The provider's models for this key or endpoint, asked once typing pauses; an older answer is ignored.
  useEffect(() => {
    const id = ++request.current;
    setModels(null);
    setListError(null);
    if (!canList) {
      setListing(false);
      return;
    }
    setListing(true);
    const timer = window.setTimeout(async () => {
      const found = await services.setup.models({ capability, provider, api_key: apiKey.trim() || null,
                                                  endpoint: isLocal ? endpoint.trim() : null });
      if (id !== request.current) return;
      setListing(false);
      if (found.ok) {
        setModels(found.data.models);
        // DL-184: with no model chosen yet, the suggested one is preselected; the owner can still pick another
        setModel((chosen) => SUGGESTION.pick(found.data.models, chosen));
      } else setListError(found.error);
    }, LIST_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [services, capability, provider, apiKey, endpoint, isLocal, canList]);

  const listed = models !== null && models.length > 0;
  const choosing = listed && !typing;
  const options = listed && model && !models.some((m) => m.id === model) ? [{ id: model, accepts_images: null }, ...models] : models ?? [];

  // The photo model follows the chosen model while it reads images, until the owner picks one themselves.
  const readsImages = models?.find((m) => m.id === model)?.accepts_images === true;
  useEffect(() => {
    if (photos && !photoTouched) setPhotoModel(readsImages ? model : "");
  }, [photos, photoTouched, readsImages, model]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const saved: SavedProvider = {
      provider,
      model: model.trim(),
      endpoint: isLocal ? endpoint.trim() : null,
      apiKey: apiKey.trim() || null,
      priceIn: priceIn.trim() || null,
      priceOut: priceOut.trim() || null,
    };
    const result = await services.setup.configure({
      [capability]: {
        provider: saved.provider,
        model: saved.model,
        endpoint: saved.endpoint,
        api_key: saved.apiKey,
        price_in_per_million: saved.priceIn,
        price_out_per_million: saved.priceOut,
      },
      ...(photos && photoModel.trim() ? { vision: {
        provider: saved.provider, model: photoModel.trim(), endpoint: saved.endpoint, api_key: saved.apiKey,
        price_in_per_million: null, price_out_per_million: null,
      } } : {}),
    });
    setBusy(false);
    setApiKey("");
    if (result.ok) {
      onSaved(saved);
    } else {
      setError(result.error);
    }
  }

  const modelHint = listing ? i18n.t("provider.modelsLoading")
    : listError ? listError.message
    : !canList ? i18n.t(isLocal ? "provider.modelsNeedEndpoint" : "provider.modelsNeedKey")
    : undefined;

  return (
    <form onSubmit={submit} className="form">
      <Field label={i18n.t("provider.kind")}>
        <select value={provider} onChange={(e) => { setProvider(e.target.value as ProviderKind); setTyping(false); }}>
          {providers.map((kind) => (
            <option key={kind} value={kind}>
              {i18n.t(`provider.kind.${kind}`)}
            </option>
          ))}
        </select>
      </Field>
      {isLocal && (
        <Field label={i18n.t("provider.endpoint")} hint={i18n.t("provider.endpointHint")}>
          <input type="url" required value={endpoint} onChange={(e) => setEndpoint(e.target.value)} />
        </Field>
      )}
      {/* DL-147: the saved key shows masked in the field (placeholder) and a new key shows how it will be saved */}
      <Field label={i18n.t("provider.apiKey")}
        hint={apiKey.trim() ? i18n.t("provider.apiKeyWillSave", { masked: keyMask.mask(apiKey) })
          : savedKey && current?.api_key_masked ? i18n.t("provider.apiKeyKeep", { masked: current.api_key_masked }) : undefined}>
        <input type="password" autoComplete="off" required={!isLocal && !current?.api_key_masked} value={apiKey}
          placeholder={savedKey && current?.api_key_masked ? current.api_key_masked : undefined}
          className={savedKey && current?.api_key_masked ? "saved-key" : undefined}
          onChange={(e) => setApiKey(e.target.value)} />
      </Field>
      <Field label={i18n.t("provider.model")} hint={choosing
        ? (options.find((m) => m.id === model)?.recommended ? i18n.t("provider.modelSuggested") : undefined) : modelHint}>
        {choosing ? (
          <select required value={model} onChange={(e) => {
            if (e.target.value === OTHER) { setTyping(true); setModel(""); } else setModel(e.target.value);
          }}>
            <option value="" disabled>{i18n.t("provider.modelChoose")}</option>
            {options.map((m) => (
              <option key={m.id} value={m.id}>{[m.id, m.recommended && i18n.t("provider.modelRecommended"),
                m.accepts_images && i18n.t("provider.modelImages")].filter(Boolean).join(" · ")}</option>
            ))}
            <option value={OTHER}>{i18n.t("provider.modelOther")}</option>
          </select>
        ) : (
          <input required value={model} onChange={(e) => setModel(e.target.value)} autoComplete="off" />
        )}
      </Field>
      {listed && typing && (
        <button type="button" className="link" onClick={() => { setTyping(false); setModel(""); }}>
          {i18n.t("provider.modelBack")}
        </button>
      )}
      {photos ? (
        <Field label={i18n.t("provider.photoModel")} hint={i18n.t("provider.photoModelHint")}>
          {choosing ? (
            <select value={photoModel} onChange={(e) => { setPhotoTouched(true); setPhotoModel(e.target.value); }}>
              <option value="">{i18n.t("provider.photoNone")}</option>
              {options.map((m) => (
                <option key={m.id} value={m.id}>{[m.id, m.recommended && i18n.t("provider.modelRecommended"),
                m.accepts_images && i18n.t("provider.modelImages")].filter(Boolean).join(" · ")}</option>
              ))}
            </select>
          ) : (
            <input value={photoModel} autoComplete="off" placeholder={i18n.t("provider.photoNone")}
              onChange={(e) => { setPhotoTouched(true); setPhotoModel(e.target.value); }} />
          )}
        </Field>
      ) : (
        <>
          <Field label={i18n.t("provider.priceIn")}>
            <input inputMode="decimal" value={priceIn} onChange={(e) => setPriceIn(e.target.value)} />
          </Field>
          <Field label={i18n.t("provider.priceOut")} hint={i18n.t("provider.priceHint")}>
            <input inputMode="decimal" value={priceOut} onChange={(e) => setPriceOut(e.target.value)} />
          </Field>
        </>
      )}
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
