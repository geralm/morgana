import { useEffect, useMemo, useState } from "react";
import { DateFormatter } from "../../shared/DateFormatter";
import { MoneyFormatter } from "../../shared/MoneyFormatter";
import { useI18n } from "../../shared/i18n/I18n";
import type { SettingsView, UsageSummary } from "../../types/api";
import { useServices } from "../AppServices";

/** Calls, tokens and estimated cost per capability and month (AD-21, DL-39). Figures come from the server. */
export function UsageSection({ settings }: { settings: SettingsView }) {
  const i18n = useI18n();
  const services = useServices();
  const dates = useMemo(() => new DateFormatter(i18n.language, settings.timezone), [i18n, settings.timezone]);
  const money = useMemo(() => new MoneyFormatter(i18n.language), [i18n]);
  const [month, setMonth] = useState(dates.currentMonth());
  const [usage, setUsage] = useState<UsageSummary | null>(null);

  useEffect(() => {
    void services.settings.usage(month).then((result) => result.ok && setUsage(result.data));
  }, [services, month]);

  const rows = usage?.capabilities.filter((c) => c.calls > 0) ?? [];
  return (
    <section className="card">
      <h2>{i18n.t("settings.usage")}</h2>
      <label className="inline">
        {i18n.t("settings.usageMonth")}
        <input type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
      </label>
      {rows.length === 0 ? (
        <p className="muted">{i18n.t("settings.usageEmpty")}</p>
      ) : (
        <table className="usage">
          <thead>
            <tr>
              <th>{i18n.t("settings.usageCapability")}</th>
              <th>{i18n.t("settings.usageCalls")}</th>
              <th>{i18n.t("settings.usageTokens")}</th>
              <th>{i18n.t("settings.usageCost")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.capability}>
                <td>{i18n.t(`capability.${row.capability}`)}</td>
                <td>{row.calls}</td>
                <td>{row.tokens_in} / {row.tokens_out}</td>
                <td>
                  {row.cost_estimate_micros !== null && usage?.currency
                    ? money.fromMicros(row.cost_estimate_micros, usage.currency)
                    : i18n.t("settings.usageNoPrice")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
