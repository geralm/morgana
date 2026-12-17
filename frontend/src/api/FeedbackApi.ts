import type { ApiResult } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/feedback` (DL-175): whether feedback is on here, and sending the owner's stars and words to the team. */
export class FeedbackApi {
  constructor(private readonly client: ApiClient) {}

  status(): Promise<ApiResult<{ available: boolean }>> {
    return this.client.get("/feedback");
  }

  send(body: { rating: number; text: string; version: string; language: string }): Promise<ApiResult<{ sent: boolean }>> {
    return this.client.post("/feedback", body);
  }
}
