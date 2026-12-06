import type { ApiResult } from "../types/api";
import type { ItemCheck, ItemFormBody, MovementDetail, MovementFilters, MovementFormBody, MovementRow, ProductFormBody, WriteResult } from "../types/dashboard";
import type { ApiClient } from "./ApiClient";

/** `/api/movements`, `/api/items`, `/api/links` (api.md): the dashboard's records and forms (FR-DSH-1, FR-DSH-2). */
export class MovementsApi {
  constructor(private readonly client: ApiClient) {}

  list(filters: MovementFilters, offset = 0): Promise<ApiResult<{ movements: MovementRow[]; next_offset: number | null }>> {
    const query = new URLSearchParams({ offset: String(offset) });
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined && value !== "" && value !== false) query.set(key, String(value));
    }
    return this.client.get(`/movements?${query.toString()}`);
  }

  get(id: string): Promise<ApiResult<{ movement: MovementDetail }>> {
    return this.client.get(`/movements/${encodeURIComponent(id)}`);
  }

  /** DL-149: a product bought, as one expense with that product line. */
  createProduct(body: ProductFormBody): Promise<ApiResult<WriteResult>> {
    return this.client.post("/movements/product", body);
  }

  create(body: MovementFormBody): Promise<ApiResult<WriteResult>> {
    return this.client.post("/movements", body);
  }

  update(id: string, body: MovementFormBody): Promise<ApiResult<WriteResult>> {
    return this.client.patch(`/movements/${encodeURIComponent(id)}`, body);
  }

  remove(id: string): Promise<ApiResult<WriteResult>> {
    return this.client.delete(`/movements/${encodeURIComponent(id)}`);
  }

  restore(id: string): Promise<ApiResult<WriteResult>> {
    return this.client.post(`/movements/${encodeURIComponent(id)}/restore`);
  }

  /** DL-154: what an edit of this product line would save, without saving. */
  checkItem(id: string, body: ItemFormBody): Promise<ApiResult<ItemCheck>> {
    return this.client.post(`/items/${encodeURIComponent(id)}/check`, body);
  }

  updateItem(id: string, body: ItemFormBody): Promise<ApiResult<WriteResult>> {
    return this.client.patch(`/items/${encodeURIComponent(id)}`, body);
  }

  link(kind: string, fromId: string, toId: string, confirmedOverLimit = false): Promise<ApiResult<WriteResult>> {
    return this.client.post("/links", { kind, from_movement_id: fromId, to_movement_id: toId,
                                        confirmed_over_limit: confirmedOverLimit });
  }

  unlink(linkId: string): Promise<ApiResult<WriteResult>> {
    return this.client.delete(`/links/${encodeURIComponent(linkId)}`);
  }
}
