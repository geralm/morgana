import type { ApiResult, Mode, SettingsView } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/settings` (api.md, FR-SET-2). */
export class SettingsApi {
  constructor(private readonly client: ApiClient) {}

  get(): Promise<ApiResult<SettingsView>> {
    return this.client.get("/settings");
  }

  setMode(mode: Mode): Promise<ApiResult<SettingsView>> {
    return this.client.patch("/settings", { mode });
  }
}
