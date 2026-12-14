# reports/

Built report PDFs, `.pptx` decks and deck PDFs for the analyses in `analysis/`. ERC/DRC output
lives in `checks/`, not here. Each analysis `NN_name` builds `NN_name.pdf` (the write-up),
`NN_name.pptx` (the deck) and `NN_name_ppt.pdf` (the deck exported by LibreOffice Impress
headless, in the `fmcw3-tools` image).

## Current reports

Which report belongs to which analysis, and its status, is in [`analysis/INDEX.md`](../analysis/INDEX.md). The current
ones are:

- `30_requirements`, `31_power`, `32_sequencing`, `33_rf_chain`, `34_if_adc`, `35_supply_noise`: the ana goal, read in
  that order.
- `13_parts_final`: the record of the parts decisions on both boards, one section per decision
  (deck `13_parts_final_ppt.pdf`, report `13_parts_final.pdf`), built from
  `parts/final_parts.csv` and `parts/reports/decisions/decisions.yaml`.
- `14_parts_availability`: the availability report (stock and price snapshot).
- `18_impedance`, `19_schematic_changes`: the RF impedance study and the schematic change record.

Built files of superseded analyses (`15_rx1_powerup`, `16_adc_2rx`, `17_rf_chain`, `20_adc_2rx_apply`,
`22_runbooks`) may still sit in this folder from earlier builds; they are not current. Each build also writes
`NN_name.build.json` beside its files (commit, dirty flag, freshness, UTC date); `./run tools/build_all.py --check`
lists any built report older than the last commit of its analysis.

## Archive

`reports/archive/` holds the older analyses, whose `deck.yaml` has `archive: true`:
`00_baseline`, `01_parts`, `02_pa`, `03_sourcing`, `11_board_1rx`, `12_rail_loads`,
`20_adc_2rx_apply`. Their sources stay in `analysis/`; `build_all.py` and `build_report.py` write them
to `reports/archive/`. `20_adc_2rx_apply` is the AD9238 fallback record (par-20): `fallback: true`
keeps it out of `build_all.py`, and it is built from a worktree at `f9f6565` (its README).
`reports/archive/mockups/` keeps the Rev A review mockups of par-13 and par-14 (untracked build
outputs, moved there 2026-12-01 once the real decks were accepted).

## Built locally, never committed

`reports/*.pdf` and `reports/*.pptx` are gitignored (so is `NN_name_ppt.pdf`, and LibreOffice
`.~lock*` files). Git LFS was tried and refused (`origin` is
a public fork, and GitHub rejects LFS uploads to it), and binaries do not belong in normal git
history, so the sources are committed and the outputs are rebuilt on demand.

Rebuild everything (every `analysis/NN_*/` with a `deck.yaml`):

```
./run tools/build_all.py              # build all into reports/
./run tools/build_all.py --check      # validate all, build nothing
./run tools/build_report.py analysis/NN_name [--targets NAME] [--check]   # one analysis
```

Only this README is tracked in this folder.
