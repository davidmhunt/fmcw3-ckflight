# ana-11: Archive the analyses and reports that are superseded, so analysis/ holds only the current 2-RX set
Status: blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 1 archives the old tree); the user's decision
Goal: analysis
Node: any
Deliverable: code
Accept: user
Verify: ./run uv run pytest tests -q && ./run tools/build_all.py --check
Hardware: none

## Goal
The user, 2026-12-08: "clean up the generated analyses by moving unused analyses or reports to
the archived directories. I only want to keep what's current and/or still used so that I can
clearly follow what's been done." It holds when `analysis/` holds only the current 2-RX analyses,
the parts decks, the runbook index and the requirements, every other analysis sits under
`analysis/archive/` with its last built report in `reports/archive/`, `analysis/README.md` says
what each kept folder is and what replaced each archived one, and the tests and
`tools/build_all.py --check` pass.

## Steps
1. Inventory. For each folder below, find what still uses it (imports, data files read, tests,
   `MANUAL.md`, the runbook index, docs and findings links) and confirm or correct the
   recommendation from 2026-12-08:
   - Keep (current or still used): `13_parts_final` and `14_parts_availability` (the 2-RX parts
     decks, rebuilt by par-22), `22_runbooks` (the index), `30_requirements`, `31_power` and every
     folder ana-02 to ana-08 made (32 onward), `targets/`. Also `18_impedance` while the
     layout-review goal still reads it (its impedance rework), with that reason in the README.
   - Archive: `00_baseline` (already `archive: true`), `01_parts` and `03_sourcing` (replaced by
     13 and 14), `02_pa` (the PA decision is recorded in 13), `11_board_1rx` and `15_rx1_powerup`
     (1-RX, shelved), `12_rail_loads` (retired by ana-01), `16_adc_2rx` and `20_adc_2rx_apply` (the
     AD9238 question, closed; their power and ADC parts moved to 31 and the ana-04 folder),
     `17_rf_chain` (moved into the ana-03 folder), `19_schematic_changes` (replaced by par-22's
     deck 13, "Changes to the existing 2-RX board", once par-22 is merged here; keep it until then).
   A folder a kept analysis still imports or reads is not archived until that use moves into the
   kept folder (the goal rule: one model per subsystem, moved, not written again); list any such
   case in the notes rather than breaking it.
2. Move each archived folder with `git mv` to `analysis/archive/NN_name/`, set `archive: true` in
   its deck.yaml, and put its last built report (`.pdf`, `.pptx`, `_ppt.pdf`) in
   `reports/archive/` (build it once from the archived folder if no built copy exists; built files
   stay gitignored). Tests of archived folders move to `tests/archive/` and are excluded from the
   default run, or are removed with the reason in the Log; tests of kept code that only touched an
   archived folder's data are pointed at the kept copy.
3. Update `tools/build_all.py` (and `tools/build_report.py` if needed) so the archive folder is
   not part of the default build, `analysis/README.md` (one table: kept folder, what it answers,
   its deck; archived folder, what replaced it), `MANUAL.md`, the runbook index
   (`analysis/22_runbooks`), and links in `docs/` and `docs/findings.md` that point at moved
   paths. Directive and goal files keep their history as written (their Log lines are records).
4. Uncommitted work: do not move a folder with uncommitted changes in any checkout you can see
   (the user has uncommitted edits to `analysis/17_rf_chain` in the main checkout,
   `~/Documents/pcb_work/fmcw3-ckflight`); note it and leave that move for the user to confirm.

## Review
- Open `analysis/README.md`: the kept list is what you want to follow; each archived folder names
  what replaced it.
- `ls analysis/` and `ls reports/`: only current work; `reports/archive/` holds the old reports.
- Say if any archived folder should come back.

## Out of scope
- Changing any model, number or deck of a kept analysis.
- Deleting anything: archived folders and reports are moved, not removed.
- `production/`, `kicad/`, `kicad-1rx/`, `legacy/` and `docs/references/`.

## Log

### 2026-12-14
Commits:
- (none)
Verify: not run
Independent review: not recorded
Blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 1 archives the old tree); the user's decision
