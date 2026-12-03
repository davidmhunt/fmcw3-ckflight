# 02_pa: runbook

par-07: Qorvo has discontinued the TQP5525 used as U14 (sheet tx). Which replacement meets the board's own
requirements (band 5.60 to 5.90 GHz, 25 dBm at the antenna, the /5V supply, enable and detector pins), and what
would each cost the board in changes? Archived report (`archive: true`). The choice is the user's.

## Rebuild everything

```
./run tools/build_report.py analysis/02_pa
```

Runs `figures.py`, which reads `candidates.yaml` and the target set and writes the requirements table, the
comparison table and one slide figure per candidate into `build/` (`build/comparison.csv` among them), then builds
`reports/archive/02_pa.pdf`, `.pptx` and `_ppt.pdf` (gitignored). Seconds; no KiCad, simulator or network.
`analysis/13_parts_final` reads `build/comparison.csv` of this analysis, so build this one first.

## Simulations and models

None: no RF simulation, no model and no `.asc`, `.cir` or `.net` file. The comparison is a table of datasheet
numbers in `candidates.yaml`, with simple level arithmetic stated in its rows:

- Gain needed = output power at U14 minus the drive at RFIN: about 25.5 dBm - (-7.2 dBm) = 32.7 dB (35.7 dB at the VCO
  minimum), with the drive from the VCO (`adi-hmc431lp4-datasheet` p.1), the resistive splitter (computed from R9,
  R11, R12), the PAT1220 attenuator (`pat1220-attenuator-datasheet` p.1) and an assumed 0.5 dB output loss.
- Each candidate is compared at P1dB and Psat at 5.8 GHz (FMCW is constant-envelope), with its supply current against
  U22 and FB4, its footprint and pinout against U14's, and its stock and price for `board_quantity` boards (JLC
  parts database and DigiKey API, read 2026-11-21).

The U14 connections in `candidates.yaml` were read once from the schematic netlist (sheet tx, `kicad-cli`); to see
them, open `kicad/fmcw3.kicad_sch` in the KiCad Schematic Editor on the host and go to the tx sheet.

## Inputs and sources

- `candidates.yaml`: requirements and candidate figures, each with its source (manifest id and PDF page, the
  schematic net, or the database and its date).
- The target set `analysis/targets/default.yaml` (band, TX power, `board_quantity`).
- Datasheets by manifest id: `qorvo-tqp5525-datasheet` (p.1, p.2, p.3, the baseline), the candidate datasheets named
  per row of `candidates.yaml` (pages there), `st-ld39200-datasheet` (p.1, p.6, p.9),
  `murata-blm18pg181sn1d-datasheet` (p.1), `adi-hmc431lp4-datasheet` (p.1), `pat1220-attenuator-datasheet` (p.1).
- `parts/decisions.csv` (the user's report of the discontinuation, 2026-11-21).

## Outputs

- `build/` (generated): the requirement and comparison tables (`build/comparison.csv`), the per-candidate figures,
  `build/facts.json`.
- `writeup.md`, `deck.yaml`, and `reports/archive/02_pa.pdf`, `.pptx`, `_ppt.pdf` (built, not committed).

## Tests

- No test checks the numbers of `candidates.yaml` or the report: each is a datasheet reading with its page, for the
  reviewer to check against the PDF.
- `./run tools/build_report.py analysis/02_pa --check` validates the deck and the write-up references (every
  figure and table exists, the text fits).

## Known gaps

- No RF simulation of the PA in the chain: the gain and power figures are datasheet values; the level plan is rf-01.
- The 0.5 dB loss from U14 to the SMA is assumed (the printed coupler has no datasheet), and the PAT1220 is rated
  DC to 3 GHz only, so the drive at 5.8 GHz is an estimate.
- Stock and price are the 2026-11-21 reads; they move.
- No test of the report numbers.
