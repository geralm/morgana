# Data schema

Implements `requirements.md` §4 (entities, provenance, invariants). Field names are the storage names for both CSV and SQLite.

## 1. Conventions

| Convention | Rule |
| --- | --- |
| IDs | UUID v4 strings, field `id`. |
| Timestamps | ISO 8601 UTC strings (`2026-12-04T10:15:00Z`), fields `created_at`, `updated_at`. |
| Dates | ISO dates (`2026-12-04`) for business dates. |
| Money | **Integer minor units** in the home currency (`1250` = 12.50). Suffix `_minor`. Never floats. |
| Quantities | Decimal strings (`"1.5"`), parsed with `Decimal`. |
| Lifecycle | `lifecycle`: `active` \| `deleted` (soft delete, FR-EDT-2). Purged rows are removed physically (INV-8). |
| Versioning | `version` integer, +1 on every update; used for undo and outdated-card checks. |
| JSON columns | Stored as JSON text in CSV and SQLite. Suffix `_json`. |
| Empty values | Empty string in CSV, `NULL` in SQLite. A pending field is empty **and** has status `pending`. |
| Text normalization | `norm(text)` (= `TextNormalizer.normalize`, conventions.md) = trim, collapse inner whitespace to one space, Unicode NFC, casefold. Used for hint keys and merchant comparison only; originals are stored untouched. |

## 2. Enums

| Enum | Values |
| --- | --- |
| `MovementType` | `expense`, `refund`, `income`, `transfer`, `reimbursement` |
| `AccountKind` | `bank`, `card`, `cash`, `other` |
| `ValueStatus` | `confirmed`, `pending`, `user_provided`, `rejected` |
| `ValueSource` | `extracted`, `user_stated`, `default`, `hint`, `agent_judgment`, `user_confirmed` |
| `AccountSource` | `user_stated`, `document`, `default` |
| `DecidedBy` | `user`, `agent`, `rule` (deterministic rule, e.g. exact match) |
| `Mode` | `planning`, `pilot`, `automatic` |
| `DocumentKind` | `text`, `voice`, `photo`, `pdf`, `office` |
| `DocumentType` | `receipt`, `invoice`, `statement`, `non_financial`, `unknown` |
| `ProcessingStatus` | `received`, `processing`, `processed`, `partial`, `failed`, `unsupported` |
| `EvidenceKind` | `document_text`, `photo`, `transcript`, `message`, `statement_line` (reserved, not used in MVP) |
| `LinkKind` | `refund_of`, `reimbursement_of` |
| `ReviewKind` | `uncertain_match`, `pending_field`, `classification`, `ambiguous_reference`, `unclear_type`, `foreign_currency`, `account_proposal`, `category_proposal`, `equivalence_proposal`, `proposed_change`, `plan_step_invalidated`, `date_check`, `total_mismatch` |
| `ReviewStatus` | `open`, `resolved`, `dismissed` |
| `UnprocessedStatus` | `open`, `retried`, `resolved_manually`, `dismissed` |
| `PlanStatus` | `draft`, `rejected`, `executing`, `executed`, `partially_executed` |
| `Actor` | `agent`, `user_chat`, `user_dashboard`, `plan_executor`, `system` |
| `AuditAction` | `create`, `update`, `soft_delete`, `restore`, `link`, `unlink`, `purge` |

## 3. Tables

### settings (single row)

| Field | Type | Notes |
| --- | --- | --- |
| `home_currency` | ISO 4217 code | From browser locale at setup (FR-SET-1) |
| `default_account_id` | id | Initially "Main" |
| `mode` | `Mode` | Default `pilot` |
| `persistence` | `csv` \| `sqlite` | Fixed after first data |
| `storage` | `local` \| `minio` | |
| `capabilities_json` | JSON | Per capability (`agent`, `vision`, `transcription`, `embeddings`): `provider`, `model`, `endpoint`, `secret_name`. Missing = disabled. |
| `ocr_languages` | string | `spa,eng` |
| `debug_tracing_until` | timestamp | Empty = off |
| `last_review_reminder_at` | timestamp | FR-REV-7 |

### owner, session

`owner`: `id`, `password_hash`, `created_at`. `session`: `id`, `token_hash`, `created_at`, `last_seen_at`, `expires_at`, `user_agent`, `revoked`.

### account

`id`, `name`, `kind`, `identifier` (user label or last 4 digits only, INV-10), `created_by` (`user` \| `approved_proposal`), `lifecycle`, `version`, timestamps.

### category

`id`, `name`, `parent_id`, `kind` (`category` \| `tag`), `origin` (`standard` \| `user`), `lifecycle`, `version`, timestamps. The standard catalog is seeded at setup from `backend/app/domain/catalog_seed.json` (Epic 6 defines it).

### document

| Field | Type | Notes |
| --- | --- | --- |
| `id` | id | |
| `kind` | `DocumentKind` | |
| `message_id` | id | Chat message it arrived with |
| `storage_key` | string | Empty for text |
| `mime_type`, `size_bytes`, `filename` | | |
| `sha256` | string | Of the file bytes (docingest report for files; computed for photos/audio); of `norm(text)` for text |
| `text` | string | Text messages and transcripts, masked (INV-10) |
| `document_type` | `DocumentType` | Set by extraction |
| `processing_status` | `ProcessingStatus` | |
| `report_json` | JSON | docingest report summary per page: status, tool, warnings |
| `received_at` | timestamp | |

### evidence

