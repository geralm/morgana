import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, ApiResult } from "../../types/api";
import type { EquivalenceGroupView } from "../../types/dashboard";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";
import { Field } from "../Field";

/** FR-CLS-9, DL-122: product texts the owner treats as one product for price comparisons. Add, rename, change the
 * texts, delete; none of it changes a record. */
export function EquivalencesSection() {
  const i18n = useI18n();
  const services = useServices();
  const [groups, setGroups] = useState<EquivalenceGroupView[] | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", texts: "" });
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const found = await services.accounts.groups();
    if (found.ok) setGroups(found.data.groups);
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
      setDeleting(null);
      await load();
    }
  }

  function start(group: EquivalenceGroupView | null) {
    setEditing(group?.id ?? "new");
    setForm({ name: group?.name ?? "", texts: group?.item_texts.join("\n") ?? "" });
    setError(null);
  }

  function submit(event: FormEvent, group: EquivalenceGroupView | null) {
    event.preventDefault();
    const texts = form.texts.split("\n").map((t) => t.trim()).filter(Boolean);
    if (!group) {
      void run(services.accounts.createGroup(form.name, texts));
      return;
    }
    const change: { name?: string; item_texts?: string[] } = {};
    if (form.name !== group.name) change.name = form.name;
    if (texts.join("\n") !== group.item_texts.join("\n")) change.item_texts = texts;
    void run(services.accounts.updateGroup(group.id, change));
  }

  const editor = (group: EquivalenceGroupView | null) => (
    <form onSubmit={(e) => submit(e, group)}>
      <Field label={i18n.t("groups.name")}><input required maxLength={100} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
      <Field label={i18n.t("groups.texts")} hint={i18n.t("groups.textsHint")}>
        <textarea rows={4} required value={form.texts} onChange={(e) => setForm({ ...form, texts: e.target.value })} />
      </Field>
      <div className="row">
        <button type="submit" className="primary">{i18n.t("movements.save")}</button>
        <button type="button" className="link" onClick={() => setEditing(null)}>{i18n.t("report.cancel")}</button>
      </div>
    </form>
  );

  return (
    <section className="card">
      <h2>{i18n.t("groups.title")}</h2>
      <p className="muted">{i18n.t("groups.hint")}</p>
      <ErrorText error={error} />
      {groups?.length === 0 && editing !== "new" && <p className="muted">{i18n.t("groups.none")}</p>}
      <ul className="list">
        {groups?.map((g) => (
          <li key={g.id}>
            {editing === g.id ? editor(g) : (
              <>
                <div className="row between wrap">
                  <strong>{g.name}</strong>
                  <span className="row">
                    <button type="button" className="link" onClick={() => start(g)}>{i18n.t("accounts.edit")}</button>
                    {deleting !== g.id && <button type="button" className="danger-link" onClick={() => setDeleting(g.id)}>{i18n.t("movements.delete")}</button>}
                  </span>
                </div>
                <small className="muted">{g.item_texts.join(" · ")}</small>
                {deleting === g.id && (
                  <p className="warning">{i18n.t("groups.deleteAsk")}{" "}
                    <button type="button" className="primary" onClick={() => void run(services.accounts.removeGroup(g.id))}>{i18n.t("movements.delete")}</button>{" "}
                    <button type="button" className="link" onClick={() => setDeleting(null)}>{i18n.t("report.cancel")}</button>
                  </p>
                )}
              </>
            )}
          </li>
        ))}
      </ul>
      {editing === "new" ? editor(null) : <button type="button" onClick={() => start(null)}>{i18n.t("groups.add")}</button>}
    </section>
  );
}
