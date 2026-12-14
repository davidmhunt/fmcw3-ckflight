# 03_sourcing: runbook

par-09: for every BOM line JLCPCB could not assemble on 2026-11-21 (verdict not "JLC assemble", or JLC stock below
twice the need), which routes get the part onto the board, ranked JLC-first, and what each costs for
`board_quantity` boards, how long it takes and what work it causes. Archived report (`archive: true`).

## Rebuild everything

```
./run tools/build_report.py analysis/03_sourcing
```

Runs `figures.py` and builds `reports/archive/03_sourcing.pdf`, `.pptx` and `_ppt.pdf` (gitignored). Seconds; no
KiCad, simulator or network. Only `board_quantity` is read live (the target set); every price, stock figure, lead
time and route is data typed in `figures.py` (`LINES`) from the par-09 findings in `runs/par-09/notes.md`.

## Simulations and models

None: no simulation, no model and no `.asc`, `.cir` or `.net` file. The cost model in `figures.py`: cost of a route =
unit price (USD) x the need (parts per board x `board_quantity`, no spares), parts only (no JLC Extended-part setup
fee, no shipping, no assembly). Routes are ranked JLC-first (JLC stock, then JLC global sourcing, then consignment
from DigiKey), and each substitute is classed drop-in, footprint or layout change, or design change.

To look at a line in the GUI: open `kicad/fmcw3.kicad_sch` in the KiCad Schematic Editor on the host and find the
references of the row (`LINES` in `figures.py`).

## Inputs and sources

- `LINES` in `figures.py`: one entry per line with its refs, per-board quantity and routes; the sources are the JLC
  parts database dated 2026-11-21, the DigiKey API queried 2026-11-21, the JLC sourcing-service pages
  (manifest id `jlcpcb-global-sourcing-howto`) and the datasheets cited per route by manifest
  id and PDF page (`datasheets/manifest.yaml`).
- `runs/par-09/notes.md` (untracked): the findings the data was typed from.
- The target set `analysis/targets/default.yaml` (`board_quantity`).

## Outputs

- `build/` (generated): `routes_1.png` to `routes_5.png` (the route tables), the other tables and figures,
  `build/facts.json`.
- `writeup.md`, `deck.yaml`, and `reports/archive/03_sourcing.pdf`, `.pptx`, `_ppt.pdf` (built, not committed).

## Tests

- No test checks the report's numbers: they are data typed from the par-09 findings, each route with its source.
- `./run tools/build_report.py analysis/03_sourcing --check` validates the deck and the write-up references.

## Known gaps

- The data is a 2026-11-21 snapshot typed into `figures.py`; it is not re-read from the databases, so a rebuild gives
  the same numbers whatever the stock is today. The current stock check is `analysis/14_parts_availability`.
- A route marked "user-fetch, no page yet" rests on a datasheet that was not on file when it was written.
- The source notes (`runs/par-09/notes.md`) are not committed.
- No test of the report numbers.
