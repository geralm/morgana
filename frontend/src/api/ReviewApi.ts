import type { ApiResult, CardSource, ChatMessage, ReviewCard, ReviewDecision } from "../types/api";
import type { ApiClient } from "./ApiClient";

export interface Proposal {
  id: string;
  kind: string;
  operation: Record<string, unknown>;
  message_id: string | null;
  created_at: string;
}

/** `/api/review-items` (api.md §2): one queue for chat and dashboard (FR-REV-1). */
export class ReviewApi {
  constructor(private readonly client: ApiClient) {}

  list(status: "open" | "resolved" | "dismissed" | "all" = "open"): Promise<ApiResult<{ cards: ReviewCard[] }>> {
    return this.client.get(`/review-items?status=${status}`);
  }

  /** 409 `card_outdated` carries the current card in `error.details.card` (OPS-4). */
  resolve(card: ReviewCard, optionId: string, source: CardSource): Promise<ApiResult<ReviewDecision>> {
    return this.client.post(`/review-items/${encodeURIComponent(card.id)}/resolve?source=${source}`,
      { card_version: card.version, option_id: optionId });
  }

  dismiss(card: ReviewCard, source: CardSource): Promise<ApiResult<ReviewDecision>> {
    return this.client.post(`/review-items/${encodeURIComponent(card.id)}/dismiss?source=${source}`);
  }

  resolveBatch(choices: { card: ReviewCard; optionId: string }[], source: CardSource): Promise<ApiResult<ReviewDecision>> {
    return this.client.post(`/review-items/resolve-batch?source=${source}`,
      choices.map(({ card, optionId }) => ({ id: card.id, card_version: card.version, option_id: optionId })));
  }

  /** When the chat opens (DL-50): the reminder message, or null. */
  remind(): Promise<ApiResult<{ message: ChatMessage | null }>> {
    return this.client.post("/review-items/remind");
  }

  /** Settings → Debug list (DL-42); removed in Epic 3 step 9. */
  openProposals(): Promise<ApiResult<{ proposals: Proposal[] }>> {
    return this.client.get("/debug/proposals");
  }

  approve(id: string): Promise<ApiResult<unknown>> {
    return this.client.post(`/debug/proposals/${encodeURIComponent(id)}/approve`);
  }

  reject(id: string): Promise<ApiResult<unknown>> {
    return this.client.post(`/debug/proposals/${encodeURIComponent(id)}/reject`);
  }
}