`id`, `document_id`, `movement_id`, `item_id` (optional), `kind` (`EvidenceKind`), `page` (optional), `field` (which field it supports, e.g. `total`, `date`, `line_total`, or `*` for the whole record), `source_text` (masked text as read), `created_at`.

### movement

| Field | Type | Notes |
| --- | --- | --- |
| `id` | id | |
| `type` | `MovementType` | |
| `type_status` | `ValueStatus` | |
| `date`, `date_status` | date, `ValueStatus` | |
| `amount_minor`, `amount_status` | int, `ValueStatus` | Positive; type gives direction (VAL-1) |
| `original_amount_text` | string | Foreign amount as read, e.g. `USD 25.00` (FR-EXT-7) |
| `currency_choice` | `convert` \| `keep` \| empty | Set when a foreign currency was detected |
| `account_id` | id | |
| `account_source` | `AccountSource` | FR-EXT-6, §4.4 |
| `counter_account_id` | id | Transfers only (INV-1) |
| `merchant`, `merchant_status` | string, `ValueStatus` | As read |
| `category_id`, `category_source`, `category_status` | | Movement-level; used only when the movement has no items (FR-CLS-3) |
| `decided_by` | `DecidedBy` | How the movement's uncertain aspects were settled (FR-DUP-4, FR-MOD-5) |
| `separate_override` | bool | User confirmed it is not a duplicate (FR-DUP-3) |
| `note` | string | |
| `lifecycle`, `version`, timestamps | | |

### item

`id`, `movement_id`, `position`, `original_text`, `quantity`, `quantity_status`, `unit_price_minor`, `unit_price_status`, `line_total_minor`, `line_total_status`, `discount_minor` (linked only when unambiguous, FR-EXT-3), `package_size_value`, `package_size_unit` (`g`, `kg`, `ml`, `l`, `unit`; empty unless printed), `category_id`, `category_source`, `category_status`, `decided_by`, `lifecycle`, `version`, timestamps.

### item_tag, movement_tag

`id`, `item_id` or `movement_id`, `category_id` (a category of kind `tag`), `source`, `created_at`.

### receipt_discount

`id`, `movement_id`, `amount_minor`, `original_text`, `lifecycle`, `version`.

### link

`id`, `kind` (`LinkKind`), `from_movement_id` (the refund or reimbursement), `to_movement_id` (the expense), `decided_by`, `lifecycle`, `version`, timestamps. Extra evidence of the same purchase is modeled with `evidence` rows, not links (INV-4).

### equivalence_group, equivalence_member

Group: `id`, `name`, `lifecycle`, `version`. Member: `id`, `group_id`, `item_text_norm`.

### hint

`id`, `key_type` (`item_text` \| `merchant`), `key_norm`, `category_id`, `strength` (`exact` \| `merchant`), `origin_record_id`, `confirmations` (count), `embedding_json` (optional, for similarity suggestions), `lifecycle`, timestamps. Unique on (`key_type`, `key_norm`).

### review_item

| Field | Type | Notes |
| --- | --- | --- |
| `id`, `kind`, `status` | | |
| `subject_json` | JSON | Referenced record ids and fields |
| `candidates_json` | JSON | Options: `{id, label, operation}`; always include "none of these" where relevant |
| `proposed_operation_json` | JSON | For `proposed_change`: the exact command to run on approval |
| `batchable` | bool | True only for `classification` (FR-REV-6) |
| `card_version` | int | +1 when candidates are re-rendered (FR-REV-5) |
| `data_version` | int | Global data version when created; used to detect staleness |
| `document_id`, `message_id` | id | Origin |
| `resolution_json` | JSON | Chosen option, actor, time |
| timestamps, `resolved_at` | | |

### unprocessed_item

`id`, `document_id`, `part` (e.g. `pages 9-12`, `whole`), `reason_code`, `reason_text`, `status`, timestamps.

### plan

`id`, `message_id`, `steps_json` (ordered list of operation commands, each with `step_id`, `depends_on`), `summary`, `data_version`, `status`, `outcome_json`, timestamps.

### audit_entry

`id`, `operation_group_id`, `record_type`, `record_id`, `action` (`AuditAction`), `before_json`, `after_json`, `actor`, `mode`, `trigger_type` (`message` \| `document` \| `review` \| `plan` \| `dashboard`), `trigger_id`, `at`. Append-only. Purge replaces `before_json` and `after_json` with `{"purged": true}` (INV-8).

### operation_group

`id`, `label` (e.g. "Delete everything from March"), `actor`, `mode`, `summary_json` (records affected, total amount, user-reviewed count, links removed — FR-EDT-6), `undone_by` (group id), `at`.

### conversation_message

`id`, `role` (`user` \| `assistant`), `content` (masked), `document_ids_json`, `cards_json` (card ids shown in this message), `created_at`. Stores the chat history; LangGraph state is rebuilt from it.

### usage

`id`, `capability`, `provider`, `model`, `tokens_in`, `tokens_out`, `cost_estimate_minor`, `at`.

### meta

`data_version` (int, +1 per committed operation group), `schema_version`.

## 4. Derived rules the schema must support

- **Spending** (INV-3): sum of active `expense` movements' amounts minus active `refund_of` / `reimbursement_of` links' from-movement amounts, counting only fields with status `confirmed` or `user_provided` (INV-2). Item-level category totals use `line_total_minor` minus linked `discount_minor`; receipt discounts are reported separately unless the user asks to allocate them.
- **Pending disclosure** (FR-ANA-5): every query returns the count of records excluded because of pending fields within its filter.
- **Card number masking** (INV-10): applied to `document.text`, `evidence.source_text`, `conversation_message.content` and `account.identifier` before storage.
