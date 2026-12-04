import type { ApiError, ApiResult } from "../types/api";

/** Thin fetch wrapper (frontend.md §1): same-origin `/api`, cookies included, errors as values (api.md §1). */
export class ApiClient {
  private unauthorizedListener: (() => void) | null = null;

  /** Called on any 401, so the shell can show the login screen. */
  onUnauthorized(listener: () => void): void {
    this.unauthorizedListener = listener;
  }

  get<T>(path: string): Promise<ApiResult<T>> {
    return this.send<T>("GET", path);
  }

  post<T>(path: string, body?: unknown): Promise<ApiResult<T>> {
    return this.send<T>("POST", path, body);
  }

  put<T>(path: string, body: unknown): Promise<ApiResult<T>> {
    return this.send<T>("PUT", path, body);
  }

  patch<T>(path: string, body: unknown): Promise<ApiResult<T>> {
    return this.send<T>("PATCH", path, body);
  }

  delete<T>(path: string): Promise<ApiResult<T>> {
    return this.send<T>("DELETE", path);
  }

  postForm<T>(path: string, form: FormData): Promise<ApiResult<T>> {
    return this.send<T>("POST", path, form);
  }

  private async send<T>(method: string, path: string, body?: unknown): Promise<ApiResult<T>> {
    const init: RequestInit = { method, credentials: "same-origin", headers: { Accept: "application/json" } };
    if (body instanceof FormData) {
      init.body = body;
    } else if (body !== undefined) {
      init.body = JSON.stringify(body);
      init.headers = { ...init.headers, "Content-Type": "application/json" };
    }
    let response: Response;
    try {
      response = await fetch(`/api${path}`, init);
    } catch {
      return { ok: false, status: 0, error: { code: "network", message: "", details: {} } };
    }
    const payload: unknown = response.status === 204 ? null : await response.json().catch(() => null);
    if (response.ok) {
      return { ok: true, data: payload as T };
    }
    if (response.status === 401 && this.unauthorizedListener !== null) {
      this.unauthorizedListener();
    }
    const error = (payload as { error?: ApiError } | null)?.error;
    return {
      ok: false,
      status: response.status,
      error: error ?? { code: "unexpected", message: "", details: {} },
    };
  }
}
