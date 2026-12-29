# brd-11: system, convergence sweep, board specification, band compliance and the ranked Depth Backlog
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
1. Record the held assumptions agreed with the user on 2026-12-29. The breadth analyses produce the radar's
   specifications for the user's link budget, not the other way round: range, target, antennas and the chirp stay the
   user's, and what depends on them is reported as a function of them. A value an analysis cannot run without is held
   at an agreed number, used only for a verdict, and the dependence is published over a sweep around it: TX-to-RX
   isolation held at 40 dB, swept 20 to 60 dB; antenna VSWR held at 2:1, swept 1.0:1 to 3.0:1 (worst reflection
   phase); a reference ramp of 1 ms over the REQ-01 300 MHz for per-range-bin floors and the spur limit, with
   per-hertz values beside it; the TX-to-RX leakage path held at today's 0.3 m typical and 3 m worst. Record each in
   `spec/targets.yaml` with `status: assumed`, the date and the note "held for verdicts, 2026-12-29", and point the
   open limits of `spec/limits.yaml` that rest on them at those entries. The user's position on regulation (also
   2026-12-29): power is cleared and is not judged; the only concern is operating in restricted or protected bands.
   One commit.
2. Regulatory text, read from the eCFR itself (the versioner API at
   `https://www.ecfr.gov/api/versioner/v1/full/<date>/title-47.xml?part=<part>&section=<section>` with
   `curl --compressed`; it refuses requests without compression), each quote with the issue date and the amendment
   line. `spec/regulatory-restricted-bands.md` (brd-10, read from the Cornell LII mirror): check every quote against
   the eCFR, correct any difference, and record the check in its header; `analysis/spurs/` keeps citing it, and if a
   quote changes, spurs is rebuilt and audited again under step 4. Add 15.35 (b) (the peak limit above 1 GHz) and the
   15.205 bands that hold harmonics of a 5.60 to 5.90 GHz sweep (10.6 to 12.7, 17.7 to 21.4, 22.01 to 23.12, 23.6 to
   24.0 GHz and above 38.6 GHz). `spec/regulatory.md`: rewrite it around the user's position, quoting the allocations
   of 47 CFR 2.106 with their footnotes for 5.60 to 5.65 GHz (the weather radar band) and 5.850 to 5.925 GHz (the ITS
   band, 5.895 to 5.925 GHz), the 15.407 limits that reference 5.850 to 5.895 and 5.895 GHz, and 15.249 (the 5.725 to
   5.875 GHz band edges), and move the power clauses of 15.247 and ETSI EN 300 440 to a history note. Quote, do not
   interpret; the arithmetic is step 6's. One commit.
3. Before the sweep, because a later change makes results stale: extend `tools/analyze.py` to list each domain's
   covered and excluded parts and nets in `analysis/index.yaml`, so that `system` reads coverage without opening a
   sibling folder (Rule 1). Add its test and its `MANUAL.md` line.
4. [heavy] Capability hand-overs, in each owner's own folder: publish each quantity that depends on a held assumption
   as a function of it, so the board parameter sheet can state what the board tolerates. `rf_chain`: TX power at the
   SMA U15 and the PA's load against antenna VSWR (1.0:1 to 3.0:1, worst phase); the leakage level at the LNA and the
   isolation the front end needs, against isolation (20 to 60 dB) and against chirp slope (the as-built 800 MHz in
   100 us and the 300 MHz in 1 ms reference); the conducted level of the 2nd, 3rd, 4th and 7th harmonics at the SMA,
   or a stated bound where the parts above the band are not on file. `if_adc`: converter headroom against isolation.
   `supply_noise` (and `clocks` where it owns the term): the leakage phase-noise floor against isolation. Each
   domain passes its own gate again and gets a new entry in its `audit.yaml`. Heavy because: four domains reopen,
   each new quantity needs a model that holds over the sweep, and each must be audited again before the sweep.
5. [heavy] SYS-01: the convergence sweep in a checkout without `archive/`. Add a detached worktree at
   `.lanes/brd-11-sweep`, delete `archive/` there without committing, copy in the gitignored inputs `tools/lane.py`
   carries (`datasheets/files`, `docs/references/files`), and run `./run uv run python tools/analyze.py --all
   --no-placeholders` there, in the background. Name in `runs/brd-11/notes.md` every domain that fails there or whose
   results or row statuses differ from the main checkout; rebuild each in the main checkout, triage it again and audit
   it again, with a new entry in its `audit.yaml`. Check that each consumed quantity comes from its owner's current
   hand-over and that no quantity is published twice. Remove the worktree. Heavy because: every domain runs together
   for the first time without `archive/`, and each shifted status must be traced to its cause (a replaced placeholder,
   a held assumption of step 1, a hidden dependency) before the domain is audited again.
6. SYS-02, `models/compliance.py`: REQ-01 to REQ-11 against the published hand-overs, typical and worst case, each
   with its owner. Band compliance is judged against restricted and protected bands only, not power: the sweep
   against the 5.60 to 5.65 and 5.895 to 5.925 GHz edges and the 5.725 to 5.875 GHz band (giving the largest chirp
   clear of each), and each harmonic band of step 2 against 15.209 (500 uV/m at 3 m, average), stated as the largest
   antenna gain at that harmonic the conducted level allows. Rebuild `spec/board_parameters.yaml`, one entry per
   `BP-` id (value, unit, condition, status, the hand-over field it comes from), from the current hand-overs: replace
   every value that cites an `ana-` directive or `analysis/3x_` folder, add the capability rows of step 4 (isolation,
   VSWR, chirp slope) and the band rows, name on each row the held assumption it rests on, and generate
   `docs/board-parameters.md` from it.
