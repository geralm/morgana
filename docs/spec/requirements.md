# AI Finance Assistant: Product Requirements

Dec 4, 2026 · @Eternode

## 1. Product vision

The user sends their spending in any form (photo, PDF, text, voice) and the assistant turns it into reliable, organized financial records they can question in natural language.

**Problem.** Tracking personal spending means keeping receipts, typing spreadsheets and building reports by hand. Most people give up within weeks.

**Target user.** One individual managing their own money. No shared households, no accountants, no businesses in the MVP.

**Value proposition.** Capture in seconds, organization without effort, answers the user can trust.

**Scope boundaries**

- The system tracks only what the user sends. Completeness is the user's responsibility.
- No connections to banks or external services. No exchange-rate lookups.
- One home currency. One user per account.
- Bank statement consolidation is a future extension, not part of the MVP.

**Guiding principles** (in priority order when they conflict)

1. Data integrity over automation: the system never silently introduces incorrect financial information.
2. The user chooses the trust level: in Pilot Mode they approve every uncertain decision; in Automatic Mode the agent decides, reports, and the user can correct anything.
3. Every change is visible, attributable and reversible, except explicit permanent deletion.
4. Limits on the agent are enforced by the application, not only by instructions.
5. Simplicity: no agent, tool or algorithm without a concrete user need.

## 2. Glossary

These terms are used with exactly these meanings throughout the spec.

| Term | Meaning |
| --- | --- |
| Input | Same as Document. |
| Document | Anything the user sends (text, voice, photo, PDF), stored as received and kept as evidence. |
| Movement | One money event. Has exactly one type and one account. |
| Movement type | One of: expense, refund, income, transfer, reimbursement. |
| Item (product line) | One item inside a receipt or invoice, preserved as printed. |
| Evidence | The source supporting a movement: a document region, a voice transcript, a chat message. A movement can have several. |
| Link | An explicit, reversible relation between records (refund → expense, reimbursement → expense, duplicate evidence → movement). |
| Account | A place money lives or is paid from (Main, Credit card, Cash). |
| Category / tag | A classification from the authorized catalog. User-extendable. |
| Hint | Learned knowledge of how the user classifies something. Guides future classification. Never changes existing data. |
| Pending field | A value that could not be extracted reliably. Excluded from analyses that depend on it. |
| Review item | A decision waiting for the user: uncertain match, pending field, classification suggestion, ambiguous request. |
| Unprocessed item | An input, or part of one, that failed processing. Original stored. |
| Mode | Agent autonomy level: Planning, Pilot or Automatic. |
| Plan | A structured list of proposed operations produced in Planning Mode. |
| Custom calculation | An analysis result produced by controlled Python rather than a fixed operation. |

## 3. Functional requirements

Requirements are grouped by area. IDs are stable references for acceptance criteria and the backlog.

### 3.1 Capture

- **FR-CAP-1** The assistant accepts text, voice notes, photos and PDFs, one or several per message.
- **FR-CAP-2** Voice notes are transcribed. The transcript is stored as evidence next to the original audio.
- **FR-CAP-3** Every document and audio file is stored as received, unchanged, and linked to the records derived from it.
- **FR-CAP-4** Non-financial inputs (e.g. a photo of a parking sign) get a conversational reply. They are not stored and not added to the unprocessed list.
- **FR-CAP-5** Password-protected PDFs are not opened. They go to the unprocessed list with the instruction to remove the password and resend.
- **FR-CAP-6** Bank or card statements are recognized but not processed in the MVP. The user is told, and the file goes to the unprocessed list with reason "statements not supported yet".

### 3.2 Extraction

- **FR-EXT-1** From a receipt or invoice the system extracts: merchant, date, total, payment method or card if printed, and each product line.
- **FR-EXT-2** Each product line keeps: original text as printed, quantity, unit price, line total, discount, and package size only when printed. Missing values stay empty, never guessed.
- **FR-EXT-3** A discount is attached to a product line only when the receipt makes the link unambiguous. Otherwise it is stored as a receipt-level discount.
- **FR-EXT-4** Fields that cannot be extracted reliably are marked pending, in every mode. The agent never invents a missing value. The rest of the document is registered normally. One pending field never blocks the whole document.
- **FR-EXT-5** Each movement gets a type. If the type is unclear (e.g. "twenty… yesterday"), the fragment becomes a review item instead of a registered movement.
- **FR-EXT-6** Account assignment priority: stated by the user → printed on the document → default account. The source used is recorded.
- **FR-EXT-7** Foreign-currency amounts are detected. The user chooses: convert (home-currency amount from the user; pending until given), drop, or keep the number as is. The choice is recorded. In Automatic Mode the agent chooses convert, leaves the amount pending until the user or a later document gives it, and reports it.

### 3.3 Duplicates and matching

- **FR-DUP-1** Before registering, every new movement is compared with existing records.
- **FR-DUP-2** A document already received (same file, or same merchant, date and total) is not registered again. The user is informed.
- **FR-DUP-3** **Exact match** = same amount, dates within ±1 day, and no conflicting merchant or account evidence. An exact match is linked as additional evidence of the existing movement, never registered twice. Unless the user explicitly confirms that is a separated record.
- **FR-DUP-4** Any other plausible match is **uncertain**. In Pilot Mode it becomes a review item with the candidates. In Automatic Mode the agent decides (link, or register separately), marks the result "decided by agent" and lists it in the completion report; the user can correct or undo it. This applies whatever the amount.
- **FR-DUP-5** Resending a partly processed input registers only the parts not yet registered.

