/** Dashboard API types (api.md: Movements, Items, Links, Accounts, Equivalences, History, Analysis). */
import type { ReviewCard } from "./api";

export type MovementType = "expense" | "income" | "transfer" | "refund" | "reimbursement";

export interface MovementRow {
  id: string;
  type: MovementType;
  date: string | null;
  date_status: string;
  amount_minor: number | null;
  amount_status: string;
  merchant: string | null;
  note: string | null;
  account_id: string;
  account: string | null;
  category_id: string | null;
  category: string | null;
  category_source: string | null;
  decided_by: "agent" | "user" | null;
  lifecycle: "active" | "deleted";
  item_count: number;
  pending: boolean;
  resolved: number;   // DL-184: needed values given, of `needed`
  needed: number;
  version: number;
}

export interface MovementItem {
  id: string;
  position: number;
  text: string;
  quantity: string | null;
  quantity_status: string | null;
  unit_price_minor: number | null;
  unit_price_status: string | null;
  line_total_minor: number | null;
  line_total_status: string | null;
  discount_minor: number | null;
  package_size: string | null;
  category_id: string | null;
  category: string | null;
  category_source: string | null;
  category_status: string | null;
  decided_by: string | null;
  tags: string[];
  lifecycle: string;
  version: number;
}

export interface MovementBrief {
  id: string;
  type: MovementType;
  date: string | null;
  amount_minor: number | null;
  merchant: string | null;
  note: string | null;
  lifecycle: string;
}

export interface HistoryEntry {
  id: string;
  at: string;
  action: string;
  record_type: string;
  record_id: string;
  actor: string;
  mode: string;
  trigger_type: string;
  group_id: string;
  group_label: string | null;
  undone: boolean;
  version: number | null;
  changes: Record<string, { before: unknown; after: unknown }>;
}

export interface MovementDetail extends MovementRow {
  type_status: string;
  merchant_status: string | null;
  original_amount_text: string | null;
  counter_account_id: string | null;
  counter_account: string | null;
  category_status: string | null;
  tags: string[];
  items: MovementItem[];
  discounts: { id: string; amount_minor: number; text: string | null }[];
  links: { id: string; kind: string; decided_by: string; role: "from" | "to"; other: MovementBrief | null }[];
  evidence: { id: string; document_id: string; item_id: string | null; kind: string; page: number | null;
              field: string; source_text: string | null }[];
  history: HistoryEntry[];
  created_at: string;
  updated_at: string;
}

export interface MovementFilters {
  date_from?: string;
  date_to?: string;
  type?: MovementType;
  account_id?: string;
  category_id?: string;
  text?: string;
  pending?: boolean;
  status?: MovementStatus;
  include_deleted?: boolean;
}

/** DL-184: the list's selector. */
export type MovementStatus = "to_confirm" | "confirmed";

/** `POST /api/movements/product` (DL-149): a product bought, saved as one expense with that product line. */
export interface ProductFormBody {
  name: string;
  price: string;
  date: string;
  quantity?: string;
  merchant?: string;
  category_id?: string;
}

export interface MovementFormBody {
  type?: MovementType;
  amount?: string;
  date?: string;
  merchant?: string;
  note?: string;
  account_id?: string;
  counter_account_id?: string;
  category_id?: string;
  tag_ids?: string[];
}

export interface ItemFormBody {
  line_total?: string;
  unit_price?: string;
  quantity?: string;
  category_id?: string;
  tag_ids?: string[];
}

/** `POST /api/items/{id}/check` (DL-154): problems per field (codes) and the totals warning, before saving. */
export interface ItemCheck {
  fields: Partial<Record<"line_total" | "unit_price" | "quantity", "line_total_required" | "invalid_amount" | "invalid_quantity">>;
  line_total_minor: number | null;
  unit_price_minor: number | null;
  quantity: string | null;
  expected_minor: number | null;
}

/** A dashboard write's answer: the operation result and the cards it opened (DL-120). */
export interface WriteResult {
  status: "committed" | "proposed" | "preview" | "no_change";
  group_id: string | null;
  created_ids: string[];
  updated_ids: string[];
  details: { matching?: { duplicates: string[]; attached_to: string[]; uncertain: string[][]; registered: number } }
    & Record<string, unknown>;
  changes: { record_type: string; record_id: string; before: Record<string, unknown> | null;
             after: Record<string, unknown> | null }[];
  cards: ReviewCard[];
}

export interface AccountView {
  id: string;
  name: string;
  kind: "bank" | "card" | "cash" | "other";
  identifier: string | null;
  created_by: string;
  active: boolean;
  default: boolean;
  version: number;
}

export interface EquivalenceGroupView {
  id: string;
  name: string;
  item_texts: string[];
  version: number;
}

/** A query-engine answer (FR-ANA-4): figures as the engine gives them, in minor units of `currency`. */
export interface QueryAnswer {
  currency: string;
  kind: string;
  rows: Record<string, unknown>[];
  totals: Record<string, unknown>;
  [key: string]: unknown;
}
