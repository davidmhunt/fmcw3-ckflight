# 11_board_1rx: runbook

rx1-02: what turns the 2-RX board (`kicad/`) into the 1-RX board (`kicad-1rx/`): U8 as the AD9237BCPZ-40, receive
chain 2 not fitted, every placed line in JLC stock for `board_quantity` boards; each change with its evidence, its
check and its layout work; and whether the board can stream raw or decimated samples to the PC. Archived report
(`archive: true`). Its scripts are also used by later analyses (15, 16, 12).

**The LTC2292 input-stage models are superseded by `analysis/34_if_adc` (ana-04).** `adc_input_sim.py` and the LTC2292
numbers of `adc_numbers.py` moved there (2-RX netlist, one source-impedance model, worst-case corners, tests in
`tests/test_if_adc.py`). This folder keeps its change-list tools (`rx1_changes.py`, `rx2_dnp.py`, `stock_lines.py`,
`data_path.py` and the cap, place and route spaces); the 1-RX AD9237, the 3V0 load and the U39 figures stay here as the
record of the shelved 1-RX. The old copies are not updated; its report stays in `reports/archive/`. The old copies are kept, not deleted, until ana-11 archives this folder
as a whole: this folder's `figures.py` and `rx1_changes.py` import `adc_numbers.py`, the 2-RX input study (adc_input of analysis 16) imports
`adc_input_sim.py`, and `tests/test_rx1_adc_numbers.py` tests the 1-RX numbers of the shelved board, so they stay with the folder (they move
to the archive folder with it, ana-11).

## Rebuild everything

```
./run tools/build_report.py analysis/11_board_1rx
```

Runs `figures.py`, which reads only the stored results (`sim/adc_input.json`, `sim/rx2_dnp.json`,
`sim/stock_lines.json`, `sim/data_path.json`) and `adc_numbers.py` / `rx1_changes.py` (imported, not run as
writers); it runs no simulator and reads no KiCad file. Writes `build/` and builds
`reports/archive/11_board_1rx.pdf`, `.pptx` and `_ppt.pdf` (gitignored). Under a minute.

Order to rerun everything from the inputs: steps 1 to 9 below, then the rebuild. Step 2 runs in the `fmcw3-sim`
image (22 LTspice runs); steps 5 and 7 read the KiCad boards with pcbnew (native); step 6 needs the cached JLC
parts database.

## Simulations and models

1. **ADC numbers** (`adc_numbers.py`, Python hand calculations): the 3V0 rail load, SNR to noise density, dynamic
   range (front-end noise and ADC noise in rss; the decimation by 20 gains 10 log10(20) = 13.01 dB), the input
   limits (VCM VREF/2 to (AVDD + VREF)/2, half a 40 MHz period, half an LSB). Constants from `adi-ad9237-datasheet`
   (p.3, p.4, p.7, p.16, p.18), `adi-ltc2293-2292-2291-datasheet`, `ti-lp5907-datasheet`, each with its page.
   - `./run --native python3 analysis/11_board_1rx/adc_numbers.py` (prints the tables; writes nothing)
   - Test: `./run uv run pytest tests/test_rx1_adc_numbers.py -q`.
2. **IF amplifier into the ADC** (`adc_input_sim.py`, LTspice through spicelib). The kept receive chain from the
   `kicad/` netlist: mixer IF port as a Thevenin source (49.9 ohm || 120 ohm per side, `adi-adl5802-datasheet` p.3),
   L14/L15 2.2 uH, C36 2.2 nF, C37/C38 10 nF, R31/R38 1 k, U45 C/D (LTspice's LT6231 subcircuit from `LTC2.lib`,
   which the LT6232 symbol uses), R39/R40 10 k with C39/C40 5 pF, R98/R100 49.9 ohm, C166 to C168 100 pF, into the
   ADC as a switched-capacitor load. Cases: today (LTC2292 load, `adi-ltc2293-2292-2291-datasheet` p.16, bias from
   its VCMA pin, p.4) and rx1 (AD9237 load: 7 pF per pin, 5 pF switched, `adi-ad9237-datasheet` p.3, p.16 Figure 35;
   bias from the 1 k / 1 k divider on 3V0). AC, noise and transients: settling with the sample capacitor kept or
   reset, switch Ron swept, overdrive.
   - `./run --sim sh -c "xvfb-run -a python3 -u analysis/11_board_1rx/adc_input_sim.py"`
   - Writes `sim/adc_input.json` (2 cases, 8 sanity checks against hand calculations; exits non-zero when one
     fails). Test: `test_sim_results_on_file_pass_their_checks` in `tests/test_rx1_adc_numbers.py`.