### 3.4 Review queue

- **FR-REV-1** There is one review queue, shared by chat and dashboard. Resolving an item anywhere resolves it everywhere.
- **FR-REV-2** After processing, the chat shows a short summary, e.g. "Registered 28 expenses, 4 need your review".
- **FR-REV-3** Each item is an interactive card with its evidence (receipt region, transcript) and its options, including "none of these" where relevant.
- **FR-REV-4** The user may resolve an item in natural language. The agent turns it into a proposed change; the user confirms it. Natural language never commits on its own.
- **FR-REV-5** The user may ask for different candidates. The card is re-rendered; the previous version becomes read-only and marked outdated.
- **FR-REV-6** Bulk confirmation is allowed only for classification suggestions. Uncertain matches and uncertain values are confirmed one by one.
- **FR-REV-7** Items never expire. The pending count is always visible. When the user returns and items older than 7 days exist, the assistant mentions it once.

### 3.5 Classification and hints

- **FR-CLS-1** The app ships a standard catalog of categories and tags. The user can add, rename and remove entries.
- **FR-CLS-2** The agent may only assign authorized categories. It may propose a new one; it exists only after user approval.
- **FR-CLS-3** Classification applies to product lines when they exist, and to the movement when it has none. When product detail arrives later, product-level categories replace the movement-level one; the old value stays in history.
- **FR-CLS-4** Every confirmed classification, and every user statement like "Amazon is mostly home stuff" once confirmed, creates or updates a hint.
- **FR-CLS-5** A product is **hint-matched** only when the exact original product text was confirmed before. Merchant-level hints only produce suggestions.
- **FR-CLS-6** Hints never modify existing records. Changing or deleting a hint affects only future classifications. Reclassifying the past is an explicit edit.
- **FR-CLS-7** In Automatic Mode, hint-matched items are classified directly and marked "classified by agent". Items without a hint are also classified by the agent in Automatic Mode, marked the same way, and listed in the completion report. In Pilot Mode, all items become suggestions the user confirms, changes or rejects.
- **FR-CLS-8** Correcting an agent classification makes it user-confirmed and updates the hint.
- **FR-CLS-9** Products are never merged by name similarity. The agent may propose an equivalence group (e.g. "all my milk"); it exists only after confirmation and is reversible.

### 3.6 Movements, links and accounts

- **FR-MOV-1** Movement types: expense, refund, income, transfer, reimbursement. All can be registered by text or voice.
- **FR-MOV-2** A refund or reimbursement is a separate record linked to its original expense. The original stays unchanged.
- **FR-MOV-3** A reference like "the last dinner" with one clear candidate is linked per mode rules. Several candidates → review item in Pilot Mode; in Automatic Mode the agent decides and reports (FR-DUP-4).
- **FR-MOV-4** Spending figures are net by default: expense minus linked refunds and reimbursements. Gross is available on request.
- **FR-MOV-5** Transfers and income never count as spending.
- **FR-MOV-6** A transfer is between two of the user's accounts (e.g. ATM withdrawal = Main → Cash).
- **FR-MOV-7** The agent may propose new accounts (e.g. Cash the first time cash is mentioned). Accounts are created only by the user or after user approval, in every mode.
- **FR-MOV-8** The user sets one default account. Account balances are not shown in the MVP.

### 3.7 Autonomy modes

- **FR-MOD-1** The mode decides which operations the application makes available to the agent. Limits are enforced by the application, not by instructions.

| Capability | Planning | Pilot | Automatic |
| --- | --- | --- | --- |
| Read, query, chart, export | Yes | Yes | Yes |
| Controlled Python (read-only) | Yes | Yes | Yes |
| Propose changes | As a plan | Yes | Yes |
| Commit changes | No | Only after each approval | Yes, reported |
| Decide between uncertain candidates (matches, references, classifications) | No | No, user decides | Yes, marked "decided by agent" and reported |
| Invent values that were not readable | No | No | No |
| Create accounts or categories | No | After approval | After approval |
| Permanent deletion | No | No | No |

- **FR-MOD-2** A finished plan shows a decision card: switch to Automatic and execute · switch to Pilot and approve each step · keep refining · free-text answer.
- **FR-MOD-3** Approved plans run exactly as written. Before execution, each step is re-checked against current data; invalidated steps become review items, the rest proceed.
- **FR-MOD-4** A mode chosen on a plan card stays active until the user changes it.

* **FR-MOD-5** Every Automatic Mode run ends with a completion report: what was registered, linked, classified and changed, with agent decisions grouped and one tap to review or undo each.
* **FR-MOD-6** Switching from Automatic to Pilot does not reopen past agent decisions. The user can list and review them at any time.

### 3.8 Editing, history and undo

