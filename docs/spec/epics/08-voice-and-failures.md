# Epic 8 — Voice notes, unsupported inputs and failures

**Goal:** voice notes work, and nothing the owner sends is ever silently lost.

**Depends on:** 4. **Requirements:** FR-CAP-2, FR-CAP-4–6, FR-ERR-1–3, FR-EXT-5, FR-DUP-5, A23.

**Read first:** agents.md §1–2 (`split_failed`), api.md (Unprocessed), frontend.md §4, data-schema.md (`unprocessed_item`).

## Build

1. `ITranscriber` adapters (OpenAI, local); transcript stored as evidence; transcript handled as a text message.
2. Microphone recording when `isSecureContext`; "Upload audio" fallback otherwise (A23).
3. Unprocessed list: creation from failed pages, whole failures, password-protected PDFs, statements ("not supported yet"), missing capability; retry (only missing parts, FR-DUP-5), enter manually, dismiss. Chat summary always states what was and was not processed (FR-ERR-3).
4. Non-financial inputs: conversational reply, stored file deleted (FR-CAP-4).
5. Unclear movement type from a fragment → `unclear_type` review item (FR-EXT-5).

## Done when

- AC-10 (both scenarios) holds.
- A voice note "lunch 12 euros" behaves exactly like the typed text, with the audio kept as evidence.
- Over plain HTTP on a phone, the mic is replaced by audio upload with the hint.

## Tests to propose

Partial-failure split; resend registers only missing pages.
