import type { ApiResult } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/feedback` (DL-175): whether feedback is on here, and sending the owner's stars and words to the team, with
 * the anonymous usage details only when the owner ticks the box (DL-178). */
export class FeedbackApi {
  constructor(private readonly client: ApiClient) {}

  status(): Promise<ApiResult<{ available: boolean }>> {
    return this.client.get("/feedback");
  }

  send(body: { rating: number; text: string; version: string; language: string; include_diagnostics: boolean },
  ): Promise<ApiResult<{ sent: boolean }>> {
    return this.client.post("/feedback", body);
  }

  /** DL-178: the anonymous usage details a send would add now, shown before sending. */
  diagnostics(version: string, language: string): Promise<ApiResult<{ diagnostics: Record<string, unknown> }>> {
    const query = new URLSearchParams({ version, language });
    return this.client.get(`/feedback/diagnostics?${query.toString()}`);
  }
}
