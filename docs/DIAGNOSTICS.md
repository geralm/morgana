# Anonymous usage details

What a Morgana server sends to the Morgana team when, in **Settings › Support and feedback**, the owner sends feedback with **Include anonymous usage details** ticked. The box starts unticked. Nothing is sent without it, and nothing is ever sent without pressing Send (DL-178).

**Never included:** message text, document content, amounts, names of shops, accounts or categories, dates of records, email addresses, keys, server addresses or any id. No id means two reports from one server cannot be linked.

Before sending, **Show exactly what will be sent** displays the JSON below, filled in with real values.

## Fields (schema 1)

The figures cover the last `days` days. `*` stands for a name from a fixed list, such as a document kind or a reason code. It is never free text.

| Field | What it is |
| --- | --- |
| `schema` | Version of this list: `1` |
| `days` | The period covered: `30` |
| `app.version` | Morgana's version |
| `app.language` | The language the app is shown in |
| `app.mode` | `planning`, `pilot` or `automatic` |
| `providers.*.provider` | The AI provider per job (`agent`, `vision`, `transcription`, `embeddings`), e.g. `openai`, `local` |
| `providers.*.model` | The model name set for that job |
| `turns.total` | Replies in the period |
| `turns.by_outcome.*` | Replies by how they ended: `ok` or a failure code |
| `turns.failures_by_reason.*` | Provider failures by cause, e.g. `no_credit`, `key_refused` |
| `turns.duration_ms.median` | Typical reply time, in milliseconds |
| `turns.duration_ms.p90` | 9 replies in 10 were faster than this |
| `turns.steps.*` | How often each step ran: `thinking`, `looking_up`, `analysing`… |
| `turns.tokens_in.total` | Tokens sent to the AI provider |
| `turns.tokens_in.median` | Per reply |
| `turns.tokens_out.total` | Tokens received from the AI provider |
| `turns.tokens_out.median` | Per reply |
| `ratings.helpful` | 👍 given |
| `ratings.not_helpful` | 👎 given |
| `ratings.not_helpful_by_reason.*` | 👎 by reason: `wrong_figure`, `misread_document`, `did_not_understand`, `too_slow`, `other` |
| `ratings.rated[].rating` | Each rated reply, up to 50 of the latest: `1` or `-1` |
| `ratings.rated[].reason` | Its reason, if any |
| `ratings.rated[].outcome` | How that reply ended |
| `ratings.rated[].steps` | The steps it ran |
| `ratings.rated[].duration_ms` | Its time |
| `ratings.rated[].tokens_in` | Its tokens sent |
| `ratings.rated[].tokens_out` | Its tokens received |
| `ratings.rated[].cards` | Review cards it opened |
| `documents.total` | Files and texts received |
| `documents.by_kind.*` | By kind: `photo`, `pdf`, `voice`, `text`, `office` |
| `documents.by_type.*` | By what they were: `receipt`, `invoice`, `statement`… |
| `documents.by_status.*` | By result: `processed`, `partial`, `failed`… |
| `documents.unprocessed_by_reason.*` | Parts that could not be read, by reason code |
| `review.opened` | Review cards opened |
| `review.by_kind.*` | By kind of card |
| `review.by_status.*` | `open`, `resolved`, `dismissed` |

## Changing this list

- **A new field** must be added to this table in the same change. A test fails if a sent field is missing here.
- **A new kind of data** (anything beyond counts, times and fixed names) needs `schema: 2`, a new Terms of Use version, and the relay's approval of the new schema.
