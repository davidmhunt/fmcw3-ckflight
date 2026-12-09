# 32_sequencing: runbook

How the rails of the 2-RX board come up and go down: the start-up of each regulator with its bypass capacitor, the order and
ramp time of the FPGA rails against DS181, the supervisors, and what the LTC2292's pins see while its supply is down, with the
three 1-RX sequencing fixes sized for the 2-RX. Made by directive ana-02 (goal analysis). It retires `analysis/15_rx1_powerup`
(the 1-RX record, kept as a fallback) and the power-up part of `analysis/20_adc_2rx_apply`.

## Rebuild everything

The report and deck rebuild from the stored results in a minute and need no simulator:

```
./run tools/build_report.py analysis/32_sequencing
```

It reads `sim/*.json` (the stored results of the runs below), `limits.py`, `port_rows.csv` and the findings register, and writes
`build/` (figures, tables, `facts.json`), `deck.yaml`, and `reports/32_sequencing.pdf`, `.pptx` and `32_sequencing_ppt.pdf`
(not committed). The runs themselves need the simulator image and take from minutes to about an hour each; they are listed next.

## Simulations and models

In the order they run. The export of `kicad/` is read through `analysis/31_power/netlist.py` (kicad-cli, natively); the sim image has
LTspice but no kicad-cli, so the native steps write `sim/netlist.json` and `sim/startup_inputs.json` for the image to read.

- `powerup_board.py`: the board facts (values, nets) from the export; `verify()` lists any difference between what the models assume and the export.

```
./run --native python3 analysis/32_sequencing/powerup_board.py
./run --native python3 analysis/32_sequencing/powerup.py --netlist-only
```

- `limits.py`: every limit with its datasheet and page, written before any result (open limits are marked open). `./run --native python3 analysis/32_sequencing/limits.py` prints the table.
- `startup.py`: each adjustable LD39200 (U22, U23, U24) and the TPS7A4901 as a behavioural LTspice model with its divider and bypass capacitor, against the hand solution
  tau = R1 x CBYP and the datasheet's Figures 23 and 24 (`ld39200_fig23.csv`, `ld39200_fig24.csv`, read by `read_fig24.py`). Writes `sim/startup_inputs.json` and `sim/startup.json`.

```
./run --native python3 analysis/32_sequencing/startup.py --inputs
./run --sim sh -c "xvfb-run -a python3 -u analysis/32_sequencing/startup.py"
```

- `powerup.py`: the whole tree through power-up and 12 V removal, over the corner set (40 cases). Writes `sim/powerup.json`. It builds on the shared models of `powerup_sim.py` (BUCK, LD39, TPS3808, the LP5907 wrapper), copied here from the 1-RX analysis (which keeps its copy as the record), and `bat54c.py` (the BAT54C diode fitted to `bat54c_curves.csv`).

```
./run --sim sh -c "xvfb-run -a python3 -u analysis/32_sequencing/powerup.py"
```

- `verdicts.py`: the worst case over the corner set against `limits.py`: rail order, ramp window, supervisor release, VCCO minus VCCAUX, pin margins. `passcheck.py` is the pass check on a waveform. `sequence.py` (with `sequence.csv`, `fixes.csv`, `place_fix.csv`) is the 1-RX order map, kept as the record.

```
./run --native python3 analysis/32_sequencing/verdicts.py
```

- `options.py`: C97, C96, C99 at 100 nF over the corner set. Writes `sim/options.json`.

```
./run --sim sh -c "xvfb-run -a python3 -u analysis/32_sequencing/options.py"
```

- `port.py` and `port_rows.py`: the clock divider (F3a), the clamp diodes (F4e) and the enables from 3V0 sized for the LTC2292 and simulated with and without each; `port_rows.csv` holds the rows for the first change list. `chosen_sim.py` is the 1-RX run of the same fixes, kept for the record.

```
./run --sim sh -c "xvfb-run -a python3 -u analysis/32_sequencing/port.py"
./run --native python3 analysis/32_sequencing/port_rows.py
```

