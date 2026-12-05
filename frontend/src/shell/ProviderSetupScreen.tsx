import { useState } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { ProviderForm } from "./ProviderForm";

/** Setup after the owner exists (A22): the assistant's provider, then the provider that receives photos.
 * Both can be skipped. The screen says where photos and documents go (A24). */
export function ProviderSetupScreen({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  const [step, setStep] = useState<"agent" | "vision">("agent");
  return (
    <main className="screen narrow">
      {step === "agent" ? (
        <>
          <h1>{i18n.t("provider.title")}</h1>
          <p className="muted">{i18n.t("provider.intro")}</p>
          <ProviderForm key="agent" capability="agent" current={null} onSaved={() => setStep("vision")}
            onSkip={() => setStep("vision")} />
        </>
      ) : (
        <>
          <h1>{i18n.t("provider.vision.title")}</h1>
          <p className="muted">{i18n.t("provider.vision.intro")}</p>
          <p className="notice">{i18n.t("provider.privacy")}</p>
          <ProviderForm key="vision" capability="vision" current={null} onSaved={onDone} onSkip={onDone} />
        </>
      )}
    </main>
  );
}
