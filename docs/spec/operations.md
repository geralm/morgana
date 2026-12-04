# Operations layer, matching, hints and query engine

The operations layer is the **only** write path (INV-5). This file defines its commands and the deterministic rules it applies.

## 1. Command envelope

Every write is a command executed by `OperationsService.execute(command, ctx)`.

```python
@dataclass
class Context:
    actor: Actor                 # agent | user_chat | user_dashboard | plan_executor | system
    mode: Mode                   # current mode at execution time
    trigger_type: str            # message | document | review | plan | dashboard
    trigger_id: str
    group_label: str | None      # set for bulk operations (FR-EDT-6)
```

Execution steps, in one unit of work:

1. **Authorize** (§2). May turn the command into a review item instead of executing it.
2. **Validate** (VAL-1 to VAL-7, §3). Any failure → reject the whole command with a reason code; nothing is written.
3. **Apply**: write the records, bump `version`, write one `audit_entry` per changed record, all under one `operation_group`.
4. **Commit**, which increments `meta.data_version`.
5. **Publish events** (`record_changed`, `review_count_changed`, `card_outdated` for open review items whose subject records changed).
6. Return an `OperationResult`: group id, created/updated ids, impact summary (records, total amount, user-reviewed count, links removed), any review items created.

## 2. Authorization by mode (FR-MOD-1, NFR-1)

| Actor | Planning | Pilot | Automatic |
| --- | --- | --- | --- |
| `agent` | **Reject** every write (tools are not bound either; this is the second guard) | Convert the command into a `proposed_change` review item holding the exact command; nothing else is written | Execute; mark decided fields `decided_by=agent`; add to the completion report |
| `user_chat` (confirming a card), `user_dashboard` | Execute (FR-DSH-3: user edits need no mode approval) | Execute | Execute |
| `plan_executor` | Execute approved steps under the mode the user picked on the plan card | — | — |
| `system` (ingestion bookkeeping: documents, unprocessed items, review items) | Execute | Execute | Execute |

Always, regardless of actor and mode:

- `create_account`, `create_category`, `create_equivalence_group` from an agent → `account_proposal` / `category_proposal` / `equivalence_proposal` review item (FR-MOV-7, FR-CLS-2, FR-CLS-9).
- `purge` is accepted only from the `/api/purge/{id}/confirm` route (FR-DEL-2). No agent tool can call it.
- The agent never sets a value whose status would be `pending` to a non-empty value without a source (rule 4 in AGENTS.md).

## 3. Commands

| Command | Does | Validation |
| --- | --- | --- |
| `register_movements` | Creates movements with items, discounts, evidence, tags. Runs matching (§4) first. | VAL-1, VAL-3, VAL-4, VAL-5, VAL-6 |
| `link` / `unlink` | Refund or reimbursement ↔ expense | VAL-2 |
| `attach_evidence` | Adds evidence of an existing movement (exact match) | Target active |
| `classify` | Sets category/tags on items or movement, with `source` | VAL-5; updates hints when source is user-confirmed (§5) |
| `edit_fields` | Changes field values; status becomes `user_provided` when actor is a user | Field-specific |
| `set_type` | Changes movement type | Transfer needs counter-account (VAL-6) |
| `soft_delete` / `restore` | Lifecycle change; reports affected links and unlinks them (FR-EDT-5) | — |
| `bulk` | Runs a list of commands as one operation group with an impact summary (FR-EDT-6) | Each sub-command |
| `undo_group` | Reverts every audit entry of a group, newest first, in a new group | Fails whole if any target was purged (OPS-3) |
| `revert_record` | Returns one record to a chosen earlier version; `preview=True` returns the result without writing (FR-EDT-4) | Same |
| `create_account`, `update_account`, `create_category`, `update_category`, `create_equivalence_group`, `update_hint`, `delete_hint` | Catalog and settings-like records | VAL-5 |
| `resolve_review` | Applies the chosen candidate's operation or the stored proposed command; marks the item resolved | Card version must equal the current one, else `card_outdated` (OPS-4) |
| `dismiss_unprocessed` / `resolve_unprocessed` | Unprocessed list | — |
| `update_settings` | Mode, default account, currency (FR-SET-3 warning handled by the caller) | — |
| `purge` | Permanent deletion (§7) | Only from the confirm route |

Validation thresholds: VAL-3 future dates or dates older than 365 days → a `date_check` review item instead of rejection (proposed thresholds; settings).

## 4. Matching (FR-DUP-1 to FR-DUP-5)

Run inside `register_movements` before anything is written, against **active** movements.

