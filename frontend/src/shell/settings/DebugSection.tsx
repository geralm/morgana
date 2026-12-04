import { useMemo, useState } from "react";
import { DateFormatter } from "../../shared/DateFormatter";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, SettingsView } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";
import { ProposalList } from "./ProposalList";

/** Debug tracing switch with expiry (AD-21, DL-40) and the temporary proposal list (DL-42). */
export function DebugSection({ settings, onChanged, onReload }: {
  settings: SettingsView;
  onChanged: (s: SettingsView) => void;
  onReload: () => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const dates = useMemo(() => new DateFormatter(i18n.language, settings.timezone), [i18n, settings.timezone]);
  const [error, setError] = useState<ApiError | null>(null);
  const on = settings.debug_tracing_until !== null;

  async function toggle() {
    const result = await services.settings.update({ debug_tracing: !on });
    if (result.ok) onChanged(result.data);
    else setError(result.error);
  }

  return (
    <section className="card">
      <h2>{i18n.t("settings.debug")}</h2>
      <h3>{i18n.t("settings.tracing")}</h3>
      <p className="muted">{i18n.t("settings.tracingHint")}</p>
      <div className="row between">
        <span>
          {on && settings.debug_tracing_until
            ? i18n.t("settings.tracingOn", { until: dates.dateTime(settings.debug_tracing_until) })
            : i18n.t("settings.tracingOff")}
        </span>
        <button type="button" onClick={() => void toggle()}>
          {i18n.t(on ? "settings.tracingDisable" : "settings.tracingEnable")}
        </button>
      </div>
      <ErrorText error={error} />
      <ProposalList settings={settings} onDecided={onReload} />
    </section>
  );
}
