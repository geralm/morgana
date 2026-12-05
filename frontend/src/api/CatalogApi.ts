import type { ApiResult, CatalogEntry } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/categories` (api.md, FR-CLS-1). Every change goes through the operations layer on the server. */
export class CatalogApi {
  constructor(private readonly client: ApiClient) {}

  list(): Promise<ApiResult<{ categories: CatalogEntry[] }>> {
    return this.client.get("/categories");
  }

  create(name: string, kind: CatalogEntry["kind"], parentId: string | null): Promise<ApiResult<unknown>> {
    return this.client.post("/categories", { name, kind, parent_id: parentId });
  }

  rename(id: string, name: string): Promise<ApiResult<unknown>> {
    return this.client.patch(`/categories/${encodeURIComponent(id)}`, { name });
  }

  setActive(id: string, active: boolean): Promise<ApiResult<unknown>> {
    return this.client.patch(`/categories/${encodeURIComponent(id)}`, { active });
  }
}
