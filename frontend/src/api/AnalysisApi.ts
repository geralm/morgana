import type { ApiResult } from "../types/api";
import type { QueryAnswer } from "../types/dashboard";
import type { ApiClient } from "./ApiClient";

type Params = Record<string, string | number | boolean | string[] | undefined>;

/** `/api/analysis/*` (api.md): the same query-engine functions the assistant's tools call, so the dashboard and the
 * chat show the same figure for the same question (FR-ANA-9). The browser never adds figures up (rule 2). */
export class AnalysisApi {
  constructor(private readonly client: ApiClient) {}

  spending(params: Params): Promise<ApiResult<QueryAnswer>> {
    return this.client.get(`/analysis/spending?${this.query(params)}`);
  }

  compare(params: Params): Promise<ApiResult<QueryAnswer>> {
    return this.client.get(`/analysis/compare?${this.query(params)}`);
  }

  rank(params: Params): Promise<ApiResult<QueryAnswer>> {
    return this.client.get(`/analysis/rank?${this.query(params)}`);
  }

  priceHistory(params: Params): Promise<ApiResult<QueryAnswer>> {
    return this.client.get(`/analysis/price-history?${this.query(params)}`);
  }

  /** DL-151: products whose price per unit paid changed between their last two purchases. */
  priceChanges(params: Params): Promise<ApiResult<QueryAnswer>> {
    return this.client.get(`/analysis/price-changes?${this.query(params)}`);
  }

  private query(params: Params): string {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (Array.isArray(value)) value.forEach((v) => query.append(key, v));
      else if (value !== undefined) query.set(key, String(value));
    }
    return query.toString();
  }
}
