# API

REST for actions and queries, one SSE stream for live updates (AD-15). All routes are under `/api`, JSON in and out, and require a session except `/api/setup/*` and `/api/auth/login`.

## 1. Errors

`{"error": {"code": "card_outdated", "message": "...", "details": {...}}}` with a matching HTTP status. Common codes: `setup_required` (409), `unauthorized` (401), `validation_failed` (422, with `details.rule` = e.g. `VAL-2`), `card_outdated` (409, with the current card), `capability_unavailable` (424, with `details.capability`), `not_found` (404).

## 2. Endpoints

| Group | Method and path | Purpose |
| --- | --- | --- |
| Setup | `GET /setup/status` | `{owner_exists, capabilities_configured}` |
| | `POST /setup/owner` | Create owner password (first launch only) |
| | `PUT /setup/capabilities` | Provider, model, endpoint, key per capability |
| Auth | `POST /auth/login`, `POST /auth/logout` | |
| | `GET /auth/sessions`, `DELETE /auth/sessions/{id}` | List and revoke |
| Settings | `GET /settings`, `PATCH /settings` | Mode, default account, home currency, OCR languages, debug tracing; secrets shown masked |
| | `GET /settings/usage?month=` | Tokens and cost per capability |
| Messages | `GET /messages?before=&limit=` | Chat history with cards |
| | `POST /messages` | Multipart: `text` and/or `files[]` (photo, PDF, office, audio). Returns `202 {message_id}`; progress and the reply arrive on SSE. |
| Movements | `GET /movements` (filters), `GET /movements/{id}` (with items, evidence, links, history) | |
| | `POST /movements`, `PATCH /movements/{id}`, `DELETE /movements/{id}` (soft), `POST /movements/{id}/restore` | Dashboard forms, `actor=user_dashboard` |
| Items | `PATCH /items/{id}` | Including category and tags |
| Links | `POST /links`, `DELETE /links/{id}` | |
| Accounts | `GET/POST /accounts`, `PATCH /accounts/{id}` | |
| Categories | `GET/POST /categories`, `PATCH /categories/{id}` | |
| Hints | `GET /hints`, `PATCH /hints/{id}`, `DELETE /hints/{id}` | |
| Equivalences | `GET/POST /equivalences`, `PATCH/DELETE /equivalences/{id}` | |
| Review | `GET /review-items?status=open` | Queue for chat and dashboard |
| | `POST /review-items/{id}/resolve` | `{card_version, option_id}`; 409 `card_outdated` if stale |
| | `POST /review-items/resolve-batch` | Classification items only (FR-REV-6): `[{id, card_version, option_id}]` |
| | `POST /review-items/{id}/dismiss` | |
| Plans | `POST /plans/{id}/decide` | `{choice: "automatic" \| "pilot" \| "refine", text?}` (FR-MOD-2) |
| Unprocessed | `GET /unprocessed`, `POST /unprocessed/{id}/retry`, `POST /unprocessed/{id}/dismiss` | |
| History | `GET /history?record_id=` / `?group_id=` | Audit entries |
| | `POST /undo/groups/{id}` | Undo a group |
| | `POST /undo/records/{id}?to_version=&preview=true` | Preview, then apply with `preview=false` |
| Analysis | `GET /analysis/spending`, `/analysis/compare`, `/analysis/rank`, `/analysis/price-history` | Same query engine functions the agent uses |
| | `POST /exports` → `{export_id}`; `GET /exports/{id}` | Excel download |
| Documents | `GET /documents/{id}/file` | Original file, for evidence views |
| Purge | `POST /purge/prepare` → card; `POST /purge/{id}/confirm` | The only route that executes a purge (FR-DEL-2) |
| Events | `GET /events` | SSE stream |

## 3. SSE events (`GET /events`)

Each event: `event: <type>` and `data: <json>` with an `id` for reconnection (`Last-Event-ID`; the server replays the last 100 events).

| Type | Data | Used for |
| --- | --- | --- |
| `token` | `{message_id, delta}` | Streaming assistant replies |
| `message_done` | `{message_id}` | |
| `progress` | `{document_id, stage, detail}` | `storing`, `reading`, `extracting`, `matching`, `classifying`, `done` (NFR-10) |
| `card_created` | `{card}` | New card in chat |
| `card_updated` | `{card}` | New version of a card (FR-REV-5) |
| `card_outdated` | `{card_id, current_version}` | Mark older versions read-only (FR-DSH-5) |
| `record_changed` | `{record_type, record_id, data_version}` | Dashboard refresh (NFR-11) |
| `review_count_changed` | `{open}` | Badge |
| `report_ready` | `{message_id}` | Completion report |
| `error` | `{code, message}` | |

## 4. Card contract

All cards share one shape, rendered by the same frontend component library in chat and dashboard.

```json
{
  "id": "review_item or plan or purge id",
  "type": "review | plan | purge_confirm | report | proposed_change",
  "kind": "uncertain_match | classification | ...",
  "version": 3,
  "status": "open | resolved | dismissed | outdated",
  "title": "Which lunch was this?",
  "body": "short explanation",
  "evidence": [{"document_id": "...", "page": 1, "source_text": "REST. ABC 12,00", "thumbnail": true}],
  "options": [{"id": "opt1", "label": "Lunch at REST. ABC, 3 Dec, 12.00", "primary": false}],
  "allows_text_reply": true,
  "batchable": false,
  "decided_by": "agent | user | null",
  "warning": "This cannot be undone"
}
```

Rules: a card whose `version` is lower than the latest is shown read-only with an "outdated" label; actions on it return `card_outdated` (OPS-4). `purge_confirm` cards always carry `warning` and two explicit buttons; there is no default action.