- **FR-EDT-1** Clear edit and delete requests are executed per mode rules. Ambiguous ones ("yesterday's lunch" with two candidates) become review items in Pilot Mode; in Automatic Mode the agent picks the most likely candidate and reports it.
- **FR-EDT-2** Normal deletion is a soft delete: the record leaves analyses and views but can be restored.
- **FR-EDT-3** Every change records: before and after values, time, actor (agent + mode, user via chat, user via dashboard), and the triggering message or document.
- **FR-EDT-4** Undo returns a record to a chosen earlier version, shown as a preview first.
- **FR-EDT-5** A change that affects linked records reports it ("this also unlinks a €20 reimbursement"). Undo restores the links.
- **FR-EDT-6** A bulk operation is one undoable action. Its completion message states records affected, total amount, how many were user-reviewed, and links removed.

### 3.9 Permanent deletion

- **FR-DEL-1** The user can permanently delete a document, a record, or the whole account.
- **FR-DEL-2** It always requires an explicit confirmation card warning that it cannot be undone, in every mode. The agent can prepare it but never execute it.
- **FR-DEL-3** Deleting a document offers: document only (records stay, without evidence) or document and its records.
- **FR-DEL-4** Deleted content is also removed from history; only a content-free trace remains.
- **FR-DEL-5** Before closing the account, the user is offered a full export.

### 3.10 Analysis

- **FR-ANA-1** Fixed operations: filter, group, sum, compare periods, rank, price history, chart, export (Excel).
- **FR-ANA-2** When fixed operations cannot answer, the agent may use controlled Python: read-only, no network, only the user's data, receiving data through the same rules as fixed operations.
- **FR-ANA-3** Custom calculations are labeled as such, explain method and assumptions in plain words, and show their code on request.
- **FR-ANA-4** All figures are computed by the application from stored data, never by the model.
- **FR-ANA-5** Answers use confirmed data only and disclose how many pending items could change the result. Format is free.
- **FR-ANA-6** Agent-classified items count the same as user-confirmed ones. Their source can be listed on request.
- **FR-ANA-7** Price comparisons can use any basis the user asks for. Default: paid unit price, with discounts only where clearly linked. The basis used is stated. Lines lacking required data are excluded and the exclusion is stated.
- **FR-ANA-8** Charts are produced when useful or requested, not for every answer.
- **FR-ANA-9** Chat and dashboard always show the same figure for the same question.

### 3.11 Dashboard

- **FR-DSH-1** The dashboard shows movements, products, categories, trends, history, the review queue and the unprocessed list.
- **FR-DSH-2** The user can add, edit and delete records with forms. These use the same operations, validation, duplicate detection, history and undo as the chat.
- **FR-DSH-3** The user's own dashboard edits need no mode approval.
- **FR-DSH-4** A classification changed in the dashboard updates hints like one changed in chat.
- **FR-DSH-5** Changes made in one interface update or mark outdated any related open cards in the other.

### 3.12 Onboarding and settings

- **FR-SET-1** No setup is required. Defaults: home currency from device locale, one account "Main" as default, standard catalog, Pilot Mode.
- **FR-SET-2** All settings can be changed later by chat or in settings: mode, default account, accounts, catalog, hints, home currency.
- **FR-SET-3** Changing the home currency does not convert existing amounts. If records exist, the user is warned first.

### 3.13 Processing failures

- **FR-ERR-1** Whatever is understood reliably is processed; only failed parts go to the unprocessed list.
- **FR-ERR-2** Each unprocessed item stores the original and the failure reason. It stays until the user retries, provides the data manually, or dismisses it.
- **FR-ERR-3** The user is always told what was and was not processed. Silent loss is not allowed.

## 4. Financial data model requirements

The model separates what was received (inputs, evidence) from what was concluded (movements, classifications), and records who concluded it. These are requirements on content and behavior, not a database design.

### 4.1 Entities

| Entity | Purpose | Must hold |
| --- | --- | --- |
| Settings | Per-user configuration | Home currency, default account, current mode |
| Account | Where money lives or is paid from | Name, kind (bank, card, cash, other), optional identifier (a user label or last 4 digits only), created by (user / approved proposal), active flag |
| Document | Every received input | Kind (text, voice, photo, PDF), received time, original content or file, content fingerprint, processing status |
| Evidence | Support for a record | Input reference, location in it (page, region, line, transcript span), extracted text as read |
| Movement | One money event | Type, date, amount in home currency, account, counter-account (transfers only), merchant, movement-level category (when no product lines), sources (see 4.2), lifecycle status |
| Item | One item of a receipt | Movement reference, original text, quantity, unit price, line total, linked discount, package size, category, sources, ¿tags?. |
| Receipt discount | Discount not tied to a line | Movement reference, amount, original text |
| Link | Relation between records | Kind (refund of, reimbursement of, extra evidence of), from, to, created by, active flag |
| Category / tag | Authorized classification | Name, parent, origin (standard / user), active flag |
| Equivalence group | User-confirmed product grouping | Name, member product texts, confirmation |
| Hint | Learned classification knowledge | Key (exact product text or merchant), suggested category, strength (exact / merchant), origin record, embeddings, last updated |
| Review item | Decision awaiting the user | Kind (uncertain match, pending field, classification, ambiguous request, foreign currency, account proposal), subject records, candidates, version, status |
| Unprocessed item | Failed input or part | Input reference, part (pages, segment), reason, status (open, retried, resolved manually, dismissed) |
| Plan | Planning Mode output | Ordered steps as structured operations, data version it was based on, status |
| Audit /Log | History of every write | Record, before, after, time, actor (agent + mode, user chat, user dashboard), trigger (message or input), operation group (for bulk undo) |

