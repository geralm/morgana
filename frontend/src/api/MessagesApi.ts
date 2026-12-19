import type { AcceptedMessage, ApiResult, ChatMessage, ConversationView, Rating, RatingReason } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/messages` (api.md): text and/or files (FR-CAP-1), optionally answering an open card in words (FR-REV-4). */
export class MessagesApi {
  constructor(private readonly client: ApiClient) {}

  send(text: string, files: File[] = [], reviewItemId?: string): Promise<ApiResult<AcceptedMessage>> {
    const form = new FormData();
    form.append("text", text);
    for (const file of files) {
      form.append("files", file, file.name);
    }
    if (reviewItemId !== undefined) {
      form.append("review_item_id", reviewItemId);
    }
    return this.client.postForm("/messages", form);
  }

  /** DL-175: the current conversation, for its title. */
  conversation(): Promise<ApiResult<ConversationView>> {
    return this.client.get("/conversations/current");
  }

  /** DL-184: the owner renames the current conversation. */
  rename(title: string): Promise<ApiResult<ConversationView>> {
    return this.client.put("/conversations/current/title", { title });
  }

  /** DL-178: 👍/👎 on a reply; null clears it. */
  rate(messageId: string, rating: Rating | null, reason: RatingReason | null = null): Promise<ApiResult<unknown>> {
    return this.client.put(`/messages/${encodeURIComponent(messageId)}/rating`, { rating, reason });
  }

  page(limit = 30, before?: string): Promise<ApiResult<{ messages: ChatMessage[] }>> {
    const query = new URLSearchParams({ limit: String(limit) });
    if (before !== undefined) {
      query.set("before", before);
    }
    return this.client.get(`/messages?${query.toString()}`);
  }
}
