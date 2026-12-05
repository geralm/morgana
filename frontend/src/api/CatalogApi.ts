import type { ApiResult, CatalogEntry, HintEntry } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/categories` (FR-CLS-1) and `/api/hints` (FR-CLS-6) (api.md). Every change goes through the
 * operations layer on the server. The catalog is read once and kept until something here changes it. */
export class CatalogApi {
  private cached: Promise<ApiResult<{ categories: CatalogEntry[] }>> | null = null;

  constructor(private readonly client: ApiClient) {}

  list(): Promise<ApiResult<{ categories: CatalogEntry[] }>> {
    this.cached = this.client.get<{ categories: CatalogEntry[] }>("/categories");
    return this.cached;
  }

  /** The last list read, for pickers shown many times (classification batches). */
  listCached(): Promise<ApiResult<{ categories: CatalogEntry[] }>> {
    return this.cached ?? this.list();
  }

  create(name: string, kind: CatalogEntry["kind"], parentId: string | null): Promise<ApiResult<unknown>> {
    this.cached = null;
    return this.client.post("/categories", { name, kind, parent_id: parentId });
  }

  rename(id: string, name: string): Promise<ApiResult<unknown>> {
    this.cached = null;
    return this.client.patch(`/categories/${encodeURIComponent(id)}`, { name });
  }

  setActive(id: string, active: boolean): Promise<ApiResult<unknown>> {
    this.cached = null;
    return this.client.patch(`/categories/${encodeURIComponent(id)}`, { active });
  }

  hints(): Promise<ApiResult<{ hints: HintEntry[] }>> {
    return this.client.get("/hints");
  }

  changeHint(id: string, categoryId: string): Promise<ApiResult<unknown>> {
    return this.client.patch(`/hints/${encodeURIComponent(id)}`, { category_id: categoryId });
  }

  deleteHint(id: string): Promise<ApiResult<unknown>> {
    return this.client.delete(`/hints/${encodeURIComponent(id)}`);
  }
}
