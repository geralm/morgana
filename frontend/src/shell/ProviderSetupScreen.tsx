import { AuthFrame } from "./AuthFrame";
import { useI18n } from "../shared/i18n/I18n";
import { ProviderForm } from "./ProviderForm";

/** Setup after the owner exists (A22), in one step (DL-180): the assistant's provider, key and model, and an optional
 * model for photos with the same key. Prices, and other providers for photos or voice, are in Settings. The screen
 * says where photos and documents go (A24). It can be skipped. */
export function ProviderSetupScreen({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  return (
    <AuthFrame>
      <h1>{i18n.t("provider.title")}</h1>
      <p className="muted">{i18n.t("provider.intro")}</p>
      <ProviderForm capability="agent" current={null} photos onSaved={onDone} onSkip={onDone} />
      <p className="notice">{i18n.t("provider.privacy")}</p>
    </AuthFrame>
  );
}
