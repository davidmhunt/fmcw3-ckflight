# 14_parts_availability: runbook

par-14: is every fitted part of both boards (2-RX `kicad/`, 1-RX `kicad-1rx/`) in stock for `board_quantity` boards
from the route it is bought by (JLC stock, the JLC library, JLC global sourcing, DigiKey for hand-solder), which lines
need a decision, and what is each line's follow-up? A stock check, not a simulation.

## Rebuild everything

```
./run tools/build_report.py analysis/14_parts_availability
```

Runs `figures.py`, which reads the latest snapshot folder under `parts/out/availability/` (through
`avail_data.py`) and `actions.yaml`, draws the figures (board maps and schematic crops with the par-13 code of
`analysis/13_parts_final/figures.py`, reading `kicad/` and `kicad-1rx/` headless), writes `deck.yaml`
(`deck_gen.py`) and `build/facts.json` (`writeup_gen.py`), then builds `reports/14_parts_availability.pdf`,
`.pptx` and `_ppt.pdf` (gitignored). A few minutes on a cold `build/geom/` cache. It stops when a flagged line has no
entry in `actions.yaml`. Edit `actions.yaml`, never `deck.yaml`. The deck needs
`reports/templates/CPSL@Duke_Template.pptx` (not committed; keep a copy at that path). Env `FMCW_AVAIL_SNAPSHOT`
names one snapshot folder, `FMCW_AVAIL_DIR` another base folder.

The rebuild uses the stored snapshot and touches no network. A new stock check is step 1 below; it adds a snapshot
folder, so the report then shows the new numbers.

## Simulations and models

None: no circuit simulation and no `.asc`, `.cir` or `.net` file. The model is the status rule of
`parts/availability_report.py`:

1. **Stock snapshot** (`parts/availability_report.py`). Need per line = refs per board x `board_quantity` (+ 2
   spares for parts not in the JLC Basic library); compared with JLC stock (the JLC parts database, a daily snapshot)
   or DigiKey stock (DigiKey API, keys in `.env`); parts on both boards are checked again against the combined need
   (`shared.csv`). Status, worst first: cannot-build, no-spare, low-margin (under 3 x need left), unknown, ok.
   - `./run parts/availability_report.py --check` validates the inputs only (no snapshot written).
   - `./run parts/availability_report.py --offline` writes a new dated snapshot folder
     `parts/out/availability/<date>/` from the cached databases (`--refresh` downloads a fresh JLC database first,
     about 190 MB); every run adds a folder and never overwrites one.
   - Tests: `./run uv run pytest tests/test_availability_report.py -q` (the status rules on fixture data).
2. **Report text and deck** (`avail_data.py` loads the snapshot and pairs flagged lines with `actions.yaml`;
   `deck_gen.py` and `writeup_gen.py` write the deck and the text from the same builders).
   - `./run python3 analysis/14_parts_availability/deck_gen.py` rewrites `deck.yaml` alone (the rebuild does it
     too).
   - Test: `./run uv run pytest tests/test_availability_deck.py -q` (every flagged line has an outline row, a
     section and a follow-up slide).

To look at a line in the GUI: the board map in the deck names the reference; open `kicad/fmcw3.kicad_pcb` or
`kicad-1rx/fmcw3_1rx.kicad_pcb` in the KiCad PCB Editor on the host and find it. Check every flagged JLC line on the
JLC web page before acting: the database lags the live site.

## Inputs and sources

- The snapshot `parts/out/availability/2026-12-01/` (`lines.csv`, `shared.csv`, `changes.csv`, `summary.json`,
  `provenance.md`) and the previous one `parts/out/availability/2026-11-25/` for the changes.
- `actions.yaml`: the follow-up of every flagged line (title, why, ways, closes, decision, fallback).
- `parts/final_parts.csv` (fitted rows) and `parts/inventory.csv` (parts already bought).
- The JLC parts database (cached under parts/cache/jlcpcb/, gitignored; date in the snapshot's provenance) and the
  DigiKey API answers (cached under parts/cache/digikey/); the target set `analysis/targets/default.yaml`
  (`board_quantity`).
- `kicad/` and `kicad-1rx/` boards and sheets for the figures (read only).

## Outputs

- `parts/out/availability/<date>/` (committed snapshots; step 1 adds one).
- `build/` (generated): `margin_all.png`, `how_bought.png`, `stock_<key>.png`, `board_<key>.png`, `sch_<key>.png`,
  `build/figures.json`, `build/facts.json`, the cache `build/geom/`.
- `deck.yaml` (written by `deck_gen.py`), `writeup.md`, and `reports/14_parts_availability.pdf`, `.pptx`,
  `_ppt.pdf` (built, not committed).

## Tests

- Status counts per board and every flagged line with its follow-up: `./run uv run pytest tests/test_availability_deck.py -q`.
- The status rules and need arithmetic of the snapshot tool: `./run uv run pytest tests/test_availability_report.py -q`.
- The stock numbers themselves are data read from the JLC database and DigiKey; no test can recompute them.

## Known gaps

- Stock moves daily and the JLC database lags the live site; pre-order status is not in the database. A new snapshot
  changes every number of the report.
- The rebuild command fails on today's tree (par-19 run, 2026-12-03): the schematic crop of `figures.py` stops with
  `KeyError: 'R19: no symbol in kicad'`, because par-16 removed R19 from the 2-RX schematic after `actions.yaml` was
  written. The stock steps work: `--check`, `--offline` (the snapshot folder it added was deleted, not committed),
  `deck_gen.py` and both test files pass.
- A line whose data source answered nothing is `unknown`, not a pass.
- No circuit or model to open in a GUI.
