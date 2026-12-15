# docs/history

Superseded plans, audits and notes, plus the friday goals and directives that are finished, superseded or shelved.
They are kept as the record and are not edited, except for links that a move would break.

## Goals in `goals/` (directives in `directives/`, found by their `Goal:` line)

| Goal | State | Why it is here |
|---|---|---|
| `foundation` | done | Repo layout, environment and report pipeline built |
| `parts` | done | BOM, availability and datasheets finished |
| `rf-review` | done | RF level plan and impedance review finished |
| `analysis-audit` | done | Finished analyses brought up to the 2026-12-08 audit |
| `analysis` | superseded 2026-12-14 | Replaced by the reset plan (`analysis-breadth`, `analysis-depth`) |
| `layout-review` | superseded 2026-12-14 | Replaced by the reset plan (`brd-07` layout) |
| `rx1-shelved` | shelved 2026-12-08 | 1-RX board on hold; work goes to the 2-RX only |

To bring a shelved goal back, `git mv` its file to `docs/goals/` and its directives (the files whose `Goal:` line names
it) to `docs/directives/`, then run `friday check`.

## Archived plans, audits and snapshots

- [`PLAN-2026-12-13.md`](PLAN-2026-12-13.md): pre-reset plan superseded by `PLAN.md` (2026-12-14).
- [`pre-reset-status-2026-12-14.md`](pre-reset-status-2026-12-14.md): pre-reset `STATUS.md` summary (`ana-01`..`ana-05` headlines and 2026-12-01..2026-12-08 decision log).
- `analysis-audit-2026-12-08.md`, `analysis-audit-2026-12-12.md`: pre-reset analysis audit records.