### 4.2 Field-level provenance

Every financially relevant field (amount, date, account, type, category, product values) carries:

- **Value status:** confirmed · pending · user-provided  · rejected .
- **Source:** extracted from document · stated by user · default (account) · classified by agent · user-confirmed.
- **Original reading:** the extracted text as read is never overwritten. Corrections are new values with history.

### 4.3 Invariants

- **INV-1** Every movement has exactly one type and one account; transfers also have a counter-account, and both accounts belong to the user.
- **INV-2** Analyses include only active (not soft-deleted) movements, and only fields whose status is confirmed or user-provided.
- **INV-3** Spending = active expenses minus their linked refunds and reimbursements. Transfers and income are never spending.
- **INV-4** A movement may have several evidence records. Duplicate evidence never creates a second movement.
- **INV-5** Every write, from agent or dashboard, goes through one operations layer that validates it and writes a change record. No other write path exists.
- **INV-6** Hints are read by classification only. No operation changes existing records because a hint changed.
- **INV-7** Categories assigned to any record exist in the authorized catalog at assignment time.
- **INV-8** Permanent deletion removes the content from records, evidence, inputs and change records; only a content-free trace remains.
- **INV-9** All amounts are stored in the home currency. A foreign amount awaiting conversion has a pending amount.

* **INV-10** Full card or account numbers are never stored. Numbers read from documents are reduced to their last 4 digits before storage, including in extracted text.

### 4.4 Extension readiness (bank statements)

These are required in the MVP even though statements are not processed yet, so the consolidation layer adds no structural change:

- Evidence supports a future kind "statement line" without changing movements.
- Account assignment source is stored on every movement, so defaulted assignments can be checked against statements later.
- Links are first-class and reversible, so statement lines can be linked to existing movements.
- Inputs already distinguish statements from receipts (FR-CAP-6).

## 5. MVP boundaries and assumptions

The MVP covers receipts, invoices, text and voice, with the full review, classification, history and analysis loop. Statements and multi-user features come later.

### 5.1 Deferred features

| Feature | Reason deferred |
| --- | --- |
| Bank statement consolidation layer | Largest source of complexity; designed as a later collaborative AI + user process |
| Statement coverage check for defaulted accounts | Depends on statements |
| Bank and card integrations | No external connections in scope |
| Account balances | Would drift without statements |
| Multi-currency accounts and reporting | Single home currency is enough for the MVP |
| Shared households and joint accounts | Strictly personal product |
| Password-protected PDFs | Security decision not yet taken |
| Inline value editing inside chat cards | Natural language correction covers it |
| Account inference from purchase history | Default account plus printed evidence is enough |

### 5.2 Accepted MVP risks

- A wrong default account is not caught automatically until statements are supported.
- A wrong bulk operation stays in effect until the user notices it; undo and the impact report are the only protection.
- Totals reflect only what the user sent.

### 5.3 Assumptions carried into this spec

These were proposed during discovery and not objected to. Each can be revisited.

- No external connections, including exchange rates.
- Account creation needs user approval in every mode.
- Exports are allowed in Planning Mode.
- Agent-classified items count equally in analyses.
- The non-financial-input and statement-handling behaviors in FR-CAP-4 and FR-CAP-6.

## 6. Non-functional requirements

Integrity and enforcement requirements are hard rules; performance targets are proposals to confirm before implementation.

| ID | Area | Requirement |
| --- | --- | --- |
| NFR-1 | Enforcement | Mode limits are enforced by the application: the agent receives only the operations its mode permits. A prompt can never unlock an operation. |
| NFR-2 | Single write path | Agent, dashboard and plan execution write only through one operations layer (INV-5). |
| NFR-3 | Atomicity | Processing one input either commits each derived record completely or not at all. Guaranteed with SQLite; best effort with CSV (each file replaced in one step, but a crash between files can leave them inconsistent, AD-13). |
| NFR-4 | Determinism | All figures come from application calculations over stored data. The same question on the same data gives the same number in chat and dashboard. |
| NFR-5 | Auditability | Every write has an audit entry (who, what, when, why). Entries are append-only, except content removed by permanent deletion. |
| NFR-6 | Privacy | Documents and audio are stored encrypted, visible only to their owner. Full card or account numbers are never stored (INV-10). |
| NFR-7 | Data portability | The user can export all their data (records, categories, hints, documents) at any time. |
| NFR-8 | Python isolation | Custom calculations run with no network, no write access, time and memory limits, and only the requesting user's data. |
| NFR-9 | Responsiveness (proposed) | A single receipt or voice note: acknowledgment under 2 s, completion report or review summary under 30 s. Fixed-operation answers under 5 s. |
| NFR-10 | Long inputs (proposed) | Long inputs report progress per stage (reading, extracting, matching); a failure on one page never blocks the others. |
| NFR-11 | Consistency across interfaces | A change in chat or dashboard is visible in the other within 2 s (proposed), and open cards it affects are updated or marked outdated. |
| NFR-12 | Traceability | Every registered value can be traced back to its evidence in at most two taps (record → evidence → page and the source text, or the photo). |
| NFR-13 | Language | The assistant answers in the user's language. Original document text is never translated in storage. |

