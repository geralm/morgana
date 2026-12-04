import type { AcceptedMessage, ApiResult, ChatMessage } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/messages` (api.md): text only in Epic 2. */
export class MessagesApi {
  constructor(private readonly client: ApiClient) {}

  send(text: string): Promise<ApiResult<AcceptedMessage>> {
    const form = new FormData();
    form.append("text", text);
    return this.client.postForm("/messages", form);
  }

  page(limit = 30, before?: string): Promise<ApiResult<{ messages: ChatMessage[] }>> {
    const query = new URLSearchParams({ limit: String(limit) });
    if (before !== undefined) {
      query.set("before", before);
    }
    return this.client.get(`/messages?${query.toString()}`);
  }
}
