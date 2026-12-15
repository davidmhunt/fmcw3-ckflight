# brd-13: close-out, archive/ and the legacy report tools removed
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Accept: user
Verify: test ! -e archive && ./run uv run pytest -q && ./run tools/build_report.py parts/reports/decisions --check && ./run tools/build_report.py parts/reports/availability --check
Hardware: none

## Goal
The pre-reset analyses in `archive/` and the report tools only they used are deleted, after what live files still
need is moved out. It holds when a search of the tracked live files finds no reference to `archive/`, to an old
`analysis/NN_` path or to an old analysis folder name, a guard test keeps it so, and the full test suite and both
parts decks pass.

## Steps
1. Check that `brd-11` is `done` (`friday status`, or the `Status:` line of `docs/directives/brd-11.md`). If it is
   not, stop and change nothing: only the user's acceptance of `brd-11` releases `archive/`.
2. Run the search of step 8 now and compare it with the Inventory below (found on 2026-12-15). Add each new hit with
   a destination. Stop and ask the user when a hit needs a decision the Inventory does not give.
3. In a commit of its own, move the two candidate filter files `archive/analysis/34_if_adc/data/fir_lp_5msps_x8.coe`
   and `fir_lp_8msps_x5.coe` to `docs/references/fir-candidates/`, with a short README on how they were made and
   where the generator can be recovered, and point `docs/firmware-requirements.md` at them.
4. Repair the live references as the Inventory says. A path into an old analysis that must stay as a source becomes a
   citation `pre-reset-2026-12-14:analysis/NN_name/...`, which `git show` resolves at the existing tag. Old directive
   ids stay where they record past work and are replaced where they name the owner of something still open. An edit
   to a file that a domain's `freshness.yaml` names is followed by a rebuild and check of that domain.
5. Tag the last commit before the deletion `pre-archive-removal`, the place to recover `archive/` from, beside
   `pre-reset-2026-12-14`. The tag stays local; the user pushes it at review.
