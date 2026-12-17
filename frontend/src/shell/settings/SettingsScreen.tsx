import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { SettingsView } from "../../types/api";
import { useServices } from "../AppServices";
import { AccountsSection } from "./AccountsSection";
import { BackupSection } from "./BackupSection";
import { DangerZone } from "./DangerZone";
import { DebugSection } from "./DebugSection";
import { GeneralSection } from "./GeneralSection";
import { LegalSection } from "./LegalSection";
import { ProfileSection } from "./ProfileSection";
import { ProviderSection } from "./ProviderSection";
import { SessionsSection } from "./SessionsSection";
import { SupportSection } from "./SupportSection";
import { UsageSection } from "./UsageSection";

export type SettingsGroup = "profile" | "general" | "ai" | "data" | "support" | "legal";
const GROUPS: SettingsGroup[] = ["profile", "general", "ai", "data", "support", "legal"];

/** Settings (frontend.md §3, FR-SET-2). DL-174: the sections in four groups, picked from a side list on wide screens
 * and from tabs on phones (DL-175: one column, plus Support and feedback, and Licensing and terms). Categories (FR-CLS-1) and learned categories (FR-CLS-6); accounts, export and deletion arrive with their epics. */
export function SettingsScreen({ initialGroup = "profile", onBack, onLoggedOut }: {
  initialGroup?: SettingsGroup; onBack: () => void; onLoggedOut: () => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [settings, setSettings] = useState<SettingsView | null>(null);
  const [group, setGroup] = useState<SettingsGroup>(initialGroup);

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
        <div className="settings-layout">
          <nav className="settings-nav" aria-label={i18n.t("settings.title")}>
            {GROUPS.map((g) => (
              <button key={g} type="button" className={g === group ? "current" : ""}
                aria-current={g === group ? "page" : undefined} onClick={() => setGroup(g)}>
                {i18n.t(`settings.group.${g}`)}
              </button>
            ))}
          </nav>
          <div className="settings-cards">
            {/* categories, tags, hints and equivalence groups are in the Catalog place (DL-148) */}
            {({
              profile: <>
                <ProfileSection />
                <SessionsSection settings={settings} onLoggedOut={onLoggedOut} />
              </>,
              general: <>
                <GeneralSection settings={settings} onChanged={setSettings} />
                <AccountsSection onChanged={() => void load()} />
              </>,
              ai: <>
                <ProviderSection settings={settings} capability="agent" onChanged={() => void load()} />
                <ProviderSection settings={settings} capability="vision" onChanged={() => void load()} />
                <ProviderSection settings={settings} capability="transcription" onChanged={() => void load()} />
                <ProviderSection settings={settings} capability="embeddings" onChanged={() => void load()} />
                <UsageSection settings={settings} />
              </>,
              data: <>
                <BackupSection />
                <DebugSection settings={settings} onChanged={setSettings} />
                <DangerZone />
              </>,
              support: <SupportSection />,
              legal: <LegalSection />,
            } satisfies Record<SettingsGroup, ReactNode>)[group]}
          </div>
        </div>
      )}
    </main>
  );
}
