import { useI18n } from "../shared/i18n/I18n";
import { ProviderForm } from "./ProviderForm";

/** Second setup step: the agent capability (A22). Can be skipped; the chat then explains what is missing. */
export function ProviderSetupScreen({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  return (
    <main className="screen narrow">
      <h1>{i18n.t("provider.title")}</h1>
      <p className="muted">{i18n.t("provider.intro")}</p>
      <ProviderForm capability="agent" current={null} onSaved={onDone} onSkip={onDone} />
    </main>
  );
}
