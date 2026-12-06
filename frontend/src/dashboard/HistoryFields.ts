import type { MessageKey } from "../shared/i18n/en";
import type { MovementContext } from "./MovementsTab";

/** History in words (FR-EDT-3): "Amount: €14.85 → €20.00", "Amount status: read → given by you". Field names and
 * known values are translated; amounts stay minor units formatted as money (rule 7); ids become names. A field
 * without a translation shows as stored. */
export class HistoryFields {
  private static readonly NAMES = new Set(["amount_minor", "line_total_minor", "unit_price_minor", "discount_minor",
    "quantity", "date", "merchant", "note", "type", "account_id", "counter_account_id", "category_id", "lifecycle",
    "category_source", "decided_by", "amount_status", "date_status", "merchant_status", "type_status",
    "line_total_status", "unit_price_status", "quantity_status", "category_status", "kind"]);
  private static readonly VALUES = new Set(["confirmed", "pending", "user_provided", "rejected", "active", "deleted",
    "extracted", "user_stated", "default", "hint", "agent_judgment", "user_confirmed", "user", "agent", "rule",
    "expense", "refund", "income", "transfer", "reimbursement"]);

  constructor(private readonly context: MovementContext, private readonly t: (key: MessageKey) => string) {}

  name(field: string): string {
    return HistoryFields.NAMES.has(field) ? this.t(`history.field.${field}` as MessageKey) : field;
  }

  value(field: string, v: unknown): string {
    if (v === null || v === undefined || v === "") return "—";
    if (field.endsWith("_minor") && typeof v === "number") return this.context.money.fromMinor(v, this.context.currency);
    if (field.endsWith("category_id") && typeof v === "string") return this.context.categories.label(v) || v;
    if (field.endsWith("account_id") && typeof v === "string") return this.context.accounts.find((a) => a.id === v)?.name ?? v;
    if (field === "date" && typeof v === "string") return this.context.dates.date(v);
    if (typeof v === "string" && HistoryFields.VALUES.has(v)) return this.t(`history.value.${v}` as MessageKey);
    return String(v);
  }
}
