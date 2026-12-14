# 14_parts_availability: runbook

par-14, reworked by par-21: for every fitted BOM line of the 2-RX board (`kicad/`), which of three routes it takes
(JLC stock; buy now through JLC global sourcing; needs a replacement; plus the hand-soldered SMA line, DigiKey direct),
which lines are at risk, what changed since the last stock check, and the purchase list to act on. A stock check,
not a simulation. The 1-RX is shelved (the user, 2026-12-08) and is not checked here.

## Rebuild everything

```
./run tools/build_report.py analysis/14_parts_availability
```

Runs `figures.py`, which reads `parts/out/routes.csv`, `parts/out/purchase_list.csv`, the latest snapshot folder
under `parts/out/availability/` (through `avail_data.py`) and `actions.yaml`, draws the route chart, the stock chart
and one board map per follow-up (the par-13 code of `analysis/13_parts_final/figures.py`, reading `kicad/` headless,
nothing is written there), writes `deck.yaml` (`deck_gen.py`) and `build/facts.json` (`writeup_gen.py`), then builds
`reports/14_parts_availability.pdf`, `.pptx` and `_ppt.pdf` (gitignored). About one minute; no simulator. It stops when
a line that needs words (needs a replacement, at risk, or marked buy now) has no entry in `actions.yaml`. Edit
`actions.yaml`, never `deck.yaml`. The deck needs `reports/templates/CPSL@Duke_Template.pptx` (not committed; keep a
copy at that path). The deck follows `docs/design-review-decks.md` (`standard: design-review`, `reference: true`, no
slide cap): title, purpose and decisions needed, the bottom line (counts per route; the buy-now purchase list), how a
line gets its route, one slide per follow-up line tagged "Line N" (most important first: decisions, then real supply
risks, then lines flagged only for a missing second source; `avail_data.Item.rank`), what changed since the last check
(the FPGA is bought), risks and actions; then Backup (check times, one table per route, stock against need, the at-risk
lines, the shelved 1-RX on one slide, how to reproduce). Stock on main slides carries the day of the check; the time is
only in Backup. The full tables are in the PDF appendix and in `parts/out/*.csv`.
Env `FMCW_ROUTES`, `FMCW_PURCHASE`, `FMCW_AVAIL_SNAPSHOT` and `FMCW_AVAIL_DIR` name other inputs.

The rebuild uses the stored files and touches no network. A new stock check is step 1 below; it adds a snapshot
folder and rewrites the routes, so the report then shows the new numbers.

## Simulations and models

None: no circuit simulation and no `.asc`, `.cir` or `.net` file. The model is the route rule of
`parts/sourcing_routes.py`, in the order the steps run:

1. **Stock check** (`parts/availability_report.py`, `parts/watch.py`). JLC stock from the JLC parts database (a daily
   snapshot), DigiKey stock from the DigiKey API (keys in `.env`, never printed); a new dated snapshot folder.
   - `./run parts/availability_report.py --check` validates the inputs only (no snapshot written).
   - `./run parts/availability_report.py --refresh` downloads today's JLC database (about 190 MB) and asks DigiKey; it
     never overwrites a snapshot. `./run parts/watch.py` checks the watched parts and the substitutes.
   - Test: `./run uv run pytest tests/test_availability_report.py -q`.
2. **Routes and purchase list** (`parts/sourcing_routes.py`). Need = refs per board x boards; spares from
   `parts/spares.csv` (no default); route: hand-soldered is DigiKey direct, JLC stock (plus what the JLC library holds)
   at or above need + spares is JLC stock, else DigiKey at or above it is global sourcing, else needs a replacement;
   at risk and buy now as in the file's header comment.
   - Third stock source, between JLC stock and DigiKey: `parts/global_stock.csv`, hand-kept sightings in JLC global
     sourcing (date, MPN, stock, where seen, who; the U30 row of 2026-12-08, 59, the user). A row covers a line the
     same way as the other sources (stock at or above need + spares), is never summed with them, and its note carries
     the date and, when older than the stock check, its age in days. The format check is
     `sourcing_routes.check_global_stock()`, run by the tests.
   - `./run parts/sourcing_routes.py --live` writes `parts/out/routes.csv`, `parts/out/purchase_list.csv` and the table
     in `docs/par-03-choices.md`; `./run parts/sourcing_routes.py --offline` uses the cached answers;
     `./run parts/sourcing_routes.py --purchase-only` rebuilds the purchase list from the routes file.
   - Test: `./run uv run pytest tests/test_sourcing_routes.py -q`.
