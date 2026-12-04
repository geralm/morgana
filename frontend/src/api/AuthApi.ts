import type { ApiResult, SessionView } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/auth/*` (api.md, AD-17). */
export class AuthApi {
  constructor(private readonly client: ApiClient) {}

  login(password: string): Promise<ApiResult<unknown>> {
    return this.client.post("/auth/login", { password });
  }

  logout(): Promise<ApiResult<unknown>> {
    return this.client.post("/auth/logout");
  }

  sessions(): Promise<ApiResult<SessionView[]>> {
    return this.client.get("/auth/sessions");
  }

  revoke(id: string): Promise<ApiResult<unknown>> {
    return this.client.delete(`/auth/sessions/${encodeURIComponent(id)}`);
  }
}
