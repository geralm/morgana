/** API types (api.md), kept in sync with the backend models. */

export type Mode = "planning" | "pilot" | "automatic";
export type Persistence = "csv" | "sqlite";
export type ProviderKind = "openai" | "anthropic" | "local";
export type Capability = "agent" | "vision" | "transcription" | "embeddings";

export interface ApiError {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export type ApiResult<T> = { ok: true; data: T } | { ok: false; status: number; error: ApiError };

export interface SetupStatus {
  owner_exists: boolean;
  capabilities_configured: Capability[];
  persistence: Persistence | null;
}

export interface OwnerSetupBody {
  password: string;
  persistence: Persistence;
  home_currency: string;
  timezone: string | null;
}

export interface CapabilityBody {
  provider: ProviderKind;
  model: string;
  endpoint?: string | null;
  api_key?: string | null;
  price_in_per_million?: string | null;
  price_out_per_million?: string | null;
}

export interface CapabilityView {
  capability: Capability;
  provider: ProviderKind;
  model: string;
  endpoint: string | null;
  api_key_masked: string | null;
  price_in_per_million: string | null;
  price_out_per_million: string | null;
}

export interface AccountOption {
  id: string;
  name: string;
  kind: string;
}

export interface SettingsView {
  mode: Mode;
  default_account_id: string | null;
  accounts: AccountOption[];
  home_currency: string | null;
  timezone: string | null;
  ocr_languages: string;
  persistence: Persistence;
  storage: string;
  debug_tracing_until: string | null;
  records_exist: boolean;
  capabilities: CapabilityView[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  document_ids: string[];
  cards: unknown[];   // review cards (Epic 3 step 8 types them)
  created_at: string;
}

export interface AcceptedMessage {
  message_id: string;
  reply_id: string;
}

/** SSE event payloads (api.md §3) used in this epic. */
export interface TokenEvent {
  message_id: string;
  delta: string;
}
export interface MessageDoneEvent {
  message_id: string;
}
export interface ReviewCountEvent {
  open: number;
}
export interface StreamErrorEvent {
  code: string;
  message: string;
}

export interface SettingsChange {
  mode?: Mode;
  default_account_id?: string;
  home_currency?: string;
  confirm_currency_change?: boolean;
  timezone?: string;
  debug_tracing?: boolean;
}

export interface SessionView {
  id: string;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  user_agent: string | null;
  current: boolean;
}

export interface CapabilityUsage {
  capability: Capability;
  calls: number;
  tokens_in: number;
  tokens_out: number;
  cost_estimate_micros: number | null;
  calls_without_price: number;
}

export interface UsageSummary {
  month: string;
  currency: string | null;
  capabilities: CapabilityUsage[];
}