1. **Same document**: a document with the same `sha256` already processed → do not register; tell the user (FR-DUP-2). For text messages, identical normalized text within 10 minutes counts as a resend.
2. **Same receipt content**: same `norm(merchant)`, same date and same total as an existing movement that came from a document → treat as duplicate (FR-DUP-2).
3. **Exact match** (FR-DUP-3): same type, same `amount_minor`, `|date difference| ≤ 1 day`, and no conflict: if both have a merchant, `norm` values must be equal or one contains the other; if both have an account that was not defaulted, they must be equal. Exactly one candidate → `attach_evidence` to it instead of creating a new movement. Merge any newly known fields (e.g. items from a receipt into a voice-note movement) as `extracted` values; never overwrite a `user_provided` value.
4. **Uncertain match** (FR-DUP-4): same type, amount within 10% or within 2.00 (whichever is larger), date within 3 days, merchant not conflicting — or more than one exact candidate. Pilot → `uncertain_match` review item with candidates (each existing movement, plus "separate purchase"). Automatic → the agent decides, `decided_by=agent`, listed in the report. Thresholds are settings.
5. **User override**: the user says it is a separate purchase → register separately with `separate_override=true` (FR-DUP-3); never offer the match again for that pair.
6. **Resend of a partly processed document** (FR-DUP-5): pages already registered from the same `sha256` are skipped; only previously failed pages are processed.

## 5. Classification and hints (FR-CLS-1 to FR-CLS-9)

- **Hint lookup** for an item: `hint` with `key_type=item_text`, `key_norm = norm(original_text)` → exact match. For a movement without items: `key_type=merchant`.
- **Mode behavior** (FR-CLS-7): Automatic → exact item hint: classify with `source=hint`; otherwise the agent classifies with `source=agent_judgment`, using merchant hints and similar items (embeddings) as input; both `decided_by=agent`. Pilot → a `classification` review item (batchable) with the suggestion pre-selected.
- **Hint updates**: when a classification reaches `user_confirmed` or `user_provided` (chat, card or dashboard), upsert the item-text hint and increment `confirmations`. A user statement like "Amazon is mostly home stuff", once confirmed on a card, upserts a merchant hint.
- Hints never change existing records (INV-6). Changing a hint only affects future lookups.
- **Product-level overrides** (FR-CLS-3): when items are attached to a movement that had a movement-level category, clear the movement-level category in the same operation (audited).

## 6. Undo semantics

- `undo_group` creates a new group that reverses every entry of the original, restoring records and links exactly (AC-6). The original group gets `undone_by`.
- Undo of a group fails whole (OPS-3) if any record in it was purged.
- If a record was changed again after the group, undo still restores the group's `before` values for the fields that group changed and reports which later changes were overwritten in the preview. The owner confirms before it runs.

## 7. Permanent deletion (FR-DEL-1 to FR-DEL-5, INV-8)

Flow: agent tool or dashboard → `prepare_purge(target, scope)` creates a pending purge with a summary (what will be removed, counts) and returns a confirmation card → the owner confirms through `POST /api/purge/{id}/confirm` → `purge` command:

1. Scope `document_only`: delete the file from storage, clear `document.text`, delete its evidence rows; movements stay without evidence.
2. Scope `document_and_records`: also delete the movements, items, links, review items and unprocessed items derived from it.
3. Scope `account` (whole instance): offer the export first (FR-DEL-5), then delete everything including traces and files, and return to first-launch setup.
4. Redact matching audit entries (`{"purged": true}`) and debug traces.
5. Write one content-free audit entry: action `purge`, record type and count, time.

## 8. Query engine (FR-ANA-1, FR-ANA-4 to FR-ANA-9)

Read-only service used by agent tools, the dashboard API and the sandbox input builder. **Chat and dashboard call the same `QueryEngine` methods** (FR-ANA-9).

```python
spending(period, filters, group_by=None, net=True) -> Result
movements(filters, order, page) -> Result
compare_periods(metric, periods, filters, group_by=None) -> Result
rank(metric, by, filters, top_n) -> Result            # e.g. most frequent items
price_history(item_text | equivalence_group_id, basis="paid_unit_price", period=None) -> Result
export(filters, format="xlsx") -> storage key         # openpyxl
table_for_sandbox(filters, columns) -> list[dict]      # same rules, for ISandbox
```

- `filters`: period, types, accounts, categories, tags, merchant, item text, source (`decided_by=agent` listing, FR-MOD-6).
- Every `Result` carries: `rows`, `totals`, `basis` (net/gross, price basis), `excluded_pending` (count and ids), `excluded_missing_data` (for price bases needing package size), `data_version`.
- Rules: active records only; confirmed or user-provided fields only (INV-2); transfers and income never in spending (INV-3); net by default (FR-MOV-4).
- **Price bases** (FR-ANA-7): `paid_unit_price` (default: line total minus linked discount, divided by quantity), `listed_unit_price`, `per_package`, `per_kg`, `per_l`. Lines missing data for the chosen basis are excluded and counted.
- Charts: the engine returns chart-ready series; the frontend draws them.