## 7. User interaction flows

Every input ends in exactly one visible outcome: committed with a report, waiting in review, or in the unprocessed list.

&#91;embedded content: capture flow · 3 modes, 1 failure path\]

The mode decides who resolves uncertainty; it never changes what is extracted or how it is validated.

**Other main flows**

1. **Ask a question.** User asks → agent picks fixed operations (or controlled Python) → application computes → agent answers with the confirmed figure, pending count and basis used → chart only if useful or asked.
2. **Correct something.** User says "the milk was 1.29" or edits in the dashboard → change validated → Pilot: confirmation card; Automatic or dashboard: applied → audit entry, undo available, affected cards marked outdated.
3. **Resolve the queue.** Summary shows pending count → user opens cards in chat or dashboard → picks an option, answers in words, or bulk-confirms classification suggestions → resolution committed and hints updated.
4. **Plan.** In Planning Mode the user asks or sends input → agent reads and analyses only → plan card → Automatic, Pilot, keep refining, or free text → approved steps re-validated and executed.
5. **Delete permanently.** User asks → agent prepares a confirmation card with what will be removed → user confirms in the interface → content removed everywhere, content-free trace kept.

## 8. Agent capabilities and tool responsibilities

The MVP needs one conversational agent plus deterministic application services; no additional agents are justified yet. The agent interprets and explains; the application calculates, matches, validates and commits.

### 8.1 Responsibilities

| Component | Kind | Does | Never does |
| --- | --- | --- | --- |
| Assistant agent | LLM | Understands messages, chooses tools, resolves references ("the last dinner"), decides between candidates in Automatic Mode, writes reports and answers | Arithmetic for figures, writes outside tools, invents unreadable values |
| Extraction | LLM / vision + transcription | Turns a document or audio into candidate records with per-field confidence and evidence locations | Commits anything; assigns categories |
| Matching | Deterministic | Applies duplicate and exact-match rules (FR-DUP-2, FR-DUP-3); returns candidates for uncertain cases | Decides uncertain matches |
| Hint lookup | Deterministic (+ similarity search for suggestions) | Returns exact hint matches and similar-item suggestions | Changes existing records |
| Operations layer | Deterministic | Validates, commits, writes audit entries, performs undo and permanent deletion | Accepts writes from anywhere else |
| Review queue | Deterministic | Stores review items, versions cards, marks outdated ones | Resolves items without a user action |
| Query engine | Deterministic | Fixed operations: filter, group, sum, compare, rank, price history, export, chart data | Includes pending or soft-deleted data |
| Python sandbox | Isolated runtime | Custom calculations over data provided by the query engine | Writes, network access |
| Plan executor | Deterministic | Re-validates and runs approved plan steps exactly as written | Re-reasons or alters steps |

### 8.2 Tools exposed to the agent, by mode