3. **Report text and deck** (`avail_data.py` loads the data and pairs the lines that need words with `actions.yaml`;
   `deck_gen.py` and `writeup_gen.py` write the deck and the text from the same builders).
   - `./run python3 analysis/14_parts_availability/deck_gen.py` rewrites `deck.yaml` alone (the rebuild does it too).
   - Test: `./run uv run pytest tests/test_availability_deck.py -q`.

To look at a line in the GUI: the board map in the deck names the reference; open `kicad/fmcw3.kicad_pcb` in the KiCad
PCB Editor on the host and find it. Check every buy-now and at-risk JLC line on the JLC web page before acting: the
database lags the live site.

## Inputs and sources

- `parts/out/routes.csv` and `parts/out/purchase_list.csv` (written by `parts/sourcing_routes.py` from the stock check
  of 2026-12-08), `parts/spares.csv` (the user's spare counts), `parts/inventory.csv` (what the JLC parts library holds,
  from the user's export of 2026-12-08), `parts/final_parts.csv` (the fitted rows), `parts/watch.csv` (the candidates).
- The snapshot `parts/out/availability/2026-12-08/` (`summary.json`, `provenance.md`, `changes.csv`) and the previous
  one `parts/out/availability/2026-12-01/`.
- `actions.yaml`: the words of every line that needs them (why, ways, closes, decision).
- The JLC parts database (cached under `parts/cache/jlcpcb/`, gitignored) and the DigiKey API answers (cached under
  `parts/cache/digikey/`); the target set `analysis/targets/default.yaml` (`board_quantity`).
- `kicad/` board for the maps (read only).

## Outputs

- `parts/out/routes.csv`, `parts/out/purchase_list.csv`, `parts/out/availability/<date>/` (committed by the stock
  steps).
- `build/` (generated): `routes.png`, `stock_need.png`, `board_<key>.png`, `build/figures.json`, `build/facts.json`,
  the cache `build/geom/`.
- `deck.yaml` (written by `deck_gen.py`), `writeup.md`, and `reports/14_parts_availability.pdf`, `.pptx`, `_ppt.pdf`
  (built, not committed).

## Tests

- The counts per route recompute from `routes.csv` and the purchase list, the deck opens on purpose, the bottom line and
  the purchase list, one follow-up slide per line that needs words in order of importance, the FPGA is held and not on
  the purchase list, the main slides carry the day and not the time, the 1-RX is one Backup slide, no identifier in
  the follow-up text, no old wording, no slide cap: `./run uv run pytest tests/test_availability_deck.py -q`; the
  design-review standard: `./run uv run pytest tests/test_deck_standard.py -q`.
- The records behind both decks (U30 held and not on the purchase list, the global-sourcing rows read with their date
  and who, both decks on the design-review standard): `./run uv run pytest tests/test_par22_records.py -q`.
- The route rules, the purchase list against the inventory, every fitted line in one route, no spare count without a
  row in `parts/spares.csv`: `./run uv run pytest tests/test_sourcing_routes.py -q`.
- The status rules of the snapshot tool: `./run uv run pytest tests/test_availability_report.py -q`.
- The stock numbers themselves are data read from the JLC database and DigiKey; no test can recompute them.

## Known gaps

- Stock moves daily and the JLC database lags the live site; pre-order status is not in the database. A new check
  changes every number of the report.
- The 2-RX row R19 of `parts/final_parts.csv` (the old reference of C308, par-12) is marked not fitted, so it is not a
  route line; the capacitor is the C308 line.
- The snapshot tool still writes 1-RX lines into the snapshot folder; this report ignores them.
- `parts/sourcing_routes.py --live` asks DigiKey for every line. DigiKey stock reads `not listed` where DigiKey has
  no such part (generic resistors, for example; not flagged for stock) and `not asked` where the line has no
  manufacturer part number to ask for (the header J2); a figure of 0 is a listed part with no stock, and that is
  flagged at risk (under twice the need). DigiKey times are the times of the cached answers.
- No circuit or model to open in a GUI.
