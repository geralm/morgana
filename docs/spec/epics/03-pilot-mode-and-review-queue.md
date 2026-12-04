# Epic 3 — Pilot Mode and the review queue

**Goal:** every decision waiting for the owner appears as an interactive card, in chat and in a dashboard queue, and can be resolved by tapping an option or answering in words.

**Depends on:** 1, 2. **Requirements:** FR-REV-1–7, FR-MOD-1 (Pilot), FR-MOV-3, OPS-4, AD-16.

**Read first:** operations.md §2–3 (`resolve_review`), agents.md §3 (resolve via language), api.md (Review, §3 events, §4 card contract), frontend.md §5.

## Build

1. Card builder: review item → card JSON (api.md §4) with evidence, options, "none of these" where relevant.
2. Review service: create, version (`card_version`), mark outdated when subject records change, resolve, dismiss, batch-resolve classification items only.
3. Endpoints: list, resolve, resolve-batch, dismiss. SSE: `card_created`, `card_updated`, `card_outdated`, `review_count_changed`.
4. Chat: cards inline after the summary message ("Registered N, M need your review"); outdated cards read-only.
5. Natural-language resolution: `propose_resolution` tool → confirmation card; nothing commits until confirmed (FR-REV-4).
6. "Show me other candidates": the agent re-runs `find_candidates` and the card is re-rendered as a new version (FR-REV-5).
7. Minimal dashboard page with the review queue using the same card components (full dashboard is Epic 11).
8. Reminder: once per return, if open items are older than 7 days (FR-REV-7).
9. Remove the temporary approval list from Epic 2.

## Done when

- A Pilot `proposed_change` is committed only after the owner taps approve; rejecting it writes nothing but the review resolution.
- Resolving in the dashboard marks the chat card resolved within 2 s (NFR-11).
- Tapping an outdated card returns `card_outdated` and shows the current version.
- Bulk confirm is offered only for classification items.

## Tests to propose

Stale card rejection; batch-resolve refuses non-classification items.
