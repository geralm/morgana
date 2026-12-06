import type { ApiResult, Mode, ReviewCard } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `POST /api/plans/{id}/decide` (api.md, FR-MOD-2): run a plan in Automatic or Pilot. 409 `card_outdated` carries
 * the current card (OPS-4). Refining happens in words, as a chat message answering the plan (DL-110). */
export class PlansApi {
  constructor(private readonly client: ApiClient) {}

  run(card: ReviewCard, mode: "automatic" | "pilot"): Promise<ApiResult<{ cards: ReviewCard[]; mode: Mode }>> {
    return this.client.post(`/plans/${encodeURIComponent(card.id)}/decide`, { card_version: card.version, choice: mode });
  }
}
