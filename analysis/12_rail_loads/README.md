# 12_rail_loads: runbook

par-11: does the Coilank APS0650M330A (L5, L6, L7) hold the real operating current of the buck rails 1V0 (U17), 3V8
(U18) and 5V6 (U19) on the 2-RX (`kicad/`) and the 1-RX (`kicad-1rx/`) boards? The rail load budget, the inductor
ripple and peak, and the pass marks. Python models only; no circuit simulation. Archived report (`archive: true`).

**Superseded by `analysis/31_power` (ana-01).** The canonical power-tree model is `analysis/31_power`: it covers the 2-RX
board only, from the netlist, with the bucks, regulators, thermal, temperature audit and 12 V input. This folder is
retired: `fallback: true` takes it out of the `build_all` set, and its test file (`test_rail_loads`) is removed.
The 1-RX board is shelved. Its `sim/*.json` files stay because `analysis/15_rx1_powerup` and `analysis/16_adc_2rx` read
them; its last report stays in `reports/archive/`.

## Rebuild everything

```
./run tools/build_report.py analysis/12_rail_loads
```

Runs `figures.py`, which re-runs `currents.build()` and `loads.build()` itself (so the figures cannot drift from the
model) and reads `sim/consumers.json` and `sim/vccint.json`; writes `build/` and builds
`reports/archive/12_rail_loads.pdf`, `.pptx` and `_ppt.pdf` (gitignored). Seconds; no simulator and no KiCad.

Order to rerun everything from the inputs: steps 1 to 4, then the rebuild. Step 1 reads both schematics with
`kicad-cli`.

## Simulations and models

There is no circuit simulation and no `.asc`, `.cir` or `.net` file here: each step is a Python model with its
equations below.

1. **Consumers per buck rail** (`consumers.py`, a netlist walk). Exports the netlists of `kicad/fmcw3.kicad_sch` and
   `kicad-1rx/fmcw3_1rx.kicad_sch` with `kicad-cli` (headless) and follows each buck inductor output through ferrite
   beads, 0 ohm links, the RF chokes and the LDOs to every part it feeds; an LDO passes its load plus its ground
   current back to its input rail. On the 1-RX the decided changes of `parts/rx1_changes.csv` are applied on paper.
   - `./run python3 analysis/12_rail_loads/consumers.py --check`
   - Writes `sim/consumers.json`.
2. **Current per consumer** (`currents.py`, a table). Each row is typical and maximum, with its source: a datasheet
   (manifest id and PDF page), power / V, `computed` (Ohm's law, or C V f with 10 pF per output at 40 MHz), a stated
   `bound`, or the FPGA core of step 3.
   - `./run python3 analysis/12_rail_loads/currents.py --check` (`--show` prints the table)
   - Writes `sim/currents.json` (read by `analysis/15_rx1_powerup/powerup_sim.py` and `analysis/16_adc_2rx/power.py`).
3. **FPGA core current, 1V0** (`vccint.py`). Typical: VCCINT + VCCBRAM of the routed Vivado power report of the
   firmware repo (a copy in `sim/fw_power_routed.rpt`). Worst case: ICCINTQ 155 mA + ICCBRAMQ 4 mA
   (`amd-ds181-artix7-datasheet` Table 5) plus the report's dynamic current times K_TOGGLE = 4.
   - `./run python3 analysis/12_rail_loads/vccint.py --check` (`--show`; `--fetch` refreshes the report copy from
     `davidmhunt/fmcw3-ckflight-fw` with `gh api`, which needs network and a GitHub login and changes the stored copy)
   - Writes `sim/vccint.json`.
4. **Rail loads, ripple and pass marks** (`loads.py`). DC load per rail = the sum of its consumer rows (plus the
   FPGA core on 1V0); ripple dIL = Vout (VIN - Vout) / (VIN L fsw) (`ti-lmr51420-datasheet` eq. 10, PDF p.18), VIN
   12 V, L 33 uH less 20 %, fsw 500 kHz and 1.1 MHz; peak = DC + dIL / 2. Pass marks from the APS0650M330A row
   (`coilank-aps1040m330a-datasheet` p.6, definitions p.1): peak at most 0.60 x Isat (2.118 A), DC at most 2/3 x
   Irms (1.547 A) and 2 A (`ti-lmr51420-datasheet` p.1); fault case: the high-side current limit 2.7 / 3.5 / 5.1 A
   (p.5) against Isat.
   - `./run python3 analysis/12_rail_loads/loads.py --check` (`--show`)
   - Writes `sim/loads.json`.

No GUI: these are tables and equations. To see the parts a rail feeds, open `kicad/fmcw3.kicad_sch` or
`kicad-1rx/fmcw3_1rx.kicad_sch` in the KiCad Schematic Editor on the host.

## Inputs and sources

- `kicad/fmcw3.kicad_sch` and `kicad-1rx/fmcw3_1rx.kicad_sch`, read headless; `parts/rx1_changes.csv`;
  `analysis/11_board_1rx/rx2_dnp.py` (its netlist parser).
- `sim/fw_power_routed.rpt`: copy of FMCW3.runs/impl_1/top_module_power_routed.rpt of the firmware repo
  `davidmhunt/fmcw3-ckflight-fw` (read only).
- Datasheets by manifest id and page, per consumer row in `currents.py` (each row names its own), and for the
  model: `ti-lmr51420-datasheet` (p.1, p.5, p.14, p.18), `coilank-aps1040m330a-datasheet` (p.1, p.6),
  `amd-ds181-artix7-datasheet` (Tables 5 and 6), `st-ld39200-datasheet` (divider values), the KENTO LED sheets
  (`kento-kt-0603-led-datasheet` p.3).

## Outputs

- `sim/` (committed): `consumers.json`, `currents.json`, `vccint.json`, `loads.json`, `fw_power_routed.rpt`.
- `build/` (generated): `summary.csv`, `peak_vs_limit.png`, `consumers_*.png`, `build/facts.json`.
- `writeup.md`, `deck.yaml`, and `reports/archive/12_rail_loads.pdf`, `.pptx`, `_ppt.pdf` (built, not committed).

## Tests

The test file `test_rail_loads` was removed when this analysis was retired (ana-01 step 7): its checks (rail sums, ripple by
equation 10 on a hand-worked case, peak = DC + ripple / 2, the fault case) moved to `tests/test_power.py` for the 2-RX
board, which is the only board `analysis/31_power` covers. The 1-RX figures of this folder are no longer tested. Each
script's own checks remain: the `--check` commands above.

## Known gaps

- No circuit simulation: the loads are a table, the ripple an equation (continuous conduction).
- Step 1 (`consumers.py --check`) fails on today's trees (par-19 run, 2026-12-03): the assertion at `consumers.py`
  line 171 stops on U23, whose input feeds now include `Net-(U23-EN)` besides `/3V8` (the script expects only buck
  rails; a schematic change since it was written put an enable net there). `sim/consumers.json` is therefore not regenerated by a rerun; the stored file is the one the tests and
  the report read. Steps 2 to 4 and the tests pass and leave the committed files unchanged.
- The FPGA core current rests on a Vivado report made without an activity file (confidence Low); the worst case is a
  stated bound (K_TOGGLE = 4), not a datasheet number. The final design's report replaces it.
- `bound` rows have no datasheet number (each states its reason in `currents.py`).
- The LMR51420 variant was open when this ran; both 500 kHz and 1.1 MHz are reported and the pass mark uses the
  larger ripple (the fitted part is the 1.1 MHz YFDDCR, see `analysis/20_adc_2rx_apply/psrr.py`).
