import type { AgentDecision, ApiResult, CardSource, ChatMessage, ReviewCard, ReviewDecision, UndoSummary } from "../types/api";
import type { ApiClient } from "./ApiClient";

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

  /** DL-101: the owner picks another option on a card the assistant decided; the decision is undone and the new
   * option applied as one group. 409 `undo_conflicts` asks to confirm overwriting later changes. */
  revise(card: { id: string; version: number }, optionId: string, source: CardSource,
         confirmOverwrite = false): Promise<ApiResult<ReviewDecision>> {
    return this.client.post(`/review-items/${encodeURIComponent(card.id)}/revise?source=${source}`,
      { card_version: card.version, option_id: optionId, confirm_overwrite: confirmOverwrite });
  }

  /** DL-106: what the assistant decided on its own, still standing (an undone or reviewed one is not listed).
   * Several reports opening together share one request. */
  agentDecisions(): Promise<ApiResult<{ decisions: AgentDecision[] }>> {
    this.decisions ??= this.client.get<{ decisions: AgentDecision[] }>("/agent-decisions")
      .finally(() => { this.decisions = null; });
    return this.decisions;
  }

  /** `POST /api/undo/groups/{id}` (api.md): `preview` writes nothing; after 409 `undo_conflicts`, `confirm`. */
  undoGroup(groupId: string, options: { preview?: boolean; confirm?: boolean },
            source: CardSource): Promise<ApiResult<{ status: string; summary: UndoSummary }>> {
    return this.client.post(`/undo/groups/${encodeURIComponent(groupId)}?preview=${options.preview ? "true" : "false"}`
      + `&confirm=${options.confirm ? "true" : "false"}&source=${source}`);
  }

  private decisions: Promise<ApiResult<{ decisions: AgentDecision[] }>> | null = null;

  /** When the chat opens (DL-50): the reminder message, or null. */
  remind(): Promise<ApiResult<{ message: ChatMessage | null }>> {
    return this.client.post("/review-items/remind");
  }
}
