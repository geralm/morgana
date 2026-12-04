# Frontend

Lightweight responsive React + TypeScript app, managed with **pnpm** (AD-1). The chat is the main screen; the dashboard is secondary (§3.11). Mobile-first: the main capture moment is a phone at a shop counter.

## 1. Tooling

- Vite + React + TypeScript (strict). pnpm only.
- Keep dependencies minimal: a small router, a charting library for the dashboard (one, chosen in Epic 7 with the owner's approval), nothing else without approval.
- No global state library: server state through a thin fetch wrapper with per-resource caching; live updates from SSE invalidate the cache.

## 2. Structure

```
frontend/src/
├── main.tsx  App.tsx
├── api/            # fetch client, typed endpoints (api.md), SSE client with reconnect
├── shell/          # auth, first-launch setup, settings, layout, navigation, insecure-context check
├── chat/           # message list, composer, capture (camera/photo, PDF, audio), streaming
├── cards/          # ONE card library used by chat and dashboard (api.md §4)
├── dashboard/      # overview, movements, items, categories, trends, review queue, unprocessed, history, forms
├── shared/         # UI primitives, money/date formatting, i18n (en, es)
└── types/          # API types, kept in sync with backend models
```

## 3. Screens

| Screen | Contents | Requirements |
| --- | --- | --- |
| Setup | Owner password; provider + key or local endpoint per capability; which provider receives photos (A24) | AD-10, A22 |
| Login | Password | AD-17 |
| Chat | Messages, streaming replies, cards, review-count badge, mode switcher (Planning / Pilot / Automatic) | FR-REV, FR-MOD |
| Dashboard overview | Spending this month (net), by category, trend, open review count, unprocessed count | FR-DSH-1 |
| Movements | Filterable list, detail with items, evidence, links, history and undo; add/edit/delete forms | FR-DSH-2, FR-EDT |
| Review queue | Same cards as chat; bulk-confirm for classification items | FR-REV-1, FR-REV-6 |
| Unprocessed | Items with reason; retry, enter manually, dismiss | FR-ERR-2 |
| Settings | Mode, default account, accounts, categories and tags, hints, equivalence groups, home currency, providers (masked keys), usage and cost, debug tracing, sessions, export, delete everything | FR-SET-2, AD-21 |

## 4. Capture

- Composer buttons: camera (`<input type="file" accept="image/*" capture="environment">`), file (PDF, images, office), microphone, text.
- **Microphone** uses `MediaRecorder` only when `window.isSecureContext`; otherwise the mic button is replaced by "Upload audio" with the hint "Voice recording needs HTTPS — see the setup guide" (A23).
- Uploads show per-file progress; processing progress comes from SSE `progress` events.
- A disabled capability (no provider) disables its button with the reason (A22).

## 5. Cards

- One `<Card>` component switching on `type`/`kind`; used unchanged in chat and dashboard.
- Options are buttons; `allows_text_reply` shows "Answer in words", which focuses the composer with the card referenced.
- Outdated cards (`card_outdated` event or lower version) render read-only with an "Updated below" label.
- `purge_confirm`: red warning, explicit confirm and cancel, no default.
- Reports list agent decisions, each with "Review" and "Undo".

## 6. Quality bar

- Works at 360 px width; no horizontal scroll; touch targets ≥ 44 px.
- Light and dark themes from system preference.
- Money and dates formatted with the home currency and locale; amounts arrive in minor units.
