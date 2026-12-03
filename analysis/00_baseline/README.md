# 00_baseline: runbook

The foundation goal's first report: the state of the FMCW3 board as inherited from `ckflight/FMCW3-Kicad`, before any review work: how
many ERC and DRC items it carries, what they mean, and which goal handles each. Archived report (`archive: true`).

## Rebuild everything

```
./run tools/build_report.py analysis/00_baseline
```

Runs `figures.py`, which reads `checks/baseline.json` and writes `build/erc_types.csv`, `build/drc_types.csv`,
`build/counts_by_type.png`, `build/summary.csv`, `build/folder_map.csv`, `build/roadmap.csv` and
`build/facts.json`, then builds `reports/archive/00_baseline.pdf`, `.pptx` and `_ppt.pdf` (gitignored). Seconds; no
KiCad run: the counts are the recorded baseline.

## Simulations and models

None: no simulation, no model and no `.asc`, `.cir` or `.net` file. The counts come from KiCad's ERC and DRC:

1. **ERC and DRC against the baseline** (`checks/run_checks.sh`, `kicad-cli sch erc` and `kicad-cli pcb drc` on
   `kicad/`, compared by type with `checks/baseline.json`). It passes when error counts are not above the baseline,
   with 0 unconnected items and 0 schematic-parity issues; warning counts are printed only.
   - `./run checks/run_checks.sh`
   - It reads today's `kicad/`, which later directives changed, so its counts are today's, not the inherited ones of
     the report. It writes its reports under `checks/` (see `checks/README.md`).
   - The baseline itself was recorded once with `--record` (native KiCad 10.0.5); re-recording it would change the
     report and is not part of a rerun.

To look at an item in the GUI: open `kicad/fmcw3.kicad_pro` in KiCad on the host and run Inspect > Electrical Rules
Checker (schematic) or Design Rules Checker (board); the item types are those of `build/erc_types.csv` and
`build/drc_types.csv`.

## Inputs and sources

- `checks/baseline.json`: ERC and DRC counts by type, recorded with KiCad 10.0.5 by `checks/run_checks.sh`.
- The meaning and the goal of each item type: the table `INFO` in `figures.py`.
- The target set `analysis/targets/default.yaml` (shown; no result depends on it).

## Outputs

- `build/` (generated): `erc_types.csv`, `drc_types.csv`, `counts_by_type.png`, `summary.csv`, `folder_map.csv`,
  `roadmap.csv`, `build/facts.json`.
- `writeup.md`, `deck.yaml`, and `reports/archive/00_baseline.pdf`, `.pptx`, `_ppt.pdf` (built, not committed).

## Tests

- The baseline comparison logic of the gate, on fixture JSON: `./run uv run pytest tests/test_baseline_compare.py -q`.
- The report's numbers are the counts of `checks/baseline.json` copied by `figures.py`; `--check` on the rebuild
  command validates the deck and write-up references. No test compares the report with the file.

## Known gaps

- DRC is nondeterministic: `solder_mask_bridge` jitters by +/-1 on identical input, so a fresh DRC run need not equal
  the baseline's warning count.
- The report describes the board as inherited; `kicad/` has changed since (par-12, par-16, par-17), so a fresh check
  gives other counts.
- No test of the report numbers against `checks/baseline.json`.
