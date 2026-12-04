import type { ApiResult, Mode, SettingsChange, SettingsView, UsageSummary } from "../types/api";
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

  usage(month: string): Promise<ApiResult<UsageSummary>> {
    return this.client.get(`/settings/usage?month=${encodeURIComponent(month)}`);
  }
}