7. [heavy] SYS-03, `models/backlog.py`: reconcile `spec/findings.yaml` so that one consequence has one severity in
   every domain, and list each severity changed and why. Give every non-closed finding the ranking fields of
   `docs/analysis-rubric.md`: `fails_at`, `reversible_after_order`, `blocked_by` and `fix_cost` (the class of the
   cheapest option the finding already names, not sized). Rank the Depth Backlog by severity, then `fails_at` typical
   before worst case, then `reversible_after_order` and `fix_cost`; mark the mandatory-depth findings. Propose a
   deep-dive list from it. Close SP6 (the fundamental over the power limits) with the user's position of 2026-12-29 as its reason; R9 (the 2nd harmonic in 10.6 to 12.7 GHz) stays open. Answer I5, the one 1-RX row. New findings take the `SY` prefix. Heavy because: severities
   set in eleven domains are judged again against their consequence, from the register and hand-overs alone.
8. SYS-04, `models/coverage_union.py`: from `analysis/index.yaml`, every part and net of the live netlist is in at
   least one domain's coverage or excluded with a reason. The rest are findings, listed by sheet.
9. SYS-05, `models/firmware.py`: compare `spec/firmware/` and the file, line and value citations of
   `docs/firmware-asbuilt.md` with commit `cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5` of `davidmhunt/fmcw3-ckflight-fw`,
   and the host-script values with `ckflight/FMCW_RADAR_2v2` at `9cb3c7e`. Both repos are separate: clone each
   read-only into the gitignored `runs/brd-11/` with `gh repo clone`, check out the commit and compare byte for byte.
   If one cannot be reached, the row is flagged "not shown" with the reason and a finding, and the user is asked for a
   local checkout; it is never passed.
10. Cards for every evaluation, with the board parameter sheet, the ranked backlog and the compliance table first. Run
   `./run uv run python tools/analyze.py system` and `./run uv run python tools/evaluations.py --write`, and look at
   every page of the PDF and the PPTX. Then the live-doc read-through `PLAN.md` §8 asks for at `brd-11`.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a result, a limit and the source of that limit.
- The SYS-01 sweep passed in a checkout without `archive/`, and every domain whose results shifted has a later entry in its `audit.yaml`.
- Every value in the compliance table and in `spec/board_parameters.yaml` names the hand-over field it comes from; `system` reads no sibling's `sim/` or `coverage.yaml`.
- No row of `docs/board-parameters.md` cites an `ana-` directive or an `analysis/3x_` folder; every row resting on a held assumption (isolation, VSWR, reference ramp, leakage path) names it, and isolation, VSWR and chirp slope each have a row stating what the board tolerates.
- `spec/regulatory.md` and `spec/regulatory-restricted-bands.md` quote each section they rely on from the eCFR, with the issue date and amendment line, and states the user's position of 2026-12-29 (power cleared; restricted and protected bands only).
- Every non-closed finding carries `severity`, `fails_at`, `reversible_after_order`, `blocked_by` and `fix_cost`; every A has its `severity_reason`; no consequence has two ratings.
- Every part and net of the live netlist is covered by a domain or excluded with a reason.
- SYS-05 compared each extract with its commit, or is flagged with the reason it could not.
- The independent audit traces each number it samples to a hand-over, the netlist, the register or the firmware commit, not to an earlier analysis, and is recorded per evaluation in `analysis/system/audit.yaml`.

## Review
- Open `reports/cards/system/` (the PDF): the ranked Depth Backlog and the proposed deep-dive list. Accept or change it: Step 5 is planned from it.
- Read the severity changes of SYS-03, where the `unscreened` findings rank, and the answer to I5.
- Open `docs/board-parameters.md`: the specification the board gives your link budget, with what it tolerates in isolation, VSWR and chirp slope. Check the held assumptions of step 1 are the ones you agreed.
- Check the compliance table: the sweep against the 5.60 to 5.65 and 5.895 to 5.925 GHz edges, the harmonics against the restricted bands, REQ-04 against 24.4 dBm (finding R16, a §7 decision), and every row resting on a held assumption.
- Read `spec/regulatory.md` against the eCFR text it cites.
- See which domains were audited again after the sweep and why, and the SYS-05 result.

## Out of scope
- Judging transmit power or EIRP against any rule: the user has cleared power (2026-12-29).
- Choosing the antenna, the range, the target or the chirp: those are the user's link budget.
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
- `curl --compressed -s -A ecfr-reader/1.0 -o * https://www.ecfr.gov/api/versioner/v1/*`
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

- 2026-12-29: scope amended with the user before the start. The analysis now produces the board specification for the user's link budget; isolation, VSWR and the reference ramp are held assumptions with published sweeps (step 1); regulation is restricted and protected bands only, power cleared (steps 2 and 6), SP6 closed on it (step 7); capability hand-overs added (step 4); the board parameter sheet is rebuilt from current hand-overs (step 6). Steps renumbered 1 to 10.
