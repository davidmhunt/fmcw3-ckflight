# 01_parts: runbook

The first parts report (the BOM and availability tools and the par-03 choices): does every BOM line of the FMCW3 board have an exact, orderable part number; which lines can
JLCPCB assemble, which must be consigned from DigiKey or soldered by hand; what do they cost for `board_quantity`
boards; and which choices are left for the user? Archived report (`archive: true`).

## Rebuild everything

```
./run tools/build_report.py analysis/01_parts
```

Runs `figures.py`, which reads `parts/out/availability.csv`, `parts/out/bom.csv`, `parts/decisions.csv` and
`parts/choices.json` and writes the charts and tables into `build/` (it stops when `availability.csv` and `bom.csv`
differ in line count, or when a user-choice row of `decisions.csv` has no choice), then builds
`reports/archive/01_parts.pdf`, `.pptx` and `_ppt.pdf` (gitignored). Seconds; no network: it reads the stored
`parts/out/` files. `analysis/13_parts_final` reads `build/choice_*.csv` of this analysis, so build this one first.

## Simulations and models

None: no simulation, no model and no `.asc`, `.cir` or `.net` file. The steps:

1. **BOM and availability** (`parts/bom.py`): groups the BOM from the `kicad/` schematic (`kicad-cli`, headless) and
   checks every line against DigiKey (API, keys in `.env`) and the JLCPCB parts database; one verdict per line (JLC
   assemble, consign from DigiKey, hand-solder, unresolved). This rewrites the committed `parts/out/` files from
   today's schematic, so it is not part of a rebuild of this report (Known gaps); the tools are covered by their
   tests:
   - `./run uv run pytest tests/test_bom.py tests/test_jlc.py tests/test_digikey.py -q`
2. **Report tables** (`figures.py`): the verdict chart, the route table, every BOM line, the suffix decisions with
   datasheet and page, the lines for the user to obtain, the risky lines, and the cost: unit price x parts needed per
   line from the source that stocks the full quantity (JLC, DigiKey, and the cheapest mix), and one option table per
   user choice from `parts/choices.json` (its cells `{REF.field}` filled from `availability.csv`).
   - Run by the rebuild command.

To look at a line in the GUI: open `kicad/fmcw3.kicad_sch` in the KiCad Schematic Editor on the host and find the
refs of the row in `build/bom_lines.csv`.

## Inputs and sources

- `parts/out/bom.csv` and `parts/out/availability.csv` (written by `parts/bom.py`; JLC database and DigiKey API read
  2026-11-21 for the report as built then).
- `parts/decisions.csv`: part numbers and the datasheet manifest id and page behind each suffix.
- `parts/choices.json`: the option tables of the user choices (par-03 step 2 findings).
- The target set `analysis/targets/default.yaml` (`board_quantity`).

## Outputs

- `build/` (generated): the verdict and route charts, `build/bom_lines.csv`, `build/suffix_decisions.csv`,
  `build/obtain.csv`, `build/risky.csv`, `choice_<key>.csv` and `.png` per user choice, `build/facts.json`.
- `writeup.md`, `deck.yaml`, and `reports/archive/01_parts.pdf`, `.pptx`, `_ppt.pdf` (built, not committed).

## Tests

- The BOM grouping, the JLC and DigiKey lookups and the verdict rules:
  `./run uv run pytest tests/test_bom.py tests/test_jlc.py tests/test_digikey.py -q`.
- The report itself: `./run tools/build_report.py analysis/01_parts --check` (references and text fit). No test
  compares the report's counts and costs with the files.

## Known gaps

- A rebuild reads today's `parts/out/` and `parts/decisions.csv`, which later directives (par-04, par-12, par-13)
  have rewritten; the archived report as first built (2026-11-21) is not reproduced exactly.
- Stock and price move; the report is a dated read.
- No test of the report numbers.
