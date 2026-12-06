import type { ApiResult } from "../types/api";
import type { HistoryEntry, WriteResult } from "../types/dashboard";
import type { ApiClient } from "./ApiClient";

/** `/api/history` and `/api/undo/records` (api.md, FR-EDT-3, FR-EDT-4). Undoing a group is in `ReviewApi.undoGroup`. */
export class HistoryApi {
  constructor(private readonly client: ApiClient) {}

  ofRecord(recordId: string): Promise<ApiResult<{ entries: HistoryEntry[] }>> {
    return this.client.get(`/history?record_id=${encodeURIComponent(recordId)}`);
  }

  ofGroup(groupId: string): Promise<ApiResult<{ entries: HistoryEntry[] }>> {
    return this.client.get(`/history?group_id=${encodeURIComponent(groupId)}`);
  }

  /** `preview` writes nothing and lists what would change. */
  revert(recordType: string, recordId: string, toVersion: number, preview: boolean): Promise<ApiResult<WriteResult>> {
    return this.client.post(`/undo/records/${encodeURIComponent(recordId)}?record_type=${encodeURIComponent(recordType)}`
      + `&to_version=${toVersion}&preview=${preview ? "true" : "false"}`);
  }
}