3. **Decoupling on the U8 supply nets today** (`supply_decoupling.py`, netlist and board positions read as text):
   - `./run --native python3 analysis/11_board_1rx/supply_decoupling.py` (prints; writes nothing).
4. **Receive chain 2 parts** (`rx2_dnp.py`, a netlist walk). Exports the `kicad/` netlist with `kicad-cli` and walks
   the signal path from each antenna port through passives, baluns, LNAs, the ADL5802 channel pairs
   (`adi-adl5802-datasheet` p.6 Table 3) and the LT6232 amps; parts reached only from P2 are receive chain 2.
   - `./run python3 analysis/11_board_1rx/rx2_dnp.py`
   - Writes `sim/rx2_dnp.json`. Test: `./run uv run pytest tests/test_rx1_rx2_dnp.py -q` (needs kicad-cli).
5. **Room for the 10 uF caps at the AD9237** (`cap_space.py`, pcbnew grid search on `kicad-1rx/fmcw3_1rx.kicad_pcb`
   with the AD9237 LFCSP-32 assumed at the old U8 centre).
   - `./run --native python3 analysis/11_board_1rx/cap_space.py`
   - Writes `cap_space.csv`. No test.
6. **JLC stock of every 1-RX line** (`stock_lines.py`): the `kicad-1rx/` BOM with the changes of steps 2 and 4 applied
   on paper, each line against the JLC parts database (`parts/check_jlc.py`, cached database) for stock of at least
   qty x `board_quantity`; JLC-stocked options for each failure with class, datasheet and check.
   - `./run python3 analysis/11_board_1rx/stock_lines.py`
   - Writes `sim/stock_lines.json` (the database date is inside). A rerun reads today's cached database, so its
     stock numbers differ from the stored ones. Test: `./run uv run pytest tests/test_rx1_stock_lines.py -q`.
7. **Board room and routes for new parts** (pcbnew grid search and a grid router over the real 1-RX board):
   `place_space.py` finds spots for R993 and R996 next to U39 pin 5 (0.1 mm grid, 6 mm radius, pads plus 0.15 mm
   clear); `route_space.py` routes each new connection (trace 0.15 mm, clearance 0.15 mm, vias 0.46 / 0.254 mm,
   cost length + 2 mm per via; it also routes the pads `analysis/15_rx1_powerup/place_fix.csv` places).
   - `./run --native python3 analysis/11_board_1rx/place_space.py`
   - `./run --native python3 analysis/11_board_1rx/route_space.py`
   - Write `place_space.csv`, `route_space.csv` and `build/route_*.png`. No test; the PNGs show each route on each
     layer. To look at a spot or a route on the board, open `kicad-1rx/fmcw3_1rx.kicad_pcb` in the KiCad PCB Editor on
     the host and go to the coordinates of the CSV row.
8. **Data path** (`data_path.py`, arithmetic): raw 40 MSPS x 12 bit and the decimated stream against the FT2232H
   synchronous FIFO (`ftdi-ft2232h-datasheet` p.1, p.26, p.31, p.32) and the FPGA buffers; firmware facts from
   `davidmhunt/fmcw3-ckflight-fw` at commit cb7f097 (read only).
   - `./run --native python3 analysis/11_board_1rx/data_path.py`
   - Writes `sim/data_path.json`. Test: `./run uv run pytest tests/test_rx1_data_path.py -q`.
9. **The change list** (`rx1_changes.py`): writes `parts/rx1_changes.csv` and the `rx1-` keys of
   `parts/choices.json` from the stored results of steps 4 and 6 and the decisions coded in the script (later
   directives added their rows here, F1c to F4e of rx1-05 included).
   - `./run python3 analysis/11_board_1rx/rx1_changes.py`
   - Rewrites both committed files; `git diff` shows whether a rerun changed them. Test:
     `./run uv run pytest tests/test_rx1_changes.py -q` (the CSV, the choices and `docs/board-changes.md` agree).

