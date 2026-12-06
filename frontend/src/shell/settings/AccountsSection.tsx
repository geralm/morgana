import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, ApiResult } from "../../types/api";
import type { AccountView } from "../../types/dashboard";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";
import { Field } from "../Field";

const KINDS: AccountView["kind"][] = ["bank", "card", "cash", "other"];

/** FR-SET-2, DL-122: accounts with their kind and last 4 digits (INV-10: only the last 4 are ever sent or kept); add,
 * rename, change kind or digits, deactivate or reactivate. Accounts are never deleted; the default stays active. */
export function AccountsSection({ onChanged }: { onChanged: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [accounts, setAccounts] = useState<AccountView[] | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", kind: "card" as AccountView["kind"], identifier: "" });
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const found = await services.accounts.list();
    if (found.ok) setAccounts(found.data.accounts);
    else setError(found.error);
  }, [services]);
  useEffect(() => {
    void load();
  }, [load]);

  async function run(call: Promise<ApiResult<unknown>>) {
    const result = await call;
    setError(result.ok ? null : result.error);
    if (result.ok) {
      setEditing(null);
      await load();
      onChanged();
    }
  }

  function start(account: AccountView | null) {
    setEditing(account?.id ?? "new");
    setForm({ name: account?.name ?? "", kind: account?.kind ?? "card", identifier: account?.identifier?.slice(-4) ?? "" });
    setError(null);
  }

  function submit(event: FormEvent, account: AccountView | null) {
    event.preventDefault();
    if (!account) {
      void run(services.accounts.create(form.name, form.kind, form.identifier || null));
      return;
    }
    const change: { name?: string; kind?: AccountView["kind"]; identifier?: string } = {};
    if (form.name !== account.name) change.name = form.name;
    if (form.kind !== account.kind) change.kind = form.kind;
    if (form.identifier !== (account.identifier?.slice(-4) ?? "")) change.identifier = form.identifier;
    void run(services.accounts.update(account.id, change));
  }

  const editor = (account: AccountView | null) => (
    <form className="account-form" onSubmit={(e) => submit(e, account)}>
      <div className="filters">
        <Field label={i18n.t("accounts.name")}><input required maxLength={60} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label={i18n.t("accounts.kind")}>
          <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as AccountView["kind"] })}>
            {KINDS.map((k) => <option key={k} value={k}>{i18n.t(`accounts.kind.${k}`)}</option>)}
          </select>
        </Field>
        <Field label={i18n.t("accounts.last4")} hint={i18n.t("accounts.last4Hint")}>
          <input inputMode="numeric" pattern="[0-9]{4}" autoComplete="off" value={form.identifier}
            onChange={(e) => setForm({ ...form, identifier: e.target.value.replace(/\D/g, "").slice(-4) })} />
        </Field>
      </div>
      <div className="row">
        <button type="submit" className="primary">{i18n.t("movements.save")}</button>
        <button type="button" className="link" onClick={() => setEditing(null)}>{i18n.t("report.cancel")}</button>
      </div>
    </form>
  );

  return (
    <section className="card">
      <h2>{i18n.t("accounts.title")}</h2>
      <ErrorText error={error} />
      <ul className="list">
        {accounts?.map((a) => (
          <li key={a.id} className={a.active ? "" : "muted"}>
            {editing === a.id ? editor(a) : (
              <div className="row between wrap">
                <span>
                  <strong>{a.name}</strong> · {i18n.t(`accounts.kind.${a.kind}`)}
                  {a.identifier && <> · ••••{a.identifier.slice(-4)}</>}
                  {a.default && <> · {i18n.t("accounts.default")}</>}
                  {!a.active && <> · {i18n.t("accounts.inactive")}</>}
                </span>
                <span className="row">
                  {a.active && <button type="button" className="link" onClick={() => start(a)}>{i18n.t("accounts.edit")}</button>}
                  {!a.default && (
                    <button type="button" className="link" onClick={() => void run(services.accounts.update(a.id, { active: !a.active }))}>
                      {a.active ? i18n.t("accounts.deactivate") : i18n.t("accounts.reactivate")}
                    </button>
                  )}
                </span>
              </div>
            )}
          </li>
        ))}
      </ul>
      {editing === "new" ? editor(null) : <button type="button" onClick={() => start(null)}>{i18n.t("accounts.add")}</button>}
    </section>
  );
}
