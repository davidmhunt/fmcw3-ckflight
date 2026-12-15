# brd-11: system, convergence sweep, compliance and the ranked Depth Backlog
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Accept: user
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers --no-placeholders system && ./run uv run python tools/evaluations.py --check --complete --audits && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/system/tests -q
Hardware: none

## Goal
`analysis/system/`, built from an empty folder, closes Step 4: every domain rebuilt together with no placeholder
and no `archive/`, the board judged against REQ-01 to REQ-11, the findings reconciled, and the Depth Backlog ranked.
It holds when the five evaluations below each have a result in `coverage.yaml`, `tools/evaluations.py` finds no
planned evaluation without a result and no domain without its audit, and the user has accepted the ranked backlog
and the deep-dive list that Step 5 is planned from.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: every domain's hand-over. Requirements: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11. Creates: `spec/board_parameters.yaml`.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| SYS-01 | Convergence sweep with no placeholders and with `archive/` absent, cross-domain consistency, re-audit of changed results | `analyze.py --all` in a checkout without `archive/` | datasheet | - |
| SYS-02 | Requirement compliance and the board parameter sheet | published hand-overs | datasheet | - |
| SYS-03 | Findings reconciled, one severity per consequence, Depth Backlog ranked | findings register | datasheet | I5 |
| SYS-04 | Every part and net is in at least one domain's coverage, or excluded with a reason | union of every domain's coverage, through `analysis/index.yaml` | datasheet | - |
| SYS-05 | Firmware extracts against the firmware commit they came from | file comparison | datasheet | - |
<!-- evaluations:end -->

## Steps
1. Ask the user first for what `PLAN.md` §7 needs before this directive: the link-budget placeholders (TX-to-RX
   isolation, 40 dB today; antenna gain and VSWR; target RCS and range; chirp duration; spur limit; channel
   phase-match requirement) and the regulatory position for 5.60 to 5.90 GHz at 24.4 dBm, which reaches outside the
   5.725 to 5.875 GHz band of `spec/regulatory.md`. Record each answer, dated, in `spec/targets.yaml`,
   `spec/limits.yaml` or `spec/regulatory.md`, in a commit of its own. What the user keeps open stays a planning
   assumption under the §7 fallback, and every row resting on it says so.
2. Before the sweep, because a later change makes results stale: extend `tools/analyze.py` to list each domain's
   covered and excluded parts and nets in `analysis/index.yaml`, so that `system` reads coverage without opening a
   sibling folder (Rule 1). Add its test and its `MANUAL.md` line.
3. [heavy] SYS-01: the convergence sweep in a checkout without `archive/`. Add a detached worktree at
   `.lanes/brd-11-sweep`, delete `archive/` there without committing, copy in the gitignored inputs `tools/lane.py`
   carries (`datasheets/files`, `docs/references/files`), and run `./run uv run python tools/analyze.py --all
   --no-placeholders` there, in the background. Name in `runs/brd-11/notes.md` every domain that fails there or whose
   results or row statuses differ from the main checkout; rebuild each in the main checkout, triage it again and audit
   it again, with a new entry in its `audit.yaml`. Check that each consumed quantity comes from its owner's current
   hand-over and that no quantity is published twice. Remove the worktree. Heavy because: every domain runs together
   for the first time without `archive/`, and each shifted status must be traced to its cause (a replaced placeholder,
   a value of step 1, a hidden dependency) before the domain is audited again.
4. SYS-02, `models/compliance.py`: REQ-01 to REQ-11 against the published hand-overs, typical and worst case, each
   with its owner; REQ-01 against both 5.60 to 5.90 GHz and the ISM band, as §7 asks. Create
   `spec/board_parameters.yaml`, one entry per `BP-` id of `docs/board-parameters.md` (value, unit, condition, status,
   the hand-over field it comes from), and generate `docs/board-parameters.md` from it.
