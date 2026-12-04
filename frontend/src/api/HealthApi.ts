export interface HealthStatus {
  status: string;
}

/** Client for the health endpoint (`GET /api/health`, DL-5). */
export class HealthApi {
  async get(): Promise<HealthStatus> {
    const response = await fetch("/api/health", { headers: { Accept: "application/json" } });
    if (!response.ok) {
      throw new Error(`Health check failed with HTTP ${response.status}`);
    }
    return (await response.json()) as HealthStatus;
  }
}
