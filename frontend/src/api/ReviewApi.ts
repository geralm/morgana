import type { ApiResult } from "../types/api";
import type { ApiClient } from "./ApiClient";

export interface Proposal {
  id: string;
  kind: string;
  operation: Record<string, unknown>;
  message_id: string | null;
  created_at: string;
}

/** Settings → Debug proposal list (DL-42); replaced by review cards in Epic 3. */
export class ReviewApi {
  constructor(private readonly client: ApiClient) {}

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
