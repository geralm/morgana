import type { ApiResult, CapabilityBody, Capability, CapabilityView, OwnerSetupBody, SetupStatus } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/setup/*` (api.md, A22). */
export class SetupApi {
  constructor(private readonly client: ApiClient) {}

  status(): Promise<ApiResult<SetupStatus>> {
    return this.client.get("/setup/status");
  }

  createOwner(body: OwnerSetupBody): Promise<ApiResult<SetupStatus>> {
    return this.client.post("/setup/owner", body);
  }

  configure(capabilities: Partial<Record<Capability, CapabilityBody | null>>): Promise<ApiResult<CapabilityView[]>> {
    return this.client.put("/setup/capabilities", capabilities);
  }
}
