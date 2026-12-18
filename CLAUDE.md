# fmcw3-ckflight

Fork of `ckflight/FMCW3-Kicad`: a 6-layer, Artix-7 (XC7A100T, U30, per
`docs/surveys/upstream-survey.md`), 5.8 GHz FMCW radar board. `production/` is the as-ordered
XC7A35T build, not the current design.
Used as a submodule of the Falcon parent repo (under `hardware/`).
Firmware lives in a separate repo (`davidmhunt/fmcw3-ckflight-fw`). Licence: GPLv3 (`LICENSE`).

## Tools
- KiCad **10.0.5** (`kicad-cli` on PATH). The project is in KiCad 10 format; KiCad 9 cannot
  open `kicad/fmcw3.kicad_pcb`.
- Run commands through the wrapper: `./run <cmd...>` (Docker image `fmcw3-tools` if available,
  else native); `./run --docker ...` / `./run --native ...` force one. Tests:
  `./run uv run pytest -q`.
- Checks: `./run checks/run_checks.sh` (ERC + DRC on `kicad/` against `checks/baseline.json`);
  `./run checks/run_checks.sh --record` re-records the baseline and reports (Docker and
  native give the same counts, brd-15, when the native install has the KiCad 10 libraries; see `checks/README.md`).
- ERC by hand: `kicad-cli sch erc --format json -o OUT.json kicad/fmcw3.kicad_sch`
- DRC by hand: `kicad-cli pcb drc --format json -o OUT.json kicad/fmcw3.kicad_pcb`
- Engineering analyses (Pillar 3, `analysis/<domain>/`): single entry point
  `./run uv run python tools/analyze.py <domain>` (or `--all`, `--stale`, `--check [--breadth-only] [--strict-numbers] [--no-placeholders]`).
  Every domain stands alone under `analysis/<domain>/` (`power`, `thermal`, `sequencing`, `rf_chain`,
  `if_adc`, `supply_noise`, `layout`, `clocks`, `digital_io`, `spurs`, `bringup`, `system`), publishes
  cross-domain outputs to `analysis/_shared/handover/<domain>.yaml` (validated by `tools/handover.py --check`),
  and renders exclusively through `tools/cardkit/` (`cards.yaml` → gitignored `reports/cards/<domain>/`).
- Operational parts decks (Pillar 2, `parts/reports/{decisions,availability}/`):
  `./run tools/build_report.py parts/reports/{decisions,availability} [--targets NAME] [--check]`
  builds gitignored `reports/parts/{decisions,availability}.{pdf,pptx,_ppt.pdf}` (never commit built reports).
- Tests: `./run uv run pytest -q` (default excludes `@pytest.mark.sim`; repo guards live in
  `tests/test_{architecture,handover_and_analyze,docs_paths,manual,findings,evaluations,status}.py`, co-located domain tests in
  `analysis/<domain>/tests/`). Target sets: `spec/targets.yaml` (`tools/targets.py`), limits `spec/limits.yaml`
  (`tools/limits.py`), findings register `spec/findings.yaml` (`tools/render_findings.py`), live status block
  `STATUS.md` (`tools/render_status.py`).
- Parallel lanes for the breadth waves: `./run --native uv run python tools/lane.py {new,status,check,sync,land,clean,drop}`
  (worktrees in `.lanes/<id>`; rules in `PLAN.md` §5 Step 4 "Lanes", commands in `MANUAL.md` §10).
- Planned evaluations: `spec/evaluations.yaml` is the one register (ids like `PWR-07`; only the user adds, drops or rewords one).
  `coverage.yaml` rows name what they answer (`answers:`). `./run uv run python tools/evaluations.py --check [domain]` finds planned
  work with no result; `--write` regenerates the directive tables and `docs/evaluations.md` (never edit those by hand).
- Finding severity (`spec/findings.yaml`): A = damages the board or it will not work without rework (needs
  `severity_reason`), B = marginal or outside a datasheet limit, C = robustness. Judged by consequence, not margin.
- Rubric & per-directive audit: `docs/analysis-rubric.md` (two independent read-only reviews, recorded in
  `analysis/<domain>/audit.yaml` and checked by `tools/audit.py --check <domain>`, required before any Step 4 `brd-*` or
  Step 5 `dep-*` directive is marked `done`).
- Directive checks (brd-14; the brief for any agent is `docs/lane-brief.md`): commit subjects of a directive's steps start
  `<id> step N` and carry the `Directive: <id>` trailer line; `tools/steps.py --check <id>` enforces it. `tools/usage.py <id>
  --record` records the cost. `spec/gates.yaml` lists the domains finished earlier (`power`, `layout`, `thermal`), which the
  test, finding and audit guards skip.
- Root sheet is `kicad/fmcw3.kicad_sch`; sub-sheets are `adc clock fpga fpga_config mixer
  opamp_amp power rx tx usb` (`.kicad_sch`).

