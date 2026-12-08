# 31_power: runbook

ana-01: the power tree of the 2-RX board (`kicad/`), read from today's netlist: the load on every rail, then (later
steps of ana-01) the bucks, regulators, thermal, temperature audit and the 12 V input. This is the state after step 1
(loads). Python models; no circuit simulation. The folder replaces `analysis/12_rail_loads` and the power part of
`analysis/16_adc_2rx`; those are retired in the last step of ana-01.

## Rebuild everything

```
./run python3 analysis/31_power/consumers.py --check
./run python3 analysis/31_power/vccint.py --check
./run python3 analysis/31_power/currents.py --check
./run python3 analysis/31_power/loads.py --check
```

Order matters: each step reads the `sim/` file of the one before. The report and deck (`tools/build_report.py
analysis/31_power`) come with the last step of ana-01; `deck.yaml` does not exist yet, so `tools/build_all.py` does not
build this folder.

## Simulations and models

There is no circuit simulation and no `.asc`, `.cir` or `.net` file here: each step is a Python model.

1. **Netlist** (`netlist.py`). `kicad-cli sch export netlist` of `kicad/fmcw3.kicad_sch`, headless, parsed into parts
   (value, MPN, LCSC number, sheet) and nets. Every other module reads its part values and connections from it.
   - `./run python3 analysis/31_power/netlist.py`
2. **Consumers per rail** (`consumers.py`). Follows each regulator output (12 V after FB11, the bucks U17 to U19, the
   LDOs U20 to U25 and U39, U21) through ferrite beads and 0 ohm links to every part it feeds; an LDO passes its load
   plus its ground current back to its input rail. `EXPECTED` lists the refdes, value and pin-net pairs the model
   depends on; the build stops when the netlist differs.
   - `./run python3 analysis/31_power/consumers.py --check` (`--show` prints the walk). Writes `sim/consumers.json`.
3. **FPGA core current, 1V0** (`vccint.py`). Typical: VCCINT + VCCBRAM of the routed Vivado power report of the
   firmware repo (copy in `sim/fw_power_routed.rpt`). Worst case: ICCINTQ 155 mA + ICCBRAMQ 4 mA
   (`amd-ds181-artix7-datasheet` Table 5) plus the report's dynamic current times K_TOGGLE = 4.
   - `./run python3 analysis/31_power/vccint.py --check` (`--fetch` refreshes the report copy from
     `davidmhunt/fmcw3-ckflight-fw` with `gh api`: needs network and a GitHub login, and changes the stored copy).
     Writes `sim/vccint.json`.
4. **Current per consumer** (`currents.py`). One row per (part, supply path), typical and maximum, with a manifest id
   and PDF page, or `computed` (Ohm's law on netlist values, C V f), `bound` (stated allowance), `step3` (the FPGA
   core) or `unknown`. The QPA9501 (U14) is `unknown`: its datasheet gives the supply current only at 22 dBm average
   (`qorvo-qpa9501-datasheet` p.2), not at the required TX power (`tx_power_min_dbm` of `limits.yaml`); the 22 dBm row
   is carried as a floor and every total is reported with and without it.
   - `./run python3 analysis/31_power/currents.py --check` (`--show`). Writes `sim/currents.json`.
5. **Rail loads and the 12 V budget** (`loads.py`). DC load per rail, inductor ripple (`ti-lmr51420-datasheet` eq. 10)
   and peak against the APS0650M330A pass marks (`coilank-aps1040m330a-datasheet` p.6), buck efficiency from the
   datasheet curves (p.7, read from graphs), the 12 V current at 12 V and at the lowest input, and the load on every
   LDO against its rating.
   - `./run python3 analysis/31_power/loads.py --check` (`--show`). Writes `sim/loads.json`.

No GUI: these are tables and equations. To see the parts a rail feeds, open `kicad/fmcw3.kicad_sch` in the KiCad
Schematic Editor on the host.

## Inputs and sources

- `kicad/fmcw3.kicad_sch`, read headless (nothing is written under `kicad/`).
- `analysis/targets/limits.yaml` through `tools/limits.py`: the 12 V input range (`supply_min_v`, `supply_max_v`) and
  the TX power (`tx_power_min_dbm`).
- `sim/fw_power_routed.rpt`: copy of FMCW3.runs/impl_1/top_module_power_routed.rpt of the firmware repo
  `davidmhunt/fmcw3-ckflight-fw` (read only).
- Datasheets by manifest id and page, per row in `currents.py`, and for the model `ti-lmr51420-datasheet`,
  `coilank-aps1040m330a-datasheet`, `st-ld39200-datasheet`, `ti-lp5907-datasheet`, `ti-tps7a49-datasheet`,
  `ti-tps3808-datasheet`, `tdk-mpz2012s101a-datasheet`.

## Outputs

- `sim/` (committed): `consumers.json`, `currents.json`, `vccint.json`, `loads.json`, `fw_power_routed.rpt`.
- Later steps of ana-01 add the other models, `temperature_audit.csv`, `local_temperature.csv`, `writeup.md` and
  `deck.yaml`.

## Tests

`./run uv run pytest tests/test_power.py -q`:

- The netlist dependency: the refdes, values, nets and part numbers the model depends on, and that the model's own
  check fails when one differs (`test_netlist_has_the_parts_the_model_depends_on`,
  `test_model_expectations_hold_and_fail_when_the_netlist_differs`).
- Each load row has a datasheet page, typical and maximum; the rows are the parts of today's netlist; the QPA9501 is
  unknown with its 22 dBm floor.
- Rail sums and ripple against hand calculations written in the test (`test_5v6_rail_hand_sum`,
  `test_12v_direct_loads_hand_sum`, `test_ripple_hand_worked_5v6_500khz`).
- Each script's own checks: the `--check` commands above.

## Known gaps

- The QPA9501 supply current at the required TX power is not on file; the 5V6 rail, the 12 V current and the U22 load
  are lower bounds until it is (vendor data or a bench measurement). Raised as a finding at the end of ana-01.
- Typical and maximum are nominal-voltage figures with the datasheet maximum where one exists; the worst case over
  the 12 V range, the temperature and component tolerance is done per check in the later steps.
- The buck efficiency is read from graphs for 3.3 V and 5 V outputs; 3.8 V, 5.6 V and 1 V are estimates.
- The FPGA core current rests on a Vivado report made without an activity file (confidence Low); the worst case is a
  stated bound (K_TOGGLE = 4), not a datasheet number.
- `bound` rows have no datasheet number (each states its reason in `currents.py`).
- The ferrite bead and the rows of parts with no maximum in their datasheet (U10, U6, U8 OVDD, Y2) use the nearest
  datasheet figure or a computed bound, stated in each row's note.
