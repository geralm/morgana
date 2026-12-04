import { useCallback, useEffect, useMemo, useState } from "react";
import { DateFormatter } from "../../shared/DateFormatter";
import { useI18n } from "../../shared/i18n/I18n";
import type { SessionView, SettingsView } from "../../types/api";
import { useServices } from "../AppServices";

/** Active sessions with revoke (AD-17). Revoking this device logs out. */
export function SessionsSection({ settings, onLoggedOut }: { settings: SettingsView; onLoggedOut: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const dates = useMemo(() => new DateFormatter(i18n.language, settings.timezone), [i18n, settings.timezone]);
  const [sessions, setSessions] = useState<SessionView[]>([]);

  const load = useCallback(async () => {
    const result = await services.auth.sessions();
    if (result.ok) setSessions(result.data);
  }, [services]);

  useEffect(() => {
    void load();
  }, [load]);

  async function revoke(session: SessionView) {
    const result = await services.auth.revoke(session.id);
    if (session.current && result.ok) onLoggedOut();
    else void load();
  }

  return (
    <section className="card">
      <h2>{i18n.t("settings.sessions")}</h2>
      <ul className="list">
        {sessions.map((s) => (
          <li key={s.id} className="row between">
            <div>
              <strong>{s.current ? i18n.t("settings.sessionCurrent") : (s.user_agent ?? "—").slice(0, 60)}</strong>
              <br />
              <small className="muted">{i18n.t("settings.sessionLastSeen", { when: dates.dateTime(s.last_seen_at) })}</small>
            </div>
            <button type="button" onClick={() => void revoke(s)}>{i18n.t("settings.sessionRevoke")}</button>
          </li>
        ))}
      </ul>
    </section>
  );
}
