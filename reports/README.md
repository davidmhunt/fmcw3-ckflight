# reports/

Built report PDFs, `.pptx` decks and deck PDFs for the analyses in `analysis/`. ERC/DRC output
lives in `checks/`, not here. Each analysis `NN_name` builds `NN_name.pdf` (the write-up),
`NN_name.pptx` (the deck) and `NN_name_ppt.pdf` (the deck exported by LibreOffice Impress
headless, in the `fmcw3-tools` image).

## Current parts reports

- `13_parts_final`: the record of the parts decisions on both boards, one section per decision
  (deck `13_parts_final_ppt.pdf`, report `13_parts_final.pdf`), built from
  `parts/final_parts.csv` and `analysis/13_parts_final/decisions.yaml`.
- `14_parts_availability`: the par-14 availability report (stock and price snapshot).
- `15_rx1_powerup`: the rx1-05 power-up analysis (awaiting review); it stays current.

## Archive

`reports/archive/` holds the older analyses, whose `deck.yaml` has `archive: true`:
`00_baseline`, `01_parts`, `02_pa`, `03_sourcing`, `11_board_1rx`, `12_rail_loads`,
`20_adc_2rx_apply`. Their sources stay in `analysis/`; `build_all.py` and `build_report.py` write them
to `reports/archive/`. `20_adc_2rx_apply` is the AD9238 fallback record (par-20): `fallback: true`
keeps it out of `build_all.py`, and it is built from a worktree at `f9f6565` (its README); no built
copy exists yet because the deck template was missing.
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
