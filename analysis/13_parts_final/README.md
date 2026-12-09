# 13_parts_final: runbook

par-13: the record of every parts decision on the 2-RX board (`kicad/`; the shelved 1-RX `kicad-1rx/` is in report appendix A2 only): what changed, why,
where the part sits on the board and in the schematic, the options and analysis behind it, how it is bought, and every
open follow-up. Built from one register, `decisions.yaml`, and the records `parts/final_parts.csv` and
`parts/inventory.csv`. A record, not a simulation.

## Rebuild everything

```
./run tools/build_report.py analysis/13_parts_final
```

Runs `figures.py`, which reads `decisions.yaml`, `figures.yaml`, the records and the target set, draws the board
maps (`board_geom.py` under the system Python that has pcbnew), part previews and schematic crops (`sch_geom.py`:
`kicad-cli sch export pdf` and Ghostscript), writes the record tables (`tables.py`), `deck.yaml` (`deck_gen.py`)
and `build/facts.json` (`writeup_gen.py`), then builds `reports/13_parts_final.pdf`, `.pptx` and `_ppt.pdf`
(gitignored). A few minutes on a cold `build/geom/` cache. Nothing under `kicad/` or `kicad-1rx/` is written. Edit
`decisions.yaml` or `figures.yaml`, never `deck.yaml`. The deck needs `reports/templates/CPSL@Duke_Template.pptx`
(not committed; keep a copy at that path).

It reads figures and facts from the `build/` folders of other analyses (record tokens such as `{fact:ANALYSIS:KEY}`
and `{choice:...}` in `figures.yaml`): build `analysis/01_parts`, `analysis/02_pa`, `analysis/11_board_1rx`,
`analysis/12_rail_loads` and `analysis/15_rx1_powerup` first (their rebuild commands are in their runbooks). It
stops on an unknown token, a missing row, or a pending-review row the title slide does not name.

## Simulations and models

None: no circuit simulation and no `.asc`, `.cir` or `.net` file. The checks and generators:

1. **Records check** (`parts/final_parts.py`): every changed row of `parts/final_parts.csv` is in exactly one item of
   `decisions.yaml`, every ref an item names has a row, every source is a manifest id with a page or a repo file,
   datasheet evidence cites a page, and the rows agree with both schematics, the manifest and the JLC database
   (cached); `--check` exits 1 when a check fails.
   - `./run parts/final_parts.py --check --offline`
   - Test: `./run uv run pytest tests/test_final_parts.py -q`.
2. **Figures** (`figures.py` with `board_geom.py` and `sch_geom.py`): what each figure shows, and the record each
   number is read from, is in `figures.yaml`. `sch_geom.py` checks its own transform: every transformed pin end lands
   on a wire end, label, junction, no-connect or pin (`Project.pin_check()`).
   - Run by the rebuild command (no command of its own; `board_geom.py` takes a board and an output JSON path and
     is called by `figures.py` into `build/geom/`).
   - Test: `./run uv run pytest tests/test_par13_figures.py -q` (the build test runs `figures.py` and needs pcbnew,
     Ghostscript and kicad-cli; it is skipped where one is missing).
3. **Deck and text** (`deck_gen.py`, `writeup_gen.py`, `route_data.py`): the deck "Changes to the existing 2-RX
   board" (par-22 step 4, to `docs/design-review-decks.md`; `standard: design-review`, `reference: true`; no slide
   cap, the user 2026-12-08, so the "at most 30 slides" of the directive text is void). Slides: title; purpose and
   decisions needed (`review.asks` in `decisions.yaml`); the bottom line (every change with its status and route, two
   tables); how the list was found; one slide per change tagged "Change N" with an assertion title, a left table
   (upstream, now, why, the decision or risk where there is one, fallback, sourcing, status) and the board image
   with the part highlighted (the schematic crop for U50, which is not on the board yet), changes with a decision
   or a risk first; the decisions of 2026-12-03 with their fallbacks; risks and actions; a closing slide (the
   analyses' design changes are added to this deck); Backup (counts per route, design targets, every 2-RX line, the
   shelved 1-RX on one slide, how to reproduce). The text of each change is its entry under `review.changes` in
   `decisions.yaml` (`pill` is the status of the standard: Decision needed, Marginal, Not checked yet, Meets;
   `order` is the slide order); the sourcing row is made from `parts/out/routes.csv` with the day of the check. The
   list of changes is not typed: `deck_gen.py` runs `net_changes.py` (step 4 below) and stops when the diff and
   `review.changes` differ. The report text (`writeup_gen.py`) keeps every item in full (options, analysis,
   schematic, record, follow-ups) and adds the table of changes (section 1.00) from the same entries.
   `route_data.py` reads the routes from `parts/out/routes.csv` and `parts/out/purchase_list.csv` (written by
   `parts/sourcing_routes.py`). The previous deck (par-21: outline, one summary slide per item) is in git history.
   - `./run python3 analysis/13_parts_final/deck_gen.py` rewrites `deck.yaml` alone (the rebuild does it too).
   - Test: `./run uv run pytest tests/test_par13_deck.py tests/test_deck_standard.py -q`.

