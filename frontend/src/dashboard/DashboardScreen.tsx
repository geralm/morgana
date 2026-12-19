import { useState } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { MovementsTab } from "./MovementsTab";
import { OverviewTab } from "./OverviewTab";
import { TrendsTab } from "./TrendsTab";

export type DashboardTab = "overview" | "movements" | "trends";
const TABS: DashboardTab[] = ["overview", "movements", "trends"];

/** The dashboard (frontend.md §3, FR-DSH-1, DL-118): Overview · Movements · Trends. Products moved to the Catalog
 * place with categories and hints (DL-148). */
export function DashboardScreen({ onReview, onUnprocessed }: { onReview: () => void; onUnprocessed: () => void }) {
  const i18n = useI18n();
  const [tab, setTab] = useState<DashboardTab>("overview");
  return (
    <main className="screen dashboard">
      <div className="tabs" role="tablist" aria-label={i18n.t("menu.dashboard")}>
        {TABS.map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? "current" : ""}
            onClick={() => setTab(t)}>{i18n.t(`dashboard.tab.${t}`)}</button>
        ))}
      </div>
      <section role="tabpanel" aria-label={i18n.t(`dashboard.tab.${tab}`)}>
        {tab === "overview" && <OverviewTab onReview={onReview} onUnprocessed={onUnprocessed} />}
        {tab === "trends" && <TrendsTab />}
        {tab === "movements" && <MovementsTab onUnprocessed={onUnprocessed} />}
      </section>
    </main>
  );
}