| Tool group | Examples | Planning | Pilot | Automatic |
| --- | --- | --- | --- | --- |
| Read | query, aggregate, price history, get evidence, list review items, list agent decisions | Yes | Yes | Yes |
| Analyse | chart, export, run Python | Yes | Yes | Yes |
| Extract | process document, transcribe | Yes, results go into the plan | Yes | Yes |
| Plan | submit plan | Yes | No | No |
| Write | register, link, classify, edit, soft-delete, undo | No | Yes, but each call creates a review item; the user's approval commits it | Yes, commits and adds to the completion report |
| Propose structure | propose account, propose category, propose equivalence group | No | Yes | Yes (always creates a review item) |
| Prepare permanent deletion | prepare deletion card | No | Yes | Yes (execution only from the user's confirmation in the UI) |

Review resolutions, plan approvals and permanent deletions are **user actions in the interface**, not agent tools. The agent can prepare them but cannot trigger them.

### 8.3 When to add agents later

Add a specialized agent only when a concrete workload needs separate context or parallelism. The first likely candidate is the statement consolidation layer, where a long statement must be reconciled line by line.

## 9. Error handling and validation rules

Every failure is reported to the user and leaves the data either unchanged or correctly marked; no failure may silently lose or invent information.

### 9.1 Input and extraction failures

| Situation | Pilot | Automatic | Always |
| --- | --- | --- | --- |
| Whole input unreadable (blurry photo, noise) | Unprocessed item | Unprocessed item | Original stored, reason given, retry or manual entry offered |
| Part of input fails (pages 9–12) | Rest processed; failed part → unprocessed | Same | Resend processes only missing parts |
| Single field unreadable (one price) | Pending field, review item | Pending field, in report | Never guessed; excluded from dependent analyses |
| Movement type unclear ("twenty… yesterday") | Review item | Review item | Not registered until the type is known |
| Foreign currency detected | Review item: convert / drop / keep | Convert with pending amount, reported | Original amount visible in evidence |
| Password-protected PDF | Unprocessed | Unprocessed | Message: remove password and resend |
| Bank statement | Unprocessed ("not supported yet") | Same | Kept for the future consolidation layer |
| Non-financial input | Conversational reply | Same | Not stored |

### 9.2 Matching and reference ambiguity

| Situation | Pilot | Automatic |
| --- | --- | --- |
| Same document received again | Not registered, user informed | Same |
| Exact match with existing record | Link proposed | Linked, reported |
| Exact match, but user says it's a separate purchase | Registered separately, override recorded | Same |
| Uncertain match | Review item with candidates | Agent decides, marked "decided by agent", reported |
| Ambiguous reference ("the last dinner", "yesterday's lunch") | Review item | Most likely candidate, reported |
| Reference with no candidate | Agent asks the user | Agent asks the user |

### 9.3 Validation rules (all modes, enforced by the operations layer)

- **VAL-1** Amounts are non-zero. Expenses and refunds are stored as positive values; the type defines direction.
- **VAL-2** A refund or reimbursement linked to an expense cannot exceed that expense's amount without user confirmation.
- **VAL-3** Dates in the future, or more than 1 year in the past, require confirmation (proposed thresholds).
- **VAL-4** Item line totals that do not add up to the receipt total (allowing for receipt discounts) mark the receipt total as a review item; items are still registered.
- **VAL-5** Categories, accounts and equivalence groups must exist and be active at write time.
- **VAL-6** A transfer's two accounts must be different accounts of the same user.
- **VAL-7** Writes that fail validation are rejected whole, with the reason, and nothing is committed.

### 9.4 Operational failures

- **OPS-1** If processing stops midway, records already committed stay and are reported; the rest becomes unprocessed. Nothing is committed half-way (NFR-3).
- **OPS-2** If a plan step fails during execution, later steps that depend on it are skipped and listed; independent steps continue.
- **OPS-3** Undo that conflicts with permanently deleted data fails whole, with a clear explanation.
- **OPS-4** Acting on an outdated card is refused; the current version of the card is shown instead.

## 10. MVP prioritized backlog

Build the trustworthy core first (data model, single write path, Pilot Mode), then automation, then analysis depth. Each epic ends in something a user can try.

| # | Epic | Delivers | Requirements | Depends on |
| --- | --- | --- | --- | --- |
| 1 | Core data model and operations layer | Entities, provenance, validation, audit log, soft delete, undo | §4, FR-EDT-1–6, VAL-1–7, NFR-2–5 | — |
| 2 | Chat shell and text capture | Chat, text expenses/income/transfers, default account "Main", zero-setup defaults | FR-CAP-1, FR-MOV-1–8, FR-SET-1–3 | 1 |
| 3 | Pilot Mode and review queue | Interactive cards, approve/reject, options, natural-language resolution, outdated cards | FR-REV-1–7, FR-MOD-1 (Pilot) | 1, 2 |
| 4 | Receipt and invoice extraction | Photos and PDFs → movements and items, pending fields, discounts, evidence regions, card number masking | FR-EXT-1–7, FR-CAP-3, INV-10 | 3 |
| 5 | Duplicates and links | Duplicate detection, exact matching, refunds and reimbursements linked | FR-DUP-1–5, FR-MOV-2–4 | 4 |
| 6 | Categories and hints | Catalog, suggestions, bulk confirm, hints, equivalence groups | FR-CLS-1–9 | 4 |
| 7 | Fixed analysis | Spending queries, comparisons, rankings, price history, charts, Excel export | FR-ANA-1, FR-ANA-4–9 | 5, 6 |
| 8 | Voice notes and failures | Transcription, unprocessed list, partial processing, non-financial and unsupported inputs | FR-CAP-2, FR-CAP-4–6, FR-ERR-1–3 | 4 |
| 9 | Automatic Mode | Agent decisions, completion reports, "decided by agent" listing | FR-MOD-1, FR-MOD-5–6, FR-DUP-4, FR-CLS-7 | 5, 6 |
| 10 | Planning Mode | Read-only tools, plans, plan approval card, re-validation | FR-MOD-2–4 | 9 |
| 11 | Dashboard | Views, review queue, forms through the operations layer | FR-DSH-1–5 | 7 |
| 12 | Controlled Python | Sandbox, custom calculations, method disclosure | FR-ANA-2–3, NFR-8 | 7 |
| 13 | Permanent deletion and export | Deletion cards, history scrubbing, full export, account closure | FR-DEL-1–5, NFR-7 | 1 |

**Release cut.** Epics 1–8 form a usable Pilot-only product. Epics 9–13 complete the MVP as specified.

## 11. Acceptance criteria

Each main workflow passes when every scenario below holds. Amounts are in the home currency (EUR in examples).

### AC-1 Receipt capture (Pilot)

- **Given** Pilot Mode and a readable receipt with 18 items, **when** the user sends its photo, **then** nothing is committed, the chat shows a summary and review cards, and approving them registers one movement with 18 items, each linked to its receipt region.
- **Given** one item price is unreadable, **then** that price is pending, the other 17 items and the total are proposed normally, and food totals exclude the pending item and say so.
- **Given** the receipt prints "VISA \*\*\*\*1234", **then** only "1234" is stored and the matching account is proposed instead of the default.

### AC-2 Receipt capture (Automatic)

- **Given** Automatic Mode and the same receipt, **when** it is sent, **then** the movement and items are committed and a completion report lists what was registered, classified by hint, classified by agent judgment, and still pending.
- **Given** an item was classified by the agent, **when** the user changes its category, **then** it becomes user-confirmed and the hint for that exact text is updated.

### AC-3 Duplicates

- **Given** a receipt already registered, **when** the same photo is sent again, **then** nothing new is registered and the user is told it is a duplicate.
- **Given** a voice note "lunch 12 euros" yesterday, **when** a €12.00 receipt dated yesterday arrives, **then** it is linked as evidence of the same movement (Automatic) or proposed as such (Pilot); there is still one €12 expense.
- **Given** the user says "those are two different lunches", **then** both are kept as separate movements and the override is in the audit log.
- **Given** Pilot Mode and a €12.50 receipt vs an existing €12 voice note, **then** a review card offers: same purchase · separate purchase. In Automatic Mode the agent decides and the report shows "decided by agent" with an undo option.

### AC-4 Reimbursement

- **Given** a €40 dinner registered, **when** the user says "a friend paid me 20 for the last dinner", **then** a €20 reimbursement linked to that dinner exists, the dinner still shows €40, and "dinner spending" answers €20 net (gross €40 on request).
- **Given** two dinners last weekend, **then** Pilot shows a card with both; Automatic links the most recent and reports it.

### AC-5 Transfers and accounts

- **Given** the user says "took 100 from the ATM" and no Cash account exists, **then** a review card proposes creating Cash (in every mode); after approval, a €100 transfer Main → Cash is registered and spending totals do not change.

### AC-6 Edit, undo and bulk

- **Given** Automatic Mode, **when** the user says "delete everything from March", **then** matching records are soft-deleted as one operation and the report states count, total amount, user-reviewed count and links removed.
- **When** the user taps undo on that report, **then** every record and link is restored exactly.
- **Given** a record edited twice, **when** the user undoes to the first version, **then** a preview shows the result before it is applied.

### AC-7 Permanent deletion

- **When** the user asks to permanently delete a photo of their ID, **then** a confirmation card warns it cannot be undone; nothing happens until the user confirms in the interface; afterwards the file, its extracted text and its audit content are gone, leaving only a content-free trace.
- **Given** any mode, **then** the agent has no tool that can execute permanent deletion.

### AC-8 Planning Mode

- **Given** Planning Mode, **when** the user sends a receipt, **then** nothing is written and a plan card offers: Automatic · Pilot · keep refining · free text.
- **Given** a plan whose step refers to a record changed since, **when** it is approved, **then** that step becomes a review item and the others run unchanged.
- **Given** Planning Mode, **then** no write tool is available to the agent, regardless of the prompt.

### AC-9 Analysis

- **When** the user asks "how much did I spend on food this month?" with 3 pending items, **then** the answer gives the confirmed figure and states that 3 pending items could change it; the dashboard shows the same figure.
- **When** a question needs custom Python, **then** the answer is labeled as a custom calculation, explains its method, and the code is shown on request; the calculation cannot write data.
- **When** the user asks for price evolution of a product without naming a basis, **then** the default basis is used and stated, and purchases lacking needed data are excluded and counted.

### AC-10 Failures

- **Given** a 12-page PDF where pages 9–12 fail, **then** pages 1–8 are registered, pages 9–12 are in the unprocessed list with the reason, and resending the full PDF registers only pages 9–12.
- **Given** a bank statement PDF, **then** the user is told statements are not supported yet and the file appears in the unprocessed list.

### AC-11 Dashboard

- **When** the user edits an amount in the dashboard, **then** the change is validated, logged with source "dashboard", reflected in chat within 2 s, and any open chat card about that record is marked outdated.

## 12. Architecture

A self-hosted, single-owner app in two Docker Compose containers: a React frontend and a Python backend built around ports and adapters, so storage, LLM providers and the document reader can be swapped without touching the domain.

### 12.1 Decision record

| ID | Area | Decision | Consequence |
| --- | --- | --- | --- |
| AD-1 | Frontend | Lightweight responsive React + TypeScript, pnpm | One client for chat, cards and dashboard |
| AD-2 | Backend | Python, FastAPI | Hosts the operations layer, the only write path |
| AD-3 | Agents | LangGraph, modular components | Tools bound per mode at graph build time (NFR-1) |
| AD-4 | Persistence | Repository port; CSV adapter default, SQLite recommended; no external DB service | Domain never knows the store |
| AD-5 | Files | `IStorageProvider`: local disk or MinIO | Originals, audio, exports |
| AD-6 | LLM | Ports split by capability: agent, vision, transcription, embeddings; OpenAI, Claude or local each | One provider per capability |
| AD-7 | Reading documents | docingest library, reused | Wrapped by the `IDocumentParser` adapter |
| AD-8 | Reference | Knowledge base module as a source of ideas | Not reviewed yet |
| AD-9 | Packaging | Docker + Docker Compose: backend and frontend containers | Reproducible setup |
| AD-10 | Configuration | Providers and keys entered in app settings | Keys encrypted, never sent to the browser |
| AD-11 | Testing | Tests proposed when they matter, approved by the owner; unit and integration tests once the app takes shape | Acceptance criteria (§11) guide manual checks until then |
| AD-12 | Deployment | Self-hosted, one owner per instance | No multi-tenant isolation |
| AD-13 | CSV crash handling | Lock for concurrency; each file replaced in one step; single worker in CSV mode | Cross-file inconsistency on crash is an accepted CSV risk |
| AD-14 | Custom Python | Backend subprocess as an unprivileged `sandbox` OS user with no access to data or keys; CPU, memory, time limits | No extra container |
| AD-15 | Client–server | REST for actions and queries; one SSE stream per session for tokens, progress and change events | Meets NFR-10, NFR-11 |
| AD-16 | Approvals | Review items and plans are persisted data; option taps go via REST to the operations layer; no graph interrupts | Queue survives restarts and works from the dashboard |
| AD-17 | Authentication | Owner password, always; persistent revocable sessions | All endpoints and SSE require a session |
| AD-18 | HTTPS | Owner's responsibility, documented | App degrades on insecure connections (A23) |
| AD-19 | Reading layer | docingest for PDFs and office documents, then LLM financial extraction with a fixed schema and deterministic checks | Pending = unreadable or failing checks |
| AD-20 | Photos | Vision model reads photos directly into the schema | No vision provider → photo goes to unprocessed |
| AD-21 | Observability | Logs hold events, timings, errors and token usage and cost per capability, never content; optional local debug tracing with automatic expiry | Debug traces included in permanent deletion |

### 12.2 Containers and volumes

| Container | Runs | Holds |
| --- | --- | --- |
| `frontend` | Static React build served over HTTP | No user data |
| `backend` | FastAPI app, LangGraph graphs, docingest with its models baked into the image, the `sandbox` OS user | Mounts the `data` volume (CSV or SQLite, settings) and the `files` volume (local storage); the secret key lives in `data` readable only by the backend user |
| `minio` (optional) | Object storage | Used only when the owner selects MinIO |

### 12.3 Backend layers

| Layer | Contents | May depend on |
| --- | --- | --- |
| Domain | Movements, items, accounts, links, categories, hints, review items, plans, audit; validation rules and invariants | Nothing |
| Application | Operations layer, query engine, plan executor, review resolution, permanent deletion, export | Domain, ports |
| Agents | Ingestion pipeline graph, assistant agent graph, mode-based tool binding, tools as thin wrappers over application services | Application, LLM ports |
| API | REST routers, SSE event bus, authentication, instance setup | Application |
| Adapters | Implementations of the ports below | Ports |

Agents never use repositories directly: every write goes through the operations layer and every figure through the query engine.

### 12.4 Ports and MVP adapters

| Port | Purpose | MVP adapters |
| --- | --- | --- |
| `IRepository` (per aggregate) | Persist domain records and audit entries | CSV, SQLite |
| `IStorageProvider` | Store originals, audio, exports | Local disk, MinIO |
| `IDocumentParser` | File → ordered artifacts + quality report | docingest |
| `IAgentLLM` | Conversation and tool calling | OpenAI, Claude, local |
| `IVisionLLM` | Photo → financial schema | OpenAI, Claude, local |
| `ITranscriber` | Audio → text | OpenAI, local |
| `IEmbedder` | Similar-item search for hint suggestions | OpenAI, local |
| `ISandbox` | Run generated Python safely | Subprocess as `sandbox` user |
| `ISecretStore` | Encrypt and read provider keys | Encrypted file in the data volume |

### 12.5 Ingestion pipeline

1. Store the original through `IStorageProvider`; compute its fingerprint (docingest `sha256` for files).
2. Route by input kind: PDF or office document → docingest; photo → vision model; voice → transcriber; text → as is.
3. Mask card and account numbers in all extracted text (INV-10).
4. Financial extraction: the LLM fills a fixed schema (document type, merchant, date, total, items, discounts, payment evidence), returning unreadable fields as empty and quoting the source text for each value.
5. Deterministic checks: totals vs items (VAL-4), date and amount parsing, foreign currency detection. Failures become pending fields.
6. Pages or parts reported as failed go to the unprocessed list.
7. Matching (duplicates, exact and uncertain matches) and hint lookup.
8. Mode hand-off: commit with report (Automatic), review items (Pilot), plan (Planning).

### 12.6 API surface

- **REST groups:** auth, setup, settings, messages (send text or upload), movements, items, accounts, categories, hints, review items (resolve), plans (decide), unprocessed items, history and undo, analysis and export, permanent deletion.
- **SSE events:** agent message tokens, processing progress per stage, record changed, card outdated, review count changed, report ready.

### 12.7 Setup and configuration

- **Instance setup** (once, first launch): owner password, then provider and key or local endpoint per capability. One key may fill all four. A capability left empty disables only its input type, with a clear message.
- **Product onboarding** stays zero-setup (R30).
- The setup screen states which provider receives photos and documents (A24).

### 12.8 Architecture assumptions

- **A21** Generated Python must pass an import allowlist (e.g. pandas, numpy, math, statistics, datetime) before running.
- **A22** Instance setup is separate from product onboarding.
- **A23** On an insecure connection, in-app voice recording is replaced by audio upload with a hint.
- **A24** Photos sent to a cloud vision provider leave the instance unmasked; the owner is told at setup.

### 12.9 Architecture at a glance

&#91;embedded content: architecture at a glance · 2 containers, 5 layers\]

Agents call application services as tools; only the application layer writes, and only adapters touch disks, providers or MinIO.