## Baseline (do not assume clean)
- Upstream is NOT ERC/DRC clean; counts by type are in `checks/README.md` and
  `checks/baseline.json`. A bare `--exit-code-violations` fails today. Verify with
  `checks/run_checks.sh` (errors not above baseline).
- DRC is nondeterministic run to run: `solder_mask_bridge` count jitters by +/-1 on identical
  input. Never Verify on an exact DRC warning count.

## Files not to touch / treat with care
- `production/` is upstream's as-ordered JLCPCB fab package (XC7A35T build); do not
  regenerate in place. New fab outputs go to new paths and are recorded with
  `friday result write --file`.
- `.env` holds DigiKey API credentials for `parts/check_digikey.py`. Never read it into
  output, never commit it.
- Before changing anything under `kicad/`, run `./run --native tools/kicad_ipc.py status`.
  `closed`: file-level edits are allowed. `other`: stop and ask the user. `ipc`:
  - board edits go only through `tools/kicad_ipc.py` (IPC), as one undoable commit, never
    saving, and only while the Schematic Editor is closed (the tool refuses otherwise; KiCad
    10 freezes); the user reviews in the GUI and saves;
  - schematic edits are never live on KiCad 10 (no schematic API until KiCad 11).
  (Amended after the fnd-06 live trial; see `docs/kicad-ipc.md`.)
- Never write `kicad/*.kicad_sch` or `kicad/*.kicad_pcb` directly while KiCad has the project open.
- If an edit is needed that IPC cannot do while the project is open (any schematic change, or
  a board edit while the user needs the Schematic Editor open), stop and ask the user to close
  KiCad, or just the Schematic Editor; after the edit, ask them to reopen it.
- Batch operations (ERC, DRC, exports, report builds) use `kicad-cli` through `./run`. Analyses
  read the files headless so reports rebuild without the GUI. When the project is open, use
  `tools/kicad_ipc.py show` to select what is being discussed so the user can follow along.

## Keep MANUAL.md current
- A directive that adds or changes a tool, a software download or a `./run` mode updates
  `MANUAL.md` in the same directive. The reviewer treats a stale manual as a gap.
  `tests/test_manual.py` enforces the coverage.

## Keep STATUS.md and PLAN.md current
- `STATUS.md` is the cross-goal overview (auto-generated live snapshot block + human-maintained
  "Waiting on you"). Run `./run uv run python tools/render_status.py` whenever goals, directives,
  domains, evaluations, or findings change (`tests/test_status.py` checks sync on non-lane branches),
  and update its "As of" date and "Waiting on you" when a decision is made or an order is placed.
- `PLAN.md` is the plan of record. Update it when scope, phases, order gates or board strategy
  change (a new goal or board, a decision that moves a gate), and tick its boxes as directives
  are accepted.

## Division of labour
- The agent: run ERC/DRC, exports, BOM/availability checks, apply written-down part changes. When
  the project is open in KiCad, the agent may make written-down board edits live through IPC
  (`tools/kicad_ipc.py`) while the user watches; the user reviews and saves.
- The user: routing, placement, part/footprint choice, any electrical design decision,
  ordering and sending to a fab. These stay the user's even when IPC makes an edit easy.
  Schematic or layout changes are `Accept: user` with a `## Review` naming sheets, layers and
  refdes.

## Layout
- `kicad/`: the KiCad project. `kicad-1rx/`: the 1-RX variant, under the same rules as `kicad/`
  (`--project kicad-1rx` on the checks and parts tools). `legacy/`: unused upstream exports (see its README).
- `checks/`: ERC/DRC gate, baseline and recorded reports.
- `PLAN.md`: the current plan of record (phases, goals, order gates for both boards, open
  questions). The source for `/friday:plan`. Supersedes `docs/references/pcb-review-plan.md`
  (and the PDF), the user's original 7-phase review plan, kept unchanged as history.
- `docs/goals/`, `docs/directives/`: live friday plan files (written by `/friday:plan`). Finished, superseded and
  shelved goals and directives are in `docs/history/{goals,directives}/` (see `docs/history/README.md`).
  `docs/surveys/`: upstream survey. `docs/upstream-readme.md`: upstream's README.
- `spec/`: board-level specs (`targets.yaml`, `limits.yaml`, `evaluations.yaml`, `findings.yaml`, `regulatory.md`, `firmware/`).
- `parts/`: BOM groups (`parts.csv`), DigiKey/JLC/global availability checks, and operational decks (`parts/reports/{decisions,availability}/`).
- `analysis/`, `reports/`, `datasheets/`, `docker/`: standalone Pillar 3 domains (`analysis/<domain>/`, `analysis/_shared/`), gitignored reports, datasheet manifest, Docker images; each has its own README.
- `archive/`: temporary pre-reset porting reference (`archive/{analysis,tests,tools}/`; never imported from `analysis/` or `tools/`; deleted at `brd-13`).
- `runs/<id>/notes.md` (untracked): findings from measure-only steps.
