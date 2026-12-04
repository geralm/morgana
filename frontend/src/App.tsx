import { useEffect, useMemo } from "react";
import { AppServices, AppServicesContext } from "./shell/AppServices";
import { AppShell } from "./shell/AppShell";
import { I18n, I18nContext } from "./shared/i18n/I18n";
import { en } from "./shared/i18n/en";
import { es } from "./shared/i18n/es";

export function App() {
  const services = useMemo(() => new AppServices(), []);
  const i18n = useMemo(() => I18n.fromBrowser({ en, es }), []);
  useEffect(() => {
    document.documentElement.lang = i18n.language;
  }, [i18n]);
  return (
    <I18nContext.Provider value={i18n}>
      <AppServicesContext.Provider value={services}>
        <AppShell />
      </AppServicesContext.Provider>
    </I18nContext.Provider>
  );
}
