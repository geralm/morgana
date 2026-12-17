import type { ApiResult, CurrentUser, SessionView } from "../types/api";
import type { ApiClient } from "./ApiClient";

/** `/api/auth/*` (api.md, AD-17) and `/api/me` (DL-173): login by email and password, sessions, the user's own
 * email, name and password. */
export class AuthApi {
  constructor(private readonly client: ApiClient) {}

  login(email: string, password: string): Promise<ApiResult<unknown>> {
    return this.client.post("/auth/login", { email, password });
  }

  me(): Promise<ApiResult<CurrentUser>> {
    return this.client.get("/me");
  }

  /** The email needs the current password; the display name does not. */
  updateMe(change: { email?: string; display_name?: string | null; current_password?: string }):
    Promise<ApiResult<CurrentUser>> {
    return this.client.patch("/me", change);
  }

  changePassword(current_password: string, new_password: string): Promise<ApiResult<{ other_sessions_ended: number }>> {
    return this.client.post("/me/password", { current_password, new_password });
  }

  /** DL-177: the user opened this version of the Terms of Use. */
  acceptTerms(version: string): Promise<ApiResult<CurrentUser>> {
    return this.client.post("/me/terms", { version });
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