No `.asc`, `.cir` or `.net` file is kept here: the netlist of step 2 is generated by `netlist()` in
`adc_input_sim.py` in a temporary folder inside the container (Known gaps).

## Inputs and sources

- `kicad/fmcw3.kicad_sch` and `kicad/fmcw3.kicad_pcb` (steps 3, 4), `kicad-1rx/fmcw3_1rx.kicad_sch` and
  `kicad-1rx/fmcw3_1rx.kicad_pcb` (steps 5 to 7), read headless.
- `parts/rx1_changes.csv` (DNP rows for the searches), `parts/choices.json`, `parts/check_jlc.py` and the cached JLC
  parts database (parts/cache/jlcpcb/, gitignored), the target set `analysis/targets/default.yaml`.
- The pin map (step 2 of rx1-02) is data in `figures.py`, each row with its manifest id and page.
- Datasheets by manifest id and page: `adi-ad9237-datasheet` (p.3, p.4, p.7, p.8, p.10, p.16, p.18, p.20, p.21),
  `adi-ltc2293-2292-2291-datasheet` (p.3, p.4, p.16), `adi-adl5802-datasheet` (p.3, p.6), `adi-lt6232-datasheet`
  (p.3), `ti-lp5907-datasheet`, `ftdi-ft2232h-datasheet` (p.1, p.12, p.26, p.31, p.32), `amd-ug470-7series-config`
  (p.22, p.81), `amd-ds181-artix7-datasheet` (p.3).
- The step notes: `runs/rx1-02/notes.md` (untracked).

## Outputs

- `sim/` (committed): `adc_input.json`, `rx2_dnp.json`, `stock_lines.json`, `data_path.json`.
- Folder CSV (committed): `cap_space.csv`, `place_space.csv`, `route_space.csv`; and `parts/rx1_changes.csv`,
  `parts/choices.json` (step 9).
- `build/` (generated): the report figures and tables (for example `build/change_summary.csv`,
  `build/pin_map.csv`), the `route_*.png` of step 7, `build/facts.json`.
- `writeup.md`, `deck.yaml`, and `reports/archive/11_board_1rx.pdf`, `.pptx`, `_ppt.pdf` (built, not committed).

## Tests

- ADC numbers (3V0 load, SNR to noise, dynamic range, input limits) and the stored LTspice result's checks:
  `./run uv run pytest tests/test_rx1_adc_numbers.py -q`.
- Receive chain 2 parts: `./run uv run pytest tests/test_rx1_rx2_dnp.py -q`.
- Stock lines and options: `./run uv run pytest tests/test_rx1_stock_lines.py -q`.
- Data path (raw does not fit the FT2232H FIFO, decimated does): `./run uv run pytest tests/test_rx1_data_path.py -q`.
- The change list against `docs/board-changes.md`: `./run uv run pytest tests/test_rx1_changes.py -q`.

## Known gaps

- No openable LTspice schematic: the netlist of step 2 is generated in /tmp/rx1_adc_sim inside the container and
  removed with it; no `.asc` is drawn. The circuit is `netlist()` in `adc_input_sim.py`.
- The sampling-switch on-resistance and the sample capacitor's state at the start of a track phase are assumptions
  (swept); the mixer's own noise and the RF chain are not modelled (rf-01).
- `cap_space.csv`, `place_space.csv` and `route_space.csv` have no test.
- Stock numbers are a dated database read; a rerun of step 6 gives today's numbers.
- Par-19 run (2026-12-03): a rerun of step 4 (`rx2_dnp.py`) on today's `kicad/` (which par-16 changed: U8 is the
  AD9238, U39 the RT9013) writes a different `sim/rx2_dnp.json` (1312 lines added, 172 removed: for example the
  `adc_channel_b_parts` list now holds many more parts, including capacitors C1, C100 ...), and a rerun of step 6 writes a different `sim/stock_lines.json` (database
  2026-12-02 instead of 2026-11-22). Neither changed file was committed; the stored files are the rx1-02 results the
  report and the tests read. Steps 1 to 3, 5, 7 to 9 reproduce their committed files exactly.
- The 1-RX schematic has since been changed by rx1-03; this report describes the change list, not today's
  `kicad-1rx/` (see `analysis/19_schematic_changes`).