6. In one commit: `git rm -r archive/` (635 tracked files: 581 under `archive/analysis/`, 54 under `archive/tests/`),
   and retire `tools/deckkit.py`, `tools/where.py`, `tools/build_all.py`, `tools/analysis_index.py`,
   `tools/new_analysis.py` and `tools/cardkit/examples/` (3 manifests), with `tests/test_deckkit.py`,
   `tests/test_build_all.py` and the parts of kept files that use them: the `deckkit` import and status-word check in
   `tests/test_coverage.py`, `test_fallback_analysis_is_not_in_build_all` in `tests/test_build_report.py`, the
   `review.yaml`/`deckkit` branch and `build_all.py` mentions in `tools/build_report.py`, the example-manifest tests in
   `tests/test_cardkit.py` (a kept test's fixture moves to `tests/fixtures/cardkit/`), and their `MANUAL.md` entries.
   Keep `tools/build_report.py`, `tools/deck_template.py` and the drawing helpers `parts/reports/` uses
   (`pictures.py`, `board_geom.py`, `board_locator.py`, `sch_geom.py`, `project.py`).
7. Add to `tests/test_architecture.py` a guard: no tracked file outside the history list of the Inventory matches the
   `archive path`, `numbered analysis path` or `old folder name` patterns of `tests/helpers/old_refs.py`, except a
   `pre-reset-2026-12-14:` citation; test it on a hit and on a clean text. Drop `archive` from `norecursedirs` in
   `pyproject.toml` and from its assertion. Update `CLAUDE.md`, `MANUAL.md`, `PLAN.md` (tick the `brd-13` box),
   `STATUS.md`, `analysis/README.md` and `docs/analysis-rubric.md` in the same commits.
8. Finish with `git grep -n -I -E` over the same patterns, excluding the history list: it finds nothing. Build both
   parts decks in full (`./run tools/build_report.py parts/reports/decisions`, then `availability`), confirm that
   `git status` shows no tracked change, and run `./run uv run python tools/analyze.py --check --all --no-placeholders`.

## Inventory
Live files that refer to `archive/` or an old analysis, found on 2026-12-15, and where each goes.

| Where | What | Destination |
|---|---|---|
| `docs/firmware-requirements.md` | the two `.coe` candidates; sources in `analysis/34_if_adc/` | files moved (step 3); sources cited at the tag; Step 5 rewrites the doc |
| `docs/firmware-asbuilt.md` | `analysis/11_board_1rx/data_path.py`, `30_requirements/capability.py`, `33_rf_chain/` | register list is `spec/firmware/firmware_chirp_registers.csv`; the rest cited at the tag |
| `docs/requirements.md` | `archive/analysis/30_requirements/capability.py`; "Verified by" `ana-*` | cited at the tag; "Verified by" from `spec/evaluations.yaml` (`requirements:`) |
| `spec/regulatory.md`, `spec/limits.yaml` | `archive/analysis/30_requirements/...`, `analysis/33_rf_chain/level_plan.py` | should be gone after `brd-01` step 1; a hit left is edited and the domains that hash it rebuilt |
| `tools/analysis_kit.py`, `coverage.py`, `freshness.py`, `whatif.py`, `asc_draw.py` | example paths into `31_power`, `33_rf_chain`, `34_if_adc` | examples point at `analysis/<domain>/`; hashed tools as the row above |
| `spec/findings.yaml`, `docs/findings.md` | old `{data: analysis/NN_...}` paths and evidence | rewritten by each `brd-*`; a hit left is reported to the user; render again |
| `docs/board-parameters.md` | `33_rf_chain`, `34_if_adc` sources | generated by `brd-11` from `spec/board_parameters.yaml`; must be clean |
| `docs/board-changes.md` | evidence in `15_rx1_powerup`, `16_adc_2rx`, `20_adc_2rx_apply` | change record kept; paths cited at the tag |
| `parts/reports/decisions/decisions.yaml` | `archive/analysis/20_adc_2rx_apply` (fallback text) | cited at the tag; deck rebuilt (step 8) |
| `parts/final_parts.csv` | `analysis` column names `01_parts`, `11_board_1rx`, `12_rail_loads`, `15_rx1_powerup` | cited at the tag; `parts/final_parts.py --check` passes |
| `docs/design-review-decks.md` | `analysis/30_requirements` as the reference deck | `parts/reports/decisions` |
| `MANUAL.md` | `archive/analysis/` commands (31, 16, 20, 30, 34, 18) and the retired tools | entries removed or pointed at `analysis/<domain>/`; history cited at the tag |
| `CLAUDE.md`, `.claude/friday.json`, `STATUS.md`, `analysis/README.md`, `docs/analysis-rubric.md` | `archive/` as a live folder | described as deleted, recoverable from `pre-archive-removal` |
| `PLAN.md` | ticked Step 1-3 checklists, target layout, Rules 7-8 | layout and rules updated; the ticked checklists move to `docs/history/` (the user decides, see Review) |
| `tests/test_deck_standard.py`, `test_availability_deck.py`, `test_par13_deck.py`, `test_par13_figures.py`, `test_cardkit.py` | docstrings and a skip on `13_parts_final`, `14_parts_availability`, `30_requirements`, `31_power` | pointed at `parts/reports/*`; the `31_power` test goes with the examples |
| `tests/fixtures/cardkit/ldo_u23.asc`, `tests/fixtures/pictures/hotplug_*.cir` | comments naming `31_power`, `32_sequencing` | comments reworded |
| `tests/test_stale_guard.py` | synthetic folder `analysis/99_x` | renamed so the pattern does not match |
| `pyproject.toml` | `archive` in `norecursedirs` | dropped (step 7) |

History list, kept and excluded from the search: `docs/history/` (it holds the finished, superseded and shelved goals and directives, moved from `docs/goals/` and
`docs/directives/` on 2026-12-15),
`results/*.json`, `docs/references/{par-13-revA,par-14-revA,rx1-05-revA}/`, `parts/legacy/`, the dated
`parts/out/availability/<date>/`, `production/`, `legacy/`, and the guard's own patterns and samples
(`tests/helpers/old_refs.py`, `tests/test_architecture.py`, `test_findings.py`, `test_docs_paths.py`). Not a
reference: `reports/archive/` (another folder; `.gitignore`, `reports/README.md`, `tools/build_report.py`,
`tools/render_findings.py`) and the upstream tags `archive/<branch>` in `README.md`.

## Acceptance
- `archive/` and the six retired tools are gone, and nothing tracked imports or runs them.
- The guard of step 7 passes, and fails on a planted `archive/` reference.
- The full test suite passes, and both parts decks build in full without changing a tracked file.
- Every domain still passes `tools/analyze.py --check --all --no-placeholders`.

## Review
- Read the list of what goes: `archive/` (635 files), `tools/deckkit.py`, `tools/where.py`, `tools/build_all.py`, `tools/analysis_index.py`, `tools/new_analysis.py`, `tools/cardkit/examples/`, `tests/test_deckkit.py`, `tests/test_build_all.py`. Recover any of it from tag `pre-archive-removal`; push the tag if you want it on the remote.
- Check the history list of the Inventory, and whether the ticked Step 1-3 checklists of `PLAN.md` move to `docs/history/` or stay.
- Check where the two filter candidates went, and that `docs/firmware-requirements.md` finds them.

## Out of scope
- Rewriting `docs/firmware-requirements.md` (Step 5) or any analysis result; changing anything under `kicad/`.
- Old ids in `docs/history/` (which now holds the finished directives and goals): they stay as history.
- `tools/check_models.py`, `tools/render_cards.py` and the other tools still called by live code or tests.

## Rules
- Stop before step 3 unless step 1 found `brd-11` done.
- Every deletion is listed in this directive; anything else found unused is raised with the user, not deleted.

## Allowed commands
- `./run uv run pytest *`
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/render_findings.py *`
- `./run tools/build_report.py *`
- `./run parts/final_parts.py *`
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
