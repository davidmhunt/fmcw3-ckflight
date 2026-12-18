# Brief for an agent that carries out a domain directive (`docs/lane-brief.md`)

Given to every agent (Claude or Antigravity) that carries out a `brd-*` or `dep-*` directive, in a lane or in series. The
checks below are run by tools, so a step skipped fails a command. Decided with the user on 2026-12-18 (`brd-14`).

## Read first
`CLAUDE.md`, the directive (goal, steps, "Out of scope", Rules), `docs/analysis-rubric.md`, and `MANUAL.md` for the tools you
run. Run everything through `./run` (in a lane, `./run` works as usual; `lane.py` itself runs `./run --native`).

## What you may change
Only what the directive names. In a lane, only what `PLAN.md` §5 Step 4 "Lanes" lets a lane change. Anything else (tools,
tests outside the domain, `PLAN.md`, `STATUS.md`) is changed in the main checkout after landing, not by you. Never edit the
directive's Status or Log, and never add, drop or reword an evaluation.

## Checks that fail your work
- **Step commits.** Each step of the directive has at least one commit whose subject starts `<id> step N` and whose message
  carries the trailer line `Directive: <id>`. A step that changes no files gets an empty commit (`git commit --allow-empty`).
  `tools/steps.py --check <id> [--ref lane/<id>]`. `lane.py land` refuses a lane that fails it.
- **Lane gate.** `lane.py check <id>`: your files are your own, and in the lane the domain's `analyze.py --check
  --breadth-only --strict-numbers`, its tests and `evaluations.py --check <domain>` pass. The one failure it lets through is a
  new finding of your prefix that no evaluation names yet. It prints these as the landing to-do.
- **Tests** (`analysis/<domain>/tests/`). Every `models/*.py` is imported by a test. Every evaluation of the domain has one
  test marked `@pytest.mark.handcheck("<EVAL-ID>")` that uses nothing from the domain's `models` (a hand calculation from
  datasheet and netlist values). No test asserts on card layout or on the wording of a finding. About 15 to 30 tests per
  domain is a guide, not a limit.
  `analysis/<domain>/tests/` has an `__init__.py`, and a test imports its domain as `analysis.<domain>.<module>`, never
  by a bare name such as `import survey`, so the whole suite runs in one process.
- **Findings** (`spec/findings.yaml`). A finding carries `sources:`, a list of typed entries, each resolving to something that
  exists: `{netlist: "R12" | "U30.A5" | "<net>"}`, `{datasheet: "<manifest id>", page: N}`,
  `{firmware: "<path under spec/firmware/>", line: N | "N-M"}`, `{model: "analysis/<domain>/models/<file>.py", row: "<row id>"}`.
  A finding on a net U30 is on also carries `as_built: {state: "<one sentence>", firmware: "<path>", line: N | "N-M"}` saying
  what the as-built firmware does on that pin. `tests/test_findings.py` runs the check.
- **Reports.** Every build and every `--check` of the cardkit report fails when an evaluation has no card, text does not fit its
  box, a font is below the minimum, or a table cell is cut (`tools/cardkit/report_checks.py`). Build the report and read the
  errors; they name the card.
- **Audit.** `analysis/<domain>/audit.yaml` holds the record of two reviews (see Reviews). `tools/audit.py --check <domain>`.
  Keys: `directive`, `date`, `auditor`, `evaluations` (every evaluation of the domain, each `{checked, result: pass|fixed|finding}`), `reviews` (each `reviewer`, `focus: numbers|steps`, `round: 1|2`,
  `sampled: [{row, claimed, rederived, source}]`; round 2 adds `rechecked`), `gaps` (each `id`, `class: number|rating|source|evidence|cosmetic`,
  `found_by`, `fixed_in`, `note`).

Domains finished before these checks (`spec/gates.yaml`) are skipped by the test, finding and audit guards.

## How to work
- About 60 tool calls per agent. Split a step that is bigger, and give each part its own commit.
- The cards step runs on the mid-tier model.
- Never trim an analysis to save time. An analysis may take 10 minutes or more.
- Commit as you finish each step, not at the end. Until every step has its commit, the whole suite (`pytest -q`) fails on
  the step guard for the running directive; that is the guard working. Run the domain's own tests while you draft.
- Before `friday finish`, run `tools/audit.py --check <domain>`: the audit record must exist and be valid.

## Reviews
One round of two independent read-only reviewers with different focus: one traces numbers to their sources, the other checks
steps, acceptance and the report. Fixes are limited to numbers, ratings, sources and missing evidence. A second round runs only
when a number, rating or source gap was found, and rechecks those gaps. A cosmetic report gap goes to a cardkit note
(`runs/<id>/notes.md`), not into the domain.

## Cost
At finish, run `./run uv run python tools/usage.py <id> --record`. It reads the Claude Code session transcripts of the machine
it runs on and says so when there are none.

## What to hand back
- The commit list (`friday commits <id>`), one or more per step.
- The output of the checks above.
- The unlinked findings that `lane.py check` printed as the landing to-do.
- Anything not done, and why.