5. [heavy] SYS-03, `models/backlog.py`: reconcile `spec/findings.yaml` so that one consequence has one severity in
   every domain, and list each severity changed and why. Give every non-closed finding the ranking fields of
   `docs/analysis-rubric.md`: `fails_at`, `reversible_after_order`, `blocked_by` and `fix_cost` (the class of the
   cheapest option the finding already names, not sized). Rank the Depth Backlog by severity, then `fails_at` typical
   before worst case, then `reversible_after_order` and `fix_cost`; mark the mandatory-depth findings. Propose a
   deep-dive list from it. Answer I5, the one 1-RX row. New findings take the `SY` prefix. Heavy because: severities
   set in eleven domains are judged again against their consequence, from the register and hand-overs alone.
6. SYS-04, `models/coverage_union.py`: from `analysis/index.yaml`, every part and net of the live netlist is in at
   least one domain's coverage or excluded with a reason. The rest are findings, listed by sheet.
7. SYS-05, `models/firmware.py`: compare `spec/firmware/` and the file, line and value citations of
   `docs/firmware-asbuilt.md` with commit `cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5` of `davidmhunt/fmcw3-ckflight-fw`,
   and the host-script values with `ckflight/FMCW_RADAR_2v2` at `9cb3c7e`. Both repos are separate: clone each
   read-only into the gitignored `runs/brd-11/` with `gh repo clone`, check out the commit and compare byte for byte.
   If one cannot be reached, the row is flagged "not shown" with the reason and a finding, and the user is asked for a
   local checkout; it is never passed.
8. Cards for every evaluation, the ranked backlog and the compliance table first. Run `./run uv run python
   tools/analyze.py system` and `./run uv run python tools/evaluations.py --write`, and look at every page of the PDF
   and the PPTX. Then the live-doc read-through `PLAN.md` §8 asks for at `brd-11`.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a result, a limit and the source of that limit.
- The SYS-01 sweep passed in a checkout without `archive/`, and every domain whose results shifted has a later entry in its `audit.yaml`.
- Every value in the compliance table and in `spec/board_parameters.yaml` names the hand-over field it comes from; `system` reads no sibling's `sim/` or `coverage.yaml`.
- Every non-closed finding carries `severity`, `fails_at`, `reversible_after_order`, `blocked_by` and `fix_cost`; every A has its `severity_reason`; no consequence has two ratings.
- Every part and net of the live netlist is covered by a domain or excluded with a reason.
- SYS-05 compared each extract with its commit, or is flagged with the reason it could not.
- The independent audit traces each number it samples to a hand-over, the netlist, the register or the firmware commit, not to an earlier analysis, and is recorded per evaluation in `analysis/system/audit.yaml`.

## Review
- Open `reports/cards/system/` (the PDF): the ranked Depth Backlog and the proposed deep-dive list. Accept or change it: Step 5 is planned from it.
- Read the severity changes of SYS-03, where the `unscreened` findings rank, and the answer to I5.
- Check the compliance table: REQ-01 against both bands, REQ-04 against 24.4 dBm (finding R16, a §7 decision), and every row resting on a value you kept open in step 1.
- See which domains were audited again after the sweep and why, and the SYS-05 result.

## Out of scope
- Deep dives, comparing or sizing fixes, finding dispositions and Schematic Change List #1: Step 5.
- `docs/firmware-requirements.md` (Step 5), any change under `kicad/`, and any change to the firmware repos.
- Deleting `archive/` and the legacy report tools (`brd-13`).
- Recomputing a quantity another domain owns: `system` reads hand-overs, `analysis/index.yaml` and `spec/`.

## Rules
- A domain re-opened after the sweep is fixed in its own folder, in the main checkout, and passes its own gate (`tools/analyze.py --check --breadth-only --strict-numbers <domain>`) again.
- Nothing under `kicad/` or `checks/` is written. The firmware clones are read-only and never committed.
- The sweep runs in the background, under the friday long-jobs rules.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/system/*`
- `./run uv run pytest *`
- `git worktree add --detach .lanes/brd-11-sweep HEAD`
- `git worktree remove --force .lanes/brd-11-sweep`
- `gh repo clone davidmhunt/fmcw3-ckflight-fw runs/brd-11/fw`
- `gh repo clone ckflight/FMCW_RADAR_2v2 runs/brd-11/host`
- `git grep *`
- `cat analysis/*`
- `cat docs/*`
- `cat spec/*`
- `cat runs/*`
- `head analysis/*`
- `head docs/*`
- `head spec/*`
- `head runs/*`
- `ls *`

## Log
