/** API types (api.md), kept in sync with the backend models. */

export type Mode = "planning" | "pilot" | "automatic";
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
}

/** `/api/me` (DL-173): the logged-in user. Never a password. */
export interface CurrentUser {
  id: string;
  email: string | null;   // null only for an owner moved from before user accounts, until one is added
  display_name: string | null;
  avatar_url: string | null;
  email_verified: boolean;
  created_at: string;
  last_login_at: string | null;
  terms_accepted: { version: string; at: string } | null;   // DL-177
}

export interface OwnerSetupBody {
  email: string;      // the login name (DL-173)
  password: string;
  home_currency: string;
  timezone: string | null;
  language: string;   // browser language tag; the server keeps en or es (DL-48)
  terms_version: string;   // the Terms of Use shown, accepted by creating the account (DL-177)
}

export interface CapabilityBody {
  provider: ProviderKind;
  model: string;
  endpoint?: string | null;
  api_key?: string | null;
  price_in_per_million?: string | null;
  price_out_per_million?: string | null;
}

/** One model the provider lists for the key (DL-143); `accepts_images` only as the provider says (DL-144). */
export interface ModelOption {
  id: string;
  accepts_images: boolean | null;
  recommended?: boolean;   // DL-184: the model Morgana suggests for this provider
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
  language: CardLanguage;
  ocr_languages: string;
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
  files: AttachedFile[];
  cards: ReviewCard[];
  attachments?: MessageAttachment[];
  created_at: string;
  rating?: Rating | null; // DL-178
  rating_reason?: RatingReason | null;
}

/** DL-178: 1 helpful, -1 not helpful; a 👎 may say why. */
export type Rating = 1 | -1;
export const RATING_REASONS = ["wrong_figure", "misread_document", "did_not_understand", "too_slow", "other"] as const;
export type RatingReason = (typeof RATING_REASONS)[number];

/** A chart of an engine result (values copied, money in minor units) or an Excel download (DL-83). */
export type MessageAttachment = ChartAttachment | ExportAttachment | UnprocessedNotice | CompletionReport
  | CustomCalculationAttachment | ProviderProblemAttachment;
/** DL-176: why the AI provider failed this reply, as a key the chat explains (ProviderHelp). */
export interface ProviderProblemAttachment {
  type: "provider_problem";
  reason: string;
}
/** FR-ANA-3, DL-132: what `run_python` stored with the reply. */
export interface CustomCalculationAttachment {
  type: "custom_calculation";
  method: string;
  assumptions: string[];
  code: string;
  tables: Record<string, unknown>[];
  rows: Record<string, number>;
  left_out_pending: Record<string, number>;
}
/** FR-MOD-5, DL-104: what the assistant did on its own in Automatic Mode, read from the stored records. */
export interface CompletionReport {
  type: "report";
  currency: string | null;
  registered: { id: string; type: string; date: string | null; amount_minor: number | null; merchant: string | null;
                note: string | null }[];
  attached: number;
  linked: number;
  classified: { by_hint: number; by_agent: number };
  pending_values: number;
  foreign_pending: number;
  deleted: { group_id: string; records: number; total_amount_minor: number; pending_amounts: number;
             user_reviewed: number; links_removed: number }[];
  changed: number;
  cards_open: number;
  decisions: AgentDecision[];
}
/** One decision the assistant took on its own: one operation group, the unit of Review and Undo (DL-101, DL-106). */
export interface AgentDecision {
  group_id: string;
  kind: string;
  decided_at?: string | null;
  cards: { review_item_id: string; version?: number; title: CardValue; body: CardValue | null; chosen: CardValue | null;
           options?: { id: string; label: CardValue }[] }[];
}
/** What an undo would change (FR-EDT-6, DL-20). */
export interface UndoSummary {
  records_affected: number;
  total_amount_minor: number;
  pending_amounts: number;
  user_reviewed: number;
  links_removed: number;
}
/** FR-ERR-3: what was not processed, shown under the reply whatever the assistant wrote. */
export interface UnprocessedNotice {
  type: "unprocessed";
  items: { unprocessed_id: string; filename: string | null; part: string; reason_code: string; reason_text: string;
           has_file: boolean }[];
}
export interface ChartAttachment {
  type: "chart";
  kind: "bar" | "line";
  title: string;
  unit: "money" | "count";
  currency: string | null;
  labels: (string | null)[];
  values: number[];
  basis: string;
  pending: number;
  missing: number;
  data_version: number;
}
export interface ExportAttachment {
  type: "export";
  export_id: string;
  filename: string;
  movements: number;
  products: number;
  with_pending: number;
}

/** A photo or PDF sent with a message; its original is at `/api/documents/{id}/file`. */
export interface AttachedFile {
  id: string;
  filename: string;
  mime_type: string;
  kind: "photo" | "pdf" | "voice";
  kept?: boolean;   // false: a non-financial input whose file was not kept (FR-CAP-4, DL-96)
  size_bytes?: number | null;   // DL-184: shown on the file card
}

