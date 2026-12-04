# Decisions log

Append a row whenever the owner decides something the spec did not cover, or changes a decision. Newest at the bottom. Entries here win over older text elsewhere in `docs/spec/` (README "Precedence").

| Date | ID | Decision | Affects |
| --- | --- | --- | --- |
| 2026-12-04 | DL-1 | Handoff package created from the requirements doc (sections 1–12) and the architecture decisions AD-1 to AD-21. | all |

## Proposed values awaiting the owner's confirmation

These were set by the handoff package to make the spec implementable. They are settings with these defaults; confirm or change them before the epic that uses them.

| Item | Proposed default | Where | Epic |
| --- | --- | --- | --- |
| Uncertain match window | Amount within 10% or 2.00 (larger), dates within 3 days | operations.md §4 | 5 |
| Text resend detection | Identical normalized text within 10 minutes | operations.md §4 | 5 |
| Date check thresholds (VAL-3) | Future dates, or older than 365 days → `date_check` review item | operations.md §3 | 1 |
| Session lifetime | 90 days, sliding | architecture.md §5 | 2 |
| Sandbox limits | CPU 10 s, memory 512 MB, wall 20 s; import allowlist as listed | architecture.md §6 | 12 |
| Max PDF pages | 30 | ports.md | 4 |
| Debug tracing expiry | 7 days | architecture.md §7 | 2 |
| Performance targets | NFR-9 to NFR-11 as written | requirements.md §6 | all |
