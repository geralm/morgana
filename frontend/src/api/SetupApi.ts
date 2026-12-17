import type { ApiResult, CapabilityBody, Capability, CapabilityView, ModelOption, OwnerSetupBody, ProviderKind, SetupStatus } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/setup/*` (api.md, A22). */
export class SetupApi {
  constructor(private readonly client: ApiClient) {}

  status(): Promise<ApiResult<SetupStatus>> {
    return this.client.get("/setup/status");
  }

  /** DL-180: the currency codes account creation accepts, for the selector; open before the owner exists. */
  currencies(): Promise<ApiResult<{ currencies: string[] }>> {
    return this.client.get("/setup/currencies");
  }

  createOwner(body: OwnerSetupBody): Promise<ApiResult<SetupStatus>> {
    return this.client.post("/setup/owner", body);
  }

  /** DL-157: first setup from a backup, with a new email and password (DL-173); logs that user in. */
  restore(file: File, email: string, password: string, termsVersion: string): Promise<ApiResult<SetupStatus>> {
    const form = new FormData();
    form.append("file", file);
    form.append("email", email);
    form.append("password", password);
    form.append("terms_version", termsVersion);   // DL-177
    return this.client.postForm("/setup/restore", form);
  }

  /** The models the provider lists for the key just typed, or the saved one (DL-143). */
  models(body: { capability: Capability; provider: ProviderKind; api_key: string | null; endpoint: string | null }):
    Promise<ApiResult<{ models: ModelOption[] }>> {
    return this.client.post("/setup/capabilities/models", body);
  }

  configure(capabilities: Partial<Record<Capability, CapabilityBody | null>>): Promise<ApiResult<CapabilityView[]>> {
    return this.client.put("/setup/capabilities", capabilities);
  }
}
