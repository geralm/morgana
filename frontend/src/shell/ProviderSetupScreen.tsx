import { AuthFrame } from "./AuthFrame";
import { useState } from "react";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError } from "../types/api";
import { useServices } from "./AppServices";
import { ErrorText } from "./ErrorText";
import { ProviderForm, type SavedProvider } from "./ProviderForm";

/** Setup after the owner exists (A22): the assistant's provider, then the provider that receives photos.
 * Both can be skipped. The screen says where photos and documents go (A24). When the provider says the assistant's
 * model reads images, the photos step offers it in one tap (DL-144). */
export function ProviderSetupScreen({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [step, setStep] = useState<"agent" | "vision">("agent");
  const [agent, setAgent] = useState<SavedProvider | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  async function useSame(same: SavedProvider) {
    setBusy(true);
    setError(null);
    const result = await services.setup.configure({
      vision: { provider: same.provider, model: same.model, endpoint: same.endpoint, api_key: same.apiKey,
                price_in_per_million: same.priceIn, price_out_per_million: same.priceOut },
    });
    setBusy(false);
    if (result.ok) onDone();
    else setError(result.error);
  }

  return (
    <AuthFrame>
      {step === "agent" ? (
        <>
          <h1>{i18n.t("provider.title")}</h1>
          <p className="muted">{i18n.t("provider.intro")}</p>
          <ProviderForm key="agent" capability="agent" current={null}
            onSaved={(saved) => { setAgent(saved); setStep("vision"); }}
            onSkip={() => setStep("vision")} />
        </>
      ) : (
        <>
          <h1>{i18n.t("provider.vision.title")}</h1>
          <p className="muted">{i18n.t("provider.vision.intro")}</p>
          <p className="notice">{i18n.t("provider.privacy")}</p>
          {agent?.acceptsImages === true && (
            <div className="same-provider">
              <p>{i18n.t("provider.same.text", { model: agent.model })}</p>
              <button type="button" className="primary" disabled={busy} onClick={() => void useSame(agent)}>
                {i18n.t("provider.same.use")}
              </button>
              <ErrorText error={error} />
            </div>
          )}
          <ProviderForm key="vision" capability="vision" current={null} onSaved={onDone} onSkip={onDone} />
        </>
      )}
    </AuthFrame>
  );
}
