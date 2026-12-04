# Epic 6 — Categories, tags and hints

**Goal:** items and movements are classified only with authorized categories, the owner confirms suggestions quickly, and confirmations teach the app for next time.

**Depends on:** 4. **Requirements:** FR-CLS-1–9, INV-6, INV-7, FR-REV-6.

**Read first:** operations.md §5, data-schema.md (`category`, `hint`, tags, equivalence tables), agents.md §2 (`classify` node).

## Build

1. Standard catalog seed `backend/app/domain/catalog_seed.json`: about 12 top-level categories with subcategories (e.g. Food › Groceries, Food › Restaurants, Home, Transport, Health, Personal care, Leisure, Education, Utilities, Clothing, Gifts, Other) and a few tags (e.g. work, shared, recurring). **Show the proposed list to the owner before seeding.**
2. Catalog management (chat and settings): add, rename, deactivate.
3. Hint store and lookup (`item_text` exact; `merchant` suggestions). `IEmbedder` adapter for similar-item suggestions (optional capability: without it, suggestions use exact and merchant hints only).
4. `classification` review items (batchable), with the suggestion pre-selected; bulk confirm grouped by category with original text visible.
5. Hint upsert on every user-confirmed or user-provided classification; hints never touch existing records.
6. Product-level override of movement-level category (FR-CLS-3).
7. Equivalence groups: propose → confirm → reversible.

## Done when

- In Pilot, a 20-item receipt yields one batch of classification suggestions that can be confirmed in one action after changing some.
- Sending the same product text again is classified from the hint (in Pilot still as a suggestion; direct classification in Automatic arrives in Epic 9).
- Changing or deleting a hint changes no existing record.

## Tests to propose

Hint key normalization; hint changes never modify records.
