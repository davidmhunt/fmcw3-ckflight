# `analysis/sequencing/` — power-up, power-down and cross-rail pins (`brd-03`)

Screens how the rails of the 2-RX board come up, go down and drive each other's pins, as built (`SEQ-01` to `SEQ-07`). Built in steps; this file lists what each step has added.

## Hand-overs
- **Consumes:** `power` (rail set points by case, load currents, 12 V input and regulator output capacitance), `thermal` (FPGA junction temperature, which sets the VCCO-VCCAUX allowance),
  `supply_noise` (pin ripple; it has no entry for the U50 and U51 sense pins, so `inputs.sense_ripple_bound(rail)` states a bound per pin: the largest entry of the same regulator family and tree). Read by `inputs.py`, never recomputed.
- **Publishes:** `analysis/_shared/handover/sequencing.yaml` (step 9).

## Layout
`inputs.py` reads the hand-overs and the netlist (enable, power-good and supervisor connections, the divider and bypass network of every adjustable regulator, the nets that join parts on different rails);
`parts_seq.py` is the table of datasheet constants (manifest id, PDF page, quoted text), checked against the PDF pages by `tests/test_parts_seq.py`;
`sim/digitise.py` reads the LD39200 start-up oscillograms (Figures 23 and 24, p.13) with `mutool` (native only); `views.py` turns model output into rows and `coverage.yaml`;
`survey.py` assembles `sim/survey.json`; `run.py` is the driver `tools/analyze.py` calls.
Steps 2 and 3 add `analysis/_shared/sim/spice/regulators_seq.lib`, `models/powerup.py` with `sim/powerup.py` and `sim/powerup.cir` (SEQ-01), and `models/supervisors.py` (SEQ-02).

## Commands
```bash
./run uv run python tools/analyze.py sequencing
./run uv run python analysis/sequencing/inputs.py                  # what the hand-overs and the netlist give
./run uv run python analysis/sequencing/survey.py --coverage       # rewrite coverage.yaml from views.py
./run --native uv run python analysis/sequencing/sim/digitise.py --check
./run uv run pytest -q analysis/sequencing/tests
```

## Steps 4 and 5 (SEQ-03, SEQ-04)

- `models/removal.py`, `sim/removal.py`, `sim/removal.cir`, `sim/removal/*.json`: 12 V removal from the running state (44 runs: 22 corners, each with the PA on and with the PA off; 28 sheets-only runs and 16 with assumed paths; adapter unplugged or switched off at the wall with 100 to 2200 uF, loads `r`, `ci`, `hd`, `ha`, assumed OUT-to-IN diodes and ADJ clamps `lo` and `hi`; the counts are `cross_rail.corner_counts()`).
  `sim/tran.py` is the one runner for both decks (thinned waveform, statistics of the full run).
- `models/cross_rail.py`: the level difference over time of every checked cross-rail net, from the stored runs of SEQ-01 and SEQ-03; every other cross-rail group of the netlist is classified (same rail, single part, USB, RF, detector) and tested.

## Steps 6 to 8 (SEQ-05, SEQ-06, SEQ-07)

- `models/usb_backpower.py` (SEQ-05): every net VBUS reaches is derived from the netlist (J1 and R82 to U33 BCBUS7 with R83 to GND; no regulator, no ESD part, no second chip), the FT2232H supply of each pin group, the BCBUS7 divider
  at USB 2.0's 4.75 to 5.25 V (a named standard value, not on file), the current and 3V3D level through an assumed clamp to VCCIO (the sheet shows none), and the DP and DM level against 3.63 V.
- `models/dip.py`, `sim/dip.py`, `sim/dip.cir`, `sim/dip/*.json` (SEQ-06): the removal deck with the source switch closing again after a dip of 10 us to 1 s (five families: cable switch typical, fast and slow corners, adapter dropout,
  FPGA loads held; plus two double dips for the supervisor re-trigger). 57 runs of about 12 s each; `./run uv run python analysis/sequencing/sim/dip.py --run` makes the missing ones.
- `models/states.py` (SEQ-07): the table of 33 states (nothing connected, USB only, and 4 depths of the digital side x analogue x RF x PA and mixer supplies, 31 powered), each judged from rows of SEQ-01 to SEQ-06;
  the reason for the enumeration is in the module docstring.
