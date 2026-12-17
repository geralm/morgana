import { useCallback, useEffect, useMemo, useState } from "react";
import { ChatScreen } from "../chat/ChatScreen";
import { ReviewQueueScreen } from "../review/ReviewQueueScreen";
import { UnprocessedScreen } from "../unprocessed/UnprocessedScreen";
import { useI18n } from "../shared/i18n/I18n";
import { MessageText, MessageTextContext } from "../shared/i18n/MessageText";
import type { CardLanguage, Mode } from "../types/api";
import { useServices } from "./AppServices";
import { LoginScreen } from "./LoginScreen";
import { ProviderSetupScreen } from "./ProviderSetupScreen";
import { SetupScreen } from "./SetupScreen";
import { SettingsScreen } from "./settings/SettingsScreen";
import { AppLayout, type Place } from "./SideMenu";
import type { SettingsGroup } from "./settings/SettingsScreen";
import { CatalogScreen } from "../dashboard/CatalogScreen";
import { DashboardScreen } from "../dashboard/DashboardScreen";

type Screen =
  | { kind: "loading" }
  | { kind: "unreachable" }
  | { kind: "setup" }
  | { kind: "provider" }
  | { kind: "login" }
  | { kind: "chat"; mode: Mode }
  | { kind: "settings"; group?: SettingsGroup }
  | { kind: "review" }
  | { kind: "unprocessed" }
  | { kind: "dashboard" }
  | { kind: "catalog" };

const RETRY_MS = 3000;

/** Which screen to show (frontend.md §3): setup before the owner exists, login without a session,
 * otherwise the chat. Any 401 returns to login; the event stream runs only while logged in. */
export function AppShell() {
  const i18n = useI18n();
  const services = useServices();
  const [screen, setScreen] = useState<Screen>({ kind: "loading" });
  const [cardLanguage, setCardLanguage] = useState<CardLanguage>("en");   // DL-48: the setting, not the browser's
  const words = useMemo(() => new MessageText(cardLanguage), [cardLanguage]);

  const resolve = useCallback(async () => {
    const status = await services.setup.status();
    if (!status.ok) {
      setScreen({ kind: "unreachable" });
      return;
    }
    if (!status.data.owner_exists) {
      setScreen({ kind: "setup" });
      return;
    }
    const settings = await services.settings.get();
    if (settings.ok) {
      setCardLanguage(settings.data.language);
      setScreen({ kind: "chat", mode: settings.data.mode });
    } else if (settings.status === 401) {
      setScreen({ kind: "login" });
    } else {
      setScreen({ kind: "unreachable" });
    }
  }, [services]);

  useEffect(() => {
    const toLogin = () => setScreen({ kind: "login" });
    services.client.onUnauthorized(toLogin);
    services.events.onUnauthorized(toLogin);
    void resolve();
  }, [services, resolve]);

  useEffect(() => {
    if (screen.kind === "unreachable") {
      const timer = window.setTimeout(() => void resolve(), RETRY_MS);
      return () => window.clearTimeout(timer);
    }
    return undefined;
  }, [screen, resolve]);

  const loggedIn = screen.kind === "chat" || screen.kind === "settings" || screen.kind === "review"
    || screen.kind === "unprocessed" || screen.kind === "dashboard" || screen.kind === "catalog";
  useEffect(() => {
    if (!loggedIn) {
      return undefined;
    }
    services.events.open();
    return () => services.events.close();
  }, [loggedIn, services]);

  function toLogin() {
    setScreen({ kind: "login" });
  }
  /** DL-118: the side menu's places; the chat reads the mode again when it opens. Cards are worded in the card
   * language, read again at each move, so a change made in Settings shows on the next place. */
  function go(place: Place) {
    if (place === "chat") void resolve();
    else {
      setScreen({ kind: place });
      void services.settings.get().then((s) => { if (s.ok) setCardLanguage(s.data.language); });
    }
  }

  switch (screen.kind) {
    case "loading":
      return <p className="screen muted">{i18n.t("app.loading")}</p>;
    case "unreachable":
      return <p className="screen error">{i18n.t("app.unreachable")}</p>;
    case "setup":
      return <SetupScreen onDone={() => setScreen({ kind: "provider" })} />;
    case "provider":
      return <ProviderSetupScreen onDone={() => void resolve()} />;
    case "login":
      return <LoginScreen onDone={() => void resolve()} />;
    default:
      return (
        <MessageTextContext.Provider value={words}>
        <AppLayout current={screen.kind} onGo={go} onLogout={toLogin}>
          {screen.kind === "chat" && <ChatScreen initialMode={screen.mode} onUnprocessed={() => go("unprocessed")}
            onProviders={() => setScreen({ kind: "settings", group: "ai" })} />}
          {screen.kind === "dashboard" && <DashboardScreen onReview={() => go("review")} onUnprocessed={() => go("unprocessed")} />}
          {screen.kind === "catalog" && <CatalogScreen />}
          {screen.kind === "settings" && <SettingsScreen initialGroup={screen.group} onBack={() => go("chat")} onLoggedOut={toLogin} />}
          {screen.kind === "review" && <ReviewQueueScreen onBack={() => go("chat")} />}
          {screen.kind === "unprocessed" && <UnprocessedScreen onBack={() => go("chat")} />}
        </AppLayout>
        </MessageTextContext.Provider>
      );
  }
}
