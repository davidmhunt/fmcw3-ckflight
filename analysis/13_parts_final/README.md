# 13_parts_final: runbook

par-13: the record of every parts decision on both boards (2-RX `kicad/`, 1-RX `kicad-1rx/`): what changed, why,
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
3. **Deck and text** (`deck_gen.py`, `writeup_gen.py`): the slide list (title, design targets, outline, items 1 to 18
   each with summary and board map, schematic or the reason there is none, options and analysis, then one slide per
   open follow-up) and the report text, from the same register.
   - `./run python3 analysis/13_parts_final/deck_gen.py` rewrites `deck.yaml` alone (the rebuild does it too).
   - Test: `./run uv run pytest tests/test_par13_deck.py -q`.

To look at an item in the GUI: open `kicad/fmcw3.kicad_pcb` or `kicad-1rx/fmcw3_1rx.kicad_pcb` (board maps) and
`kicad/fmcw3.kicad_sch` or `kicad-1rx/fmcw3_1rx.kicad_sch` (schematic crops) in KiCad on the host and find the
references the item names.

## Inputs and sources

- `decisions.yaml` (the register: items, decisions with dates, follow-ups, sources as manifest id and page) and
  `figures.yaml` (the figure specs and record tokens).
- `parts/final_parts.csv`, `parts/inventory.csv`.
- The par-14 snapshot named in `figures.yaml` (`parts/out/availability/2026-11-25/`).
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
- The deck's structure (every item with summary, board map, schematic or reason, options or analysis; every
  follow-up): `./run uv run pytest tests/test_par13_deck.py -q`.
- The figures and the schematic geometry: `./run uv run pytest tests/test_par13_figures.py -q`.

## Known gaps

- The report holds no computed result of its own: its numbers are typed in `decisions.yaml` next to their source or
  read from other analyses and the stock snapshot, so they are only as current as those.
- Par-19 run (2026-12-03): two of the listed tests fail on today's tree, neither for a reason in this analysis:
  `test_other_decks_carry_no_template_key` in `tests/test_final_parts.py` (the 16_adc_2rx deck now uses the template
  and is not in the test's list) and `test_items_citing_a_directive_not_accepted_are_marked_with_its_status` in
  `tests/test_par13_deck.py` (`decisions.yaml` still lists rx1-05 as awaiting review; the directive is done). The records check, the figures test
  and the rebuild pass.
- A clean checkout cannot build it before the analyses it reads from have been built (the order above).
- No circuit or model to open in a GUI.