4. **Net changes** (`net_changes.py`, par-22): the difference between the upstream 2-RX schematic (commit 5fba6a3, the
   upstream tip the fork started from, taken from git; upstream keeps its project at the repository root) and
   `kicad/` today. Both are exported with `kicad-cli sch export netlist --format kicadxml` and compared per refdes:
   added, removed, changed (symbol, value, footprint) and field-only changes (MPN, Manufacturer, DigiKey PN, LCSC,
   Assembly from par-04: one summary row). Each change is matched to the item or the `net_change_decisions` entry of
   `decisions.yaml` that names its refdes; a change with no decision, or a decision that says the board changes and
   has no change, makes `--check` exit 1. Writes `build/net_changes.csv`.
   - `./run analysis/13_parts_final/net_changes.py --check`
   - Test: `./run uv run pytest tests/test_net_changes.py -q`.

To look at an item in the GUI: open `kicad/fmcw3.kicad_pcb` or `kicad-1rx/fmcw3_1rx.kicad_pcb` (board maps) and
`kicad/fmcw3.kicad_sch` or `kicad-1rx/fmcw3_1rx.kicad_sch` (schematic crops) in KiCad on the host and find the
references the item names.

## Inputs and sources

- `decisions.yaml` (the register: items, decisions with dates, follow-ups, sources as manifest id and page) and
  `figures.yaml` (the figure specs and record tokens).
- `parts/final_parts.csv`, `parts/inventory.csv`.
- The par-14 snapshot named in `figures.yaml` (`parts/out/availability/2026-11-25/`).
- `parts/out/routes.csv` and `parts/out/purchase_list.csv` (stock check of 2026-12-08; `FMCW_ROUTES` and
  `FMCW_PURCHASE` name others): the route column, the answer slide and the buy-now table.
- The `build/` files of `analysis/01_parts` (choice tables), `analysis/02_pa` (comparison), `analysis/11_board_1rx`,
  `analysis/12_rail_loads` and `analysis/15_rx1_powerup` (facts).
- `kicad/` and `kicad-1rx/` boards and sheets, read headless; the target set `analysis/targets/default.yaml`.
- Datasheets: the manifest ids and pages named per item in `decisions.yaml` and per row in `parts/final_parts.csv`.

## Outputs

- `build/` (generated): every figure `decisions.yaml` names (`<name>.png`, and `<name>_1rx.png` where the 1-RX
  differs), `build/tables/`, `build/figures.json` (figure to file, kind, board, sources), the record tables of
  `tables.py` (`counts.png`, `group_<key>.png`, `side.csv`, `sourcing_2rx.csv`, `handsolder.csv`, ...),
  `build/facts.json`, and the cache `build/geom/`.
- `deck.yaml` (written by `deck_gen.py`), `writeup.md`, and `reports/13_parts_final.pdf`, `.pptx`, `_ppt.pdf`
  (built, not committed).

## Tests

- The records agree with the schematics, the manifest and the register: `./run uv run pytest tests/test_final_parts.py -q`.
- The deck's structure (opens on purpose and the bottom line; the change slides equal the net diff and carry
  upstream, now, why, fallback, sourcing and status; decisions and risks first; the 1-RX on one backup slide only; no
  "consign" wording): `./run uv run pytest tests/test_par13_deck.py -q`; the design-review standard (no identifiers in
  titles or body text, 12 pt, at most 12 rows): `./run uv run pytest tests/test_deck_standard.py -q`.
- The change list equals the net diff of upstream against `kicad/`: `./run uv run pytest tests/test_net_changes.py
  tests/test_par13_deck.py -q`; the records behind the FPGA slide (U30 held, not on the purchase list):
  `./run uv run pytest tests/test_par22_records.py -q`.
- The figures and the schematic geometry: `./run uv run pytest tests/test_par13_figures.py -q`.

## Known gaps

- The report holds no computed result of its own: its numbers are typed in `decisions.yaml` next to their source or
  read from other analyses and the stock snapshot, so they are only as current as those.
- Fixed by par-21: `test_other_decks_carry_no_template_key` (the decks 16_adc_2rx, 20_adc_2rx_apply and
  22_runbooks had moved to the template and were not in the test's list) and the par-13 deck tests (rx1-05 was still
  listed as awaiting review although done; `deck.yaml` was stale).
- The 1-RX items 14 to 18 are kept as the record, marked shelved (2026-12-08), in report appendix A2 only; they are not rechecked against stock.
- The deck reviews the changes decided today; the design changes the analyses find (ana-09's list) are added to
  `review.changes` by that directive. The supervisors U50 and U51 are in the 2-RX schematic but not on the board
  until Update PCB, so their slide shows the schematic.
- The power-up simulation behind change "Two supervisors" was run for the shelved 1-RX; the 2-RX has no simulation
  of its own (marked Not checked yet).
- R19 (item 4) is the old reference of C308. Its 2-RX row of `parts/final_parts.csv` is marked not fitted (par-21
  review), so it is not a route line; the capacitor is bought as C308 (JLC stock). The PCB keeps R19 until Update PCB.
- The build needs the datasheet files of `datasheets/files/` (gitignored) for the S-parameter figures of
  `analysis/02_pa`; copy them from another checkout where the worktree lacks them.
- A clean checkout cannot build it before the analyses it reads from have been built (the order above).
- No circuit or model to open in a GUI.
