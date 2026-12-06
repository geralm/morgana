import type { CatalogEntry } from "../types/api";

/** "Food › Groceries": names as they are now (FR-CLS-1), and the active categories a record may get (INV-7). */
export class CategoryLabels {
  private readonly byId: Map<string, CatalogEntry>;

  constructor(entries: CatalogEntry[]) {
    this.byId = new Map(entries.map((e) => [e.id, e]));
  }

  label(id: string | null | undefined): string {
    const entry = id ? this.byId.get(id) : undefined;
    if (!entry) return "";
    const parent = entry.parent_id ? this.byId.get(entry.parent_id) : undefined;
    return parent ? `${parent.name} › ${entry.name}` : entry.name;
  }

  /** Active categories (not tags) whose parent is active too, sorted by label. */
  assignable(): { id: string; label: string }[] {
    return [...this.byId.values()]
      .filter((e) => e.kind === "category" && e.active && (!e.parent_id || this.byId.get(e.parent_id)?.active))
      .map((e) => ({ id: e.id, label: this.label(e.id) }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }
}