/** An input, or part of one, that could not be processed (FR-ERR-2, `GET /api/unprocessed`). */
export interface UnprocessedItem {
  id: string;
  document_id: string;
  part: string;
  reason_code: string;
  reason_text: string;
  status: "open" | "retried" | "resolved_manually" | "dismissed";
  created_at: string;
  filename: string | null;
  kind: string | null;
  message_id: string | null;
  has_file: boolean;
}

export interface AcceptedMessage {
  message_id: string;
  reply_id: string;
  document_ids: string[]; // the files, in the order they were sent
}

/** `progress` (api.md §3, NFR-10): one file's stage while it is read. */
export type ProgressStage = "storing" | "reading" | "extracting" | "matching" | "classifying" | "transcribing" | "done";
export interface ProgressEvent {
  document_id: string;
  stage: ProgressStage;
  detail: string | null;
}

/** SSE event payloads (api.md §3) used in this epic. */
/** DL-175: the current conversation; `title` is null until its first message names it. */
export interface ConversationView {
  id: string;
  title: string | null;
}
export interface ConversationUpdatedEvent {
  conversation_id: string;
  title: string;
}
/** DL-175: what the assistant is doing for a reply, as a step key. */
export interface ActivityEvent {
  message_id: string;
  step: string;
}
export interface TokenEvent {
  message_id: string;
  delta: string;
}
export interface MessageDoneEvent {
  message_id: string;
  cards: ReviewCard[];
}
export interface CardEvent {
  card: ReviewCard;
}
export interface CardOutdatedEvent {
  card_id: string;
  current_version: number;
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
  language?: CardLanguage;
  debug_tracing?: boolean;
}

export type CardLanguage = "en" | "es";
export type CardSource = "chat" | "dashboard";

/** What a card says (DL-171): plain text (data shown as it is), a number, or a message of the card wording that
 * `MessageText` puts in the owner's card language (DL-48). Money in minor units; dates `YYYY-MM-DD`. */
export type CardValue = string | number | CardMessage | CardMoney | CardDate | CardJoin;
export interface CardMessage { key: string; values: Record<string, CardValue> }
export interface CardMoney { money: number | null; currency: string }
export interface CardDate { date: string }
export interface CardJoin { join: CardValue[]; separator: string }

/** A review card (api.md §4). Its text is card values, worded by `MessageText` (DL-171). */
export interface ReviewCard {
  id: string;
  type: "proposed_change" | "review" | "plan";
  kind: string;
  version: number;
  status: "open" | "resolved" | "dismissed";
  title: CardValue;
  body: CardValue | null;
  evidence: { document_id: string; page: number | null; source_text: string | null; thumbnail: boolean }[];
  options: { id: string; label: CardValue; primary: boolean }[];
  allows_text_reply: boolean;
  batchable: boolean;
  decided_by: "agent" | null;
  /** DL-101: a card the assistant settled in Automatic; the owner may pick another option. */
  revisable?: boolean;
  warning: string | null;
  created_at: string;
  message_id: string | null;
  resolution: { option_id?: string | null; decision: string; label?: CardValue | null; decided_by?: "agent" | "user" | null;
                group_id?: string } | null;
  /** Plan cards only (FR-MOD-2): the steps and, once it ran, each step's outcome (DL-114). */
  plan?: { steps: PlanStep[]; status: "draft" | "executed" | "partially_executed" | "rejected" };
  /** Classification cards only (FR-REV-6, DL-76): what the batch view groups and changes. */
  classification?: {
    record_type: "item" | "movement";
    record_id: string;
    movement_id: string;
    text: CardValue | null;
    suggested_category_id: string | null;
    suggestion: "hint" | "merchant_hint" | "agent" | null;
  };
}

export interface PlanStep {
  step_id: string;
  description: string;
  depends_on: string[];
  outcome?: { status: "done" | "invalidated" | "skipped" | "failed"; result?: "committed" | "proposed" | "no_change";
              code?: string };
}

export interface ReviewDecision {
  cards: ReviewCard[];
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

/** `GET /api/categories` (api.md, FR-CLS-1). */
export interface CatalogEntry {
  id: string;
  name: string;
  parent_id: string | null;
  kind: "category" | "tag";
  origin: "standard" | "user";
  active: boolean;
  color_slot: number | null;   // tags only (DL-150)
}

/** `GET /api/hints` (Settings › Learned categories, FR-CLS-6, DL-80). */
export interface HintEntry {
  id: string;
  key_type: "item_text" | "merchant";
  text: string;
  category_id: string;
  confirmations: number;
  updated_at: string;
}

/** `POST /api/restore/prepare` (DL-157): what a backup holds against what it would replace. */
export interface RestorePreview {
  id: string;
  created_at: string | null;
  backup: { movements: number; documents: number; messages: number; files: number };
  current: { movements: number; documents: number; messages: number };
  expires_at: string;
}

/** `POST /api/purge/prepare` (DL-152): what deleting the account removes. */
export interface PurgePreview {
  id: string;
  scope: "account";
  movements: number;
  documents: number;
  messages: number;
  expires_at: string;
}