- `circuits.py`: writes and checks the LTspice schematics that go with the netlists. Each simulated circuit has a netlist and a schematic, at the typical corner (the other corners, options and fix
  variants are the same circuits with other element values, written by the same functions): `sim/powerup_asbuilt.cir` with `sim/powerup_asbuilt.asc` (the board as built, which step 4's verdicts come from),
  `sim/powerup_case.cir` with `sim/powerup_case.asc` (the board with the chosen fixes), `sim/port_all_case.cir` with `sim/port_all_case.asc` (the board with all three fixes),
  `sim/ldo_u22.cir` with `sim/ldo_u22.asc`, `sim/ldo_u23.cir` with `sim/ldo_u23.asc` and `sim/ldo_u24.cir` with `sim/ldo_u24.asc` (each adjustable regulator alone), `sim/tps_u21.cir` with `sim/tps_u21.asc` (U21 alone),
  `sim/ldo_fig23.cir` with `sim/ldo_fig23.asc` and `sim/ldo_fig24.cir` with `sim/ldo_fig24.asc` (the datasheet's test circuits), with the symbols `sim/seq_*.asy`. The test compares each pair element by element and node by node
  with a Python re-reader of the schematic geometry; LTspice itself has not been asked to read the schematics back.
  `circuits.py` writes the schematic from the netlist, and `--check` fails if a committed file differs. LTspice names a subcircuit instance `X` followed by the schematic's name, so a netlist LTspice
  writes from the schematic differs from the committed one only by that prefix.

```
./run uv run python analysis/32_sequencing/circuits.py --check
./run --sim-gui ltspice analysis/32_sequencing/sim/ldo_u23.asc
```

  Open the schematic with the second command and run the transient (the stop time is on the `.tran` line): the node `out` reaches 90 % of its final value at 42.9 ms (typical corner, by hand), and the
  other schematics open the same way (`sim/powerup_case.asc`: probe `v1v8`, `v1v0`, `v3v3d` for the order; the pins of U8 for the margins).
- `figures.py`: the tables, charts, `facts.json` and `deck.yaml`; it runs no simulator.

## Inputs and sources

- `kicad/fmcw3.kicad_sch` exported through `analysis/31_power/netlist.py` (read, never written); the loads of `analysis/31_power/sim/currents.json`; the local temperature of each part in `analysis/31_power/local_temperature.csv`; the capacitor models of `analysis/31_power`.
- Datasheets by manifest id and page: `amd-ds181-artix7-datasheet` (order p.8, Table 7 p.9), `adi-ltc2293-2292-2291-datasheet` (limits p.2, Note 3 p.5), `st-ld39200-datasheet` (Figures 23 and 24 p.13, EN p.7), `ti-tps3808-datasheet`, `ti-tps7a49-datasheet`, `nexperia-bat54-datasheet`.
- `docs/board-changes.md` rows of the 1-RX (rx1-05) and `parts/rx1_changes.csv` for the fixes ported in step 6; the part numbers of the fixes from `parts/out/availability/2026-12-08/lines.csv`.
- The target set (`analysis/targets/`) for the 12 V range.

## Outputs

- `sim/startup_inputs.json`, `sim/startup.json`, `sim/powerup.json`, `sim/options.json`, `sim/port.json`, `sim/netlist.json`: stored results (committed). `port_rows.csv`: the three change-list rows.
- `sim/*.cir`, `sim/*.asc`, `sim/*.asy`: the circuits, as above.
- `build/`: figures, tables and `facts.json` (generated, gitignored). `writeup.md` and `deck.yaml`: the report text and the deck (25 slides, with Methods and a How to reproduce slide).
- `reports/32_sequencing.pdf`, `.pptx`, `32_sequencing_ppt.pdf`: built, not committed. `docs/findings.md`: P3, P23 to P25 and N4 to N6 end here.

## Tests

- Everything here: `./run uv run pytest tests/test_sequencing.py -q`.
- Time constants, 90 % times and the supervisor times by hand: the tests `test_hand_*` of the same file; the netlist and schematic agreement: `test_circuit_*`; the findings and the correction note: `test_findings_*` and `test_board_changes_note`.
- The findings register: `./run uv run pytest tests/test_findings.py -q`. The deck standard: `./run uv run pytest tests/test_deck_standard.py -q`.
- The 1-RX record that stays with the retired folder: `./run uv run pytest tests/test_rx1_powerup.py -q`.

## Known gaps

- The 0402 470 nF bypass capacitors have no DC-bias curve on file, so the fast end of the 1V8 ramp is a bound (35.0 ms), not a result.
- The clamp current the LTC2292's logic pins tolerate is in no datasheet on file (finding P24); the runs report it and judge the voltage only. This is the user's decision.
- The clamp diodes inside the LTC2292 are not specified: weak, typical and strong diodes bracket them.
- The real ramp of 3V3D and the order at a sudden 12 V loss are not measured; they need the bench.
- The LP5907 and LT6231 models are the vendor's files; their schematic symbols are drawn here as boxes.
- The `.asc` files have not been opened in LTspice: the agreement with the `.cir` is shown by the Python re-reader of `circuits.py` (`read_asc`), not by LTspice writing the netlist back.
- `powerup_sim.py`, `chosen_sim.py`, `sequence.py`, `bat54c.py` and `passcheck.py` are also in `analysis/15_rx1_powerup` (copied, not moved; see that README); a test fails if the copies diverge.
