import { useCallback, useEffect, useMemo, useState } from "react";
import type { Proposal } from "../../api/ReviewApi";
import { DateFormatter } from "../../shared/DateFormatter";
import { MoneyFormatter } from "../../shared/MoneyFormatter";
import { useI18n, type I18n } from "../../shared/i18n/I18n";
import type { MessageKey } from "../../shared/i18n/en";
import type { ApiError, SettingsView } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";

/** Settings → Debug: approve or reject agent proposals until review cards arrive in Epic 3 (DL-42). */
export function ProposalList({ settings, onDecided }: { settings: SettingsView; onDecided: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const describer = useMemo(() => new ProposalDescriber(i18n, settings), [i18n, settings]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    const result = await services.review.openProposals();
    if (result.ok) setProposals(result.data.proposals);
  }, [services]);

  useEffect(() => {
    void load();
    return services.events.on("review_count_changed", () => void load());
  }, [services, load]);

  async function decide(id: string, approve: boolean) {
    setBusy(id);
    setError(null);
    const result = approve ? await services.review.approve(id) : await services.review.reject(id);
    setBusy(null);
    if (!result.ok) setError(result.error);
    void load();
    onDecided(); // an approved account appears in the default-account list
  }

  return (
    <div>
      <h3>{i18n.t("proposals.title")}</h3>
      <p className="muted">{i18n.t("proposals.hint")}</p>
      {proposals.length === 0 && <p className="muted">{i18n.t("proposals.empty")}</p>}
      <ul className="list">
        {proposals.map((p) => (
          <li key={p.id}>
            {describer.lines(p).map((line, index) => (
              <div key={index}>{line}</div>
            ))}
            <div className="row">
              <button type="button" className="primary" disabled={busy === p.id} onClick={() => void decide(p.id, true)}>
                {i18n.t("proposals.approve")}
              </button>
              <button type="button" disabled={busy === p.id} onClick={() => void decide(p.id, false)}>
                {i18n.t("proposals.reject")}
              </button>
            </div>
          </li>
        ))}
      </ul>
      <ErrorText error={error} />
    </div>
  );
}

interface StoredMovement {
  type?: string;
  amount_minor?: number | null;
  date?: string | null;
  merchant?: string | null;
  note?: string | null;
}

/** Turns a stored command into short lines the owner can decide on. */
class ProposalDescriber {
  private readonly money: MoneyFormatter;
  private readonly dates: DateFormatter;

  constructor(
    private readonly i18n: I18n,
    private readonly settings: SettingsView,
  ) {
    this.money = new MoneyFormatter(i18n.language);
    this.dates = new DateFormatter(i18n.language, settings.timezone);
  }

  lines(proposal: Proposal): string[] {
    const op = proposal.operation;
    switch (op.command) {
      case "create_account":
        return [this.i18n.t("proposals.account", { name: String(op.account_name ?? "") })];
      case "create_category":
        return [this.i18n.t("proposals.category", { name: String(op.name ?? "") })];
      case "register_movements":
        return ((op.movements as StoredMovement[] | undefined) ?? []).map((m) => this.movement(m));
      default:
        return [this.i18n.t("proposals.other", { command: String(op.command ?? proposal.kind) })];
    }
  }

  private movement(m: StoredMovement): string {
    const currency = this.settings.home_currency ?? "";
    const typeKey = `type.${m.type ?? "expense"}` as MessageKey;
    const line = this.i18n.t("proposals.movement", {
      type: this.i18n.t(typeKey),
      amount: m.amount_minor == null ? this.i18n.t("proposals.amountMissing") : this.money.fromMinor(m.amount_minor, currency),
      date: m.date ? this.dates.date(m.date) : "—",
    });
    const extra = [m.merchant, m.note].filter(Boolean).join(" · ");
    return extra ? `${line} — ${extra}` : line;
  }
}
