import { useState } from "react";
import { useI18n } from "../shared/i18n/I18n";

export type DashboardTab = "overview" | "movements" | "products" | "trends";
const TABS: DashboardTab[] = ["overview", "movements", "products", "trends"];

/** The dashboard (frontend.md §3, FR-DSH-1, DL-118): Overview · Movements · Products · Trends. */
export function DashboardScreen({ onUnprocessed }: { onUnprocessed: () => void }) {
  const i18n = useI18n();
  const [tab, setTab] = useState<DashboardTab>("overview");
  void onUnprocessed;
  return (
    <main className="screen dashboard">
      <div className="tabs" role="tablist" aria-label={i18n.t("menu.dashboard")}>
        {TABS.map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? "current" : ""}
            onClick={() => setTab(t)}>{i18n.t(`dashboard.tab.${t}`)}</button>
        ))}
      </div>
      <section role="tabpanel" aria-label={i18n.t(`dashboard.tab.${tab}`)}>
        <p className="muted">{i18n.t(`dashboard.tab.${tab}`)}</p>
      </section>
    </main>
  );
}
