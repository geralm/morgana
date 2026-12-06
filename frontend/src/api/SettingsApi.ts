import type { ApiResult, Mode, PurgePreview, RestorePreview, SettingsChange, SettingsView, UsageSummary } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/settings` (api.md, FR-SET-2, FR-SET-3). */
export class SettingsApi {
  constructor(private readonly client: ApiClient) {}

  get(): Promise<ApiResult<SettingsView>> {
    return this.client.get("/settings");
  }

  update(change: SettingsChange): Promise<ApiResult<SettingsView>> {
    return this.client.patch("/settings", change);
  }

  setMode(mode: Mode): Promise<ApiResult<SettingsView>> {
    return this.update({ mode });
  }

  /** DL-157: restore a backup over the current data: the backup is checked and summarised first. */
  prepareRestore(file: File): Promise<ApiResult<RestorePreview>> {
    const form = new FormData();
    form.append("file", file);
    return this.client.postForm("/restore/prepare", form);
  }

  confirmRestore(id: string, confirm: string): Promise<ApiResult<{ restored: boolean }>> {
    return this.client.post(`/restore/${encodeURIComponent(id)}/confirm`, { confirm });
  }

  /** DL-152: the account purge (operations.md §7): a summary first, then the only route that deletes. */
  preparePurge(): Promise<ApiResult<PurgePreview>> {
    return this.client.post("/purge/prepare", { scope: "account" });
  }

  confirmPurge(id: string, confirm: string): Promise<ApiResult<{ deleted: boolean }>> {
    return this.client.post(`/purge/${encodeURIComponent(id)}/confirm`, { confirm });
  }

  usage(month: string): Promise<ApiResult<UsageSummary>> {
    return this.client.get(`/settings/usage?month=${encodeURIComponent(month)}`);
  }
}
