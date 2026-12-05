import { useCallback, useEffect, useState } from "react";
import { ChatScreen } from "../chat/ChatScreen";
import { ReviewQueueScreen } from "../review/ReviewQueueScreen";
import { UnprocessedScreen } from "../unprocessed/UnprocessedScreen";
import { useI18n } from "../shared/i18n/I18n";
import type { Mode } from "../types/api";
import { useServices } from "./AppServices";
import { LoginScreen } from "./LoginScreen";
import { ProviderSetupScreen } from "./ProviderSetupScreen";
import { SetupScreen } from "./SetupScreen";
import { SettingsScreen } from "./settings/SettingsScreen";

type Screen =
  | { kind: "loading" }
  | { kind: "unreachable" }
  | { kind: "setup" }
  | { kind: "provider" }
  | { kind: "login" }
  | { kind: "chat"; mode: Mode }
  | { kind: "settings" }
  | { kind: "review" }
  | { kind: "unprocessed" };

const RETRY_MS = 3000;

/** Which screen to show (frontend.md §3): setup before the owner exists, login without a session,
 * otherwise the chat. Any 401 returns to login; the event stream runs only while logged in. */
export function AppShell() {
  const i18n = useI18n();
  const services = useServices();
  const [screen, setScreen] = useState<Screen>({ kind: "loading" });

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
    || screen.kind === "unprocessed";
  useEffect(() => {
    if (!loggedIn) {
      return undefined;
    }
    services.events.open();
    return () => services.events.close();
  }, [loggedIn, services]);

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
    case "chat":
      return (
        <ChatScreen initialMode={screen.mode} onLogout={() => setScreen({ kind: "login" })}
          onSettings={() => setScreen({ kind: "settings" })} onReview={() => setScreen({ kind: "review" })}
          onUnprocessed={() => setScreen({ kind: "unprocessed" })} />
      );
    case "settings":
      return <SettingsScreen onBack={() => void resolve()} onLoggedOut={() => setScreen({ kind: "login" })} />;
    case "review":
      return <ReviewQueueScreen onBack={() => void resolve()} />;
    case "unprocessed":
      return <UnprocessedScreen onBack={() => void resolve()} />;
  }
}
