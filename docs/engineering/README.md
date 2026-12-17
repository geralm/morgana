# Engineering docs

The living docs: they describe the system as it is now and change with the code (DL-167).

| File | What it holds | Changes when |
| --- | --- | --- |
| `workflow.md` | How a change moves from request to report: plan, checkpoints, verification, git | The way of working changes |
| `conventions.md` | Classes with one responsibility, the `Result` pattern, naming | A convention is decided |
| `architecture.md` | Where things live, how they connect, the target of the port | A module's responsibility or dependencies change |

## Precedence

1. `docs/spec/decisions-log.md`: newest entry wins.
2. `docs/engineering/`: wins over `docs/spec/` where they differ.
3. `docs/spec/`: the MVP specification. It is a record: only appended to, through the decisions log.

`docs/spec/requirements.md` still defines product behavior. A decision that changes behavior is a new DL entry, never an edit of the requirements.

## Keeping them true

- A change that moves a responsibility or a dependency updates `architecture.md` in the same commit.
- A new convention is logged as a DL entry first, then written into `conventions.md`.
- Report any disagreement between these docs and the code to the owner.
