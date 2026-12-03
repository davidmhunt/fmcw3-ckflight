# 19_schematic_changes: runbook

par-17: which schematic changes are applied to the 2-RX (`kicad/`) and 1-RX (`kicad-1rx/`) boards, why, on whose
decision, with what evidence, and what the user does in Update PCB on each board. A record, not a simulation: it
computes no performance number.

## Rebuild everything

```
./run tools/build_report.py analysis/19_schematic_changes
```

Runs `figures.py`, which reads `register.yaml` and the records, exports netlists and schematic PDFs of four git
states of `kicad/` and `kicad-1rx/` (`git archive`, read only) and of today's tree with `kicad-cli`, renders sheet
crops with Ghostscript, reads both boards headless with pcbnew (the par-13 helpers), runs the strict BOM check
(`parts/bom.py` with `--offline --check`) on each board, and writes `build/`, `build/facts.json` and `deck.yaml` (edit `register.yaml` or
`figures.py`, not the deck). Then it builds `reports/19_schematic_changes.pdf`, `.pptx` and `_ppt.pdf`
(gitignored). Several minutes on a cold `build/geom/` cache. Nothing under `kicad/` or `kicad-1rx/` is written. The
deck needs `reports/templates/CPSL@Duke_Template.pptx` (not committed; keep a copy at that path).

`figures.py` stops the build when an applied csv row belongs to no item or to two, a cited row of
`docs/board-changes.md` is missing or names no commit, or the rows not applied differ from `NOT_APPLIED` in
`tests/test_rx1_netlist.py`.

## Simulations and models

None: no circuit simulation and no `.asc`, `.cir` or `.net` file. The steps inside `figures.py`, all headless:

- **Netlist differences** between the git states S0 to S3 (par-04 fields, par-12 and rx1-03 changes, par-17
  changes): `kicad-cli sch export netlist` of each state, compared part by part and net by net; each directive's
  difference may contain only the parts its rows name.
- **Sheet images**: `kicad-cli sch export pdf` of each state rendered with Ghostscript, the same crop for before and
  today, changed parts boxed (`analysis/13_parts_final/sch_geom.py`).
- **Board images and the Update PCB list**: the board files read with pcbnew (`analysis/13_parts_final/board_geom.py`)
  and compared with the schematic today; the SW1 and SW2 fit against the KiCad library footprint
  Button_Switch_SMD:SW_SPST_B3U-1000P.
- **Strict BOM**: `parts/bom.py` with `--offline --check` per board (cached JLC and DigiKey data; no network).

To look at a change in the GUI: open `kicad/fmcw3.kicad_sch` or `kicad-1rx/fmcw3_1rx.kicad_sch` in the KiCad
Schematic Editor on the host and find the reference named in `register.yaml`; the boards are
`kicad/fmcw3.kicad_pcb` and `kicad-1rx/fmcw3_1rx.kicad_pcb`. The BOM check runs only inside `figures.py`, with
its output in `build/`: run without `--out`, `parts/bom.py` would rewrite the committed `parts/out/` files.

## Inputs and sources

- `register.yaml`: one item per applied change, by board (why, decision, evidence, fit; names its csv rows and its
  board-changes row) and the git states.
- Change rows: `parts/par03_changes.csv` (par-12), `parts/rx1_changes.csv` (rx1-03), `parts/par17_changes.csv`
  (par-17); the par-04 part-number fields.
- `docs/board-changes.md`: the status and commit of every change.
- `kicad/` and `kicad-1rx/` today and at the git states of `register.yaml`.
- The directive Logs of par-04, par-12 and rx1-03 and `runs/par-17/notes.md` (untracked).
- Datasheets cited per item in `register.yaml` (for example `ti-tps7a49-datasheet` p.5, p.6, p.14 for the U21
  divider R306 / R307).

## Outputs

- `build/` (generated): `sch_<key>.png` (before and today), `board_<key>.png`, `sw_fit.png`, `overview.png`,
  `par04_fields.png`, every table as CSV (for example `build/par04_fields.csv`), `build/facts.json`, and the cache
  `build/geom/` (git states, netlists, PDFs, renders, board geometry).
- `deck.yaml` (written by `figures.py`), `writeup.md`, and `reports/19_schematic_changes.pdf`, `.pptx`, `_ppt.pdf`
  (built, not committed).

## Tests

- The par-17 netlist difference is exactly the rows of `parts/par17_changes.csv`, and R306 / R307 give 10.07 V:
  `./run uv run pytest tests/test_par17_changes.py -q`.
- The 1-RX netlist difference is the rows of `parts/rx1_changes.csv`, with the rows not applied (`NOT_APPLIED`):
  `./run uv run pytest tests/test_rx1_netlist.py -q`.
- The 2-RX par-12 difference is the rows of `parts/par03_changes.csv`: `./run uv run pytest tests/test_par03_changes.py -q`.
- The report's own consistency (every applied row in one item, every cited board-changes row present with a commit):
  the stop conditions of `figures.py`, run by the rebuild command.

## Known gaps

- No test reads `build/facts.json` of this report; its numbers are checked only by the stop conditions of
  `figures.py` and the netlist tests above.
- The par-04 edit counts of its Log are 27 higher than the netlist shows on each board; the cause was not found
  (section 3 of the write-up).
- The rebuild command fails on today's tree (par-19 run, 2026-12-03): `figures.py` stops with "par-17 2-RX: parts with
  no row: C19, C20, ... U8, U39 ...", because par-16 changed the 2-RX schematic after the register's last git state, so
  the 2-RX netlist difference holds parts no row of `register.yaml` names. The tests of the Tests section pass.
- Update PCB has not been run on either board: the board images show the boards before it.
