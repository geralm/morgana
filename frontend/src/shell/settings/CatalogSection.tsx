import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { TagColors } from "../../shared/TagColors";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, ApiResult, CatalogEntry } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";
import { Field } from "../Field";

const tagColors = new TagColors();

/** Categories and tags (FR-CLS-1, DL-79): add, rename, deactivate and reactivate. Records keep their
 * category whatever happens here; an inactive entry is no longer offered or assignable (INV-7). */
export function CatalogSection() {
  const i18n = useI18n();
  const services = useServices();
  const [entries, setEntries] = useState<CatalogEntry[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    const result = await services.catalog.list();
    if (result.ok) setEntries(result.data.categories);
    else setError(result.error);
  }, [services]);

  useEffect(() => {
    void load();
  }, [load]);

  const run = useCallback(async (call: Promise<ApiResult<unknown>>): Promise<boolean> => {
    const result = await call;
    setError(result.ok ? null : result.error);
    if (result.ok) await load();
    return result.ok;
  }, [load]);

  const tops = useMemo(() => (entries ?? []).filter((e) => e.kind === "category" && e.parent_id === null), [entries]);
  const tags = useMemo(() => (entries ?? []).filter((e) => e.kind === "tag"), [entries]);
  const childrenOf = (id: string) => (entries ?? []).filter((e) => e.parent_id === id);

  return (
    <section className="card">
      <h2>{i18n.t("settings.catalog")}</h2>
      <p className="muted">{i18n.t("settings.catalogHint")}</p>
      <ErrorText error={error} />
      {entries === null ? (
        <p className="muted">{i18n.t("app.loading")}</p>
      ) : (
        <>
          <h3>{i18n.t("settings.catalogCategories")}</h3>
          <ul className="list catalog">
            {tops.map((top) => (
              <li key={top.id}>
                <CatalogRow entry={top} run={run} />
                {childrenOf(top.id).length > 0 && (
                  <ul className="catalog-children">
                    {childrenOf(top.id).map((child) => (
                      <li key={child.id}>
                        <CatalogRow entry={child} run={run} />
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
          <AddForm kind="category" parents={tops.filter((t) => t.active)} run={run} />
          <h3>{i18n.t("settings.catalogTags")}</h3>
          <ul className="list catalog">
            {tags.map((tag) => (
              <li key={tag.id}>
                <CatalogRow entry={tag} run={run} />
              </li>
            ))}
          </ul>
          <AddForm kind="tag" parents={[]} run={run} />
        </>
      )}
    </section>
  );
}

type Run = (call: Promise<ApiResult<unknown>>) => Promise<boolean>;

function CatalogRow({ entry, run }: { entry: CatalogEntry; run: Run }) {
  const i18n = useI18n();
  const services = useServices();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(entry.name);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (await run(services.catalog.rename(entry.id, name.trim()))) setEditing(false);
  }

  if (editing) {
    return (
      <form className="row" onSubmit={(e) => void save(e)}>
        <input aria-label={i18n.t("settings.catalogNameOf", { name: entry.name })} value={name}
          onChange={(e) => setName(e.target.value)} maxLength={80} required autoFocus />
        <button type="submit" className="primary">{i18n.t("settings.catalogSaveName")}</button>
        <button type="button" className="link" onClick={() => { setName(entry.name); setEditing(false); }}>
          {i18n.t("settings.catalogCancel")}
        </button>
      </form>
    );
  }
  return (
    <div className={`row between${entry.active ? "" : " muted"}`}>
      <span>
        {entry.kind === "tag" && <span className="tag-dot catalog-tag-dot" style={{ background: tagColors.variable(entry.color_slot) }}
          aria-hidden="true" />}
        {entry.name}
        {!entry.active && <> · {i18n.t("settings.catalogInactive")}</>}
      </span>
      <span className="row">
        {entry.active && (
          <button type="button" className="link" onClick={() => setEditing(true)}>{i18n.t("settings.catalogRename")}</button>
        )}
        <button type="button" className="link" onClick={() => void run(services.catalog.setActive(entry.id, !entry.active))}>
          {i18n.t(entry.active ? "settings.catalogDeactivate" : "settings.catalogReactivate")}
        </button>
      </span>
    </div>
  );
}

function AddForm({ kind, parents, run }: { kind: CatalogEntry["kind"]; parents: CatalogEntry[]; run: Run }) {
  const i18n = useI18n();
  const services = useServices();
  const [name, setName] = useState("");
  const [parent, setParent] = useState("");

  async function add(event: FormEvent) {
    event.preventDefault();
    if (await run(services.catalog.create(name.trim(), kind, parent || null))) setName("");
  }

  return (
    <form className="form catalog-add" onSubmit={(e) => void add(e)}>
      <Field label={i18n.t("settings.catalogNewName")}>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required />
      </Field>
      {kind === "category" && (
        <Field label={i18n.t("settings.catalogNewParent")}>
          <select value={parent} onChange={(e) => setParent(e.target.value)}>
            <option value="">{i18n.t("settings.catalogTopLevel")}</option>
            {parents.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </Field>
      )}
      <button type="submit">{i18n.t(kind === "tag" ? "settings.catalogAddTag" : "settings.catalogAddCategory")}</button>
    </form>
  );
}
