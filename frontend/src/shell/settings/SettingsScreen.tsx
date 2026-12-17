import { useCallback, useEffect, useState } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { SettingsView } from "../../types/api";
import { useServices } from "../AppServices";
import { AccountsSection } from "./AccountsSection";
import { BackupSection } from "./BackupSection";
import { DangerZone } from "./DangerZone";
import { DebugSection } from "./DebugSection";
import { GeneralSection } from "./GeneralSection";
import { ProfileSection } from "./ProfileSection";
import { ProviderSection } from "./ProviderSection";
import { SessionsSection } from "./SessionsSection";
import { UsageSection } from "./UsageSection";

/** Settings (frontend.md §3, FR-SET-2). Categories (FR-CLS-1) and learned categories (FR-CLS-6); accounts, export and deletion arrive with their epics. */
export function SettingsScreen({ onBack, onLoggedOut }: { onBack: () => void; onLoggedOut: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [settings, setSettings] = useState<SettingsView | null>(null);

  const load = useCallback(async () => {
    const result = await services.settings.get();
    if (result.ok) setSettings(result.data);
  }, [services]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <main className="screen settings">
      <header className="row between">
        <h1>{i18n.t("settings.title")}</h1>
        <button type="button" className="link" onClick={onBack}>{i18n.t("settings.back")}</button>
      </header>
      {settings === null ? (
        <p className="muted">{i18n.t("app.loading")}</p>
      ) : (
        <>
          <ProfileSection />
          <GeneralSection settings={settings} onChanged={setSettings} />
          <ProviderSection settings={settings} capability="agent" onChanged={() => void load()} />
          <ProviderSection settings={settings} capability="vision" onChanged={() => void load()} />
          <ProviderSection settings={settings} capability="transcription" onChanged={() => void load()} />
          <ProviderSection settings={settings} capability="embeddings" onChanged={() => void load()} />
          <AccountsSection onChanged={() => void load()} />
          {/* categories, tags, hints and equivalence groups are in the Catalog place (DL-148) */}
          <UsageSection settings={settings} />
          <SessionsSection settings={settings} onLoggedOut={onLoggedOut} />
          <DebugSection settings={settings} onChanged={setSettings} />
          <BackupSection />
          <DangerZone />
        </>
      )}
    </main>
  );
}
