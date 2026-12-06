import { useState } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { CatalogSection } from "../shell/settings/CatalogSection";
import { EquivalencesSection } from "../shell/settings/EquivalencesSection";
import { HintsSection } from "../shell/settings/HintsSection";
import { ProductsTab } from "./ProductsTab";

export type CatalogTab = "products" | "categories" | "hints";
const TABS: CatalogTab[] = ["products", "categories", "hints"];

/** DL-148: what the app knows about what you buy, in one place: Products (the table, with equivalence groups),
 * Categories (and tags) and Hints. Moved here from the dashboard and Settings; the sections are unchanged. */
export function CatalogScreen() {
  const i18n = useI18n();
  const [tab, setTab] = useState<CatalogTab>("products");
  return (
    <main className="screen dashboard catalog-screen">
      <div className="tabs" role="tablist" aria-label={i18n.t("menu.catalog")}>
        {TABS.map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? "current" : ""}
            onClick={() => setTab(t)}>{i18n.t(`catalog.tab.${t}`)}</button>
        ))}
      </div>
      <section role="tabpanel" aria-label={i18n.t(`catalog.tab.${tab}`)}>
        {tab === "products" && <><ProductsTab /><EquivalencesSection /></>}
        {tab === "categories" && <CatalogSection />}
        {tab === "hints" && <HintsSection />}
      </section>
    </main>
  );
}
