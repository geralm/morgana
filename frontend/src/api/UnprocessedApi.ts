import type { ApiResult, UnprocessedItem } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/unprocessed` (api.md, DL-92, DL-93): what could not be processed, and retry, enter by hand or dismiss. */
export class UnprocessedApi {
  constructor(private readonly client: ApiClient) {}

  list(status: "open" | "all" = "open"): Promise<ApiResult<{ items: UnprocessedItem[]; open_count: number }>> {
    return this.client.get(`/unprocessed?status=${status}`);
  }

  /** The stored original is sent again in the chat; the reply arrives there (202). */
  retry(id: string): Promise<ApiResult<{ message_id: string; reply_id: string }>> {
    return this.client.post(`/unprocessed/${encodeURIComponent(id)}/retry`);
  }

  dismiss(id: string): Promise<ApiResult<{ item: UnprocessedItem }>> {
    return this.client.post(`/unprocessed/${encodeURIComponent(id)}/dismiss`);
  }

  resolve(id: string): Promise<ApiResult<{ item: UnprocessedItem }>> {
    return this.client.post(`/unprocessed/${encodeURIComponent(id)}/resolve`);
  }
}
