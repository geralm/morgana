import type { ApiResult } from "../types/api";
import type { AccountView, EquivalenceGroupView, WriteResult } from "../types/dashboard";
import type { ApiClient } from "./ApiClient";

/** `/api/accounts` and `/api/equivalences` (api.md, FR-SET-2, FR-CLS-9, DL-122). */
export class AccountsApi {
  constructor(private readonly client: ApiClient) {}

  list(): Promise<ApiResult<{ accounts: AccountView[] }>> {
    return this.client.get("/accounts");
  }

  create(name: string, kind: AccountView["kind"], identifier: string | null): Promise<ApiResult<WriteResult>> {
    return this.client.post("/accounts", { name, kind, identifier });
  }

  update(id: string, change: { name?: string; kind?: AccountView["kind"]; identifier?: string; active?: boolean }):
    Promise<ApiResult<WriteResult>> {
    return this.client.patch(`/accounts/${encodeURIComponent(id)}`, change);
  }

  groups(): Promise<ApiResult<{ groups: EquivalenceGroupView[] }>> {
    return this.client.get("/equivalences");
  }

  createGroup(name: string, itemTexts: string[]): Promise<ApiResult<WriteResult>> {
    return this.client.post("/equivalences", { name, item_texts: itemTexts });
  }

  updateGroup(id: string, change: { name?: string; item_texts?: string[] }): Promise<ApiResult<WriteResult>> {
    return this.client.patch(`/equivalences/${encodeURIComponent(id)}`, change);
  }

  removeGroup(id: string): Promise<ApiResult<WriteResult>> {
    return this.client.delete(`/equivalences/${encodeURIComponent(id)}`);
  }
}
