# `analysis/bringup/` — probe access, rail-isolation options and the first power-up (`brd-12`)

Screens the test access of the 2-RX board against the netlist and the board file, sets the three rail-isolation options of `PLAN.md` section 5 side by side (none chosen) and matches every powered state they create to a state `sequencing` judged (`BRU-01` to `BRU-04`). It publishes no hand-over; it generates `docs/bringup-procedure.md`.

## Hand-overs
- **Consumes:** `power` (rail set points, rail and regulator currents), `sequencing` (`safe_powered_states`), `clocks` (clock frequencies, probe levels), `digital_io` (enable, reset and power-good polarity, configuration and JTAG). Read by `inputs.py`, never recomputed.
- **Reads, never writes:** the live netlist (`kicad-cli` export of `kicad/fmcw3.kicad_sch`, `analysis/_shared/netlist.py`) and the board file `kicad/fmcw3.kicad_pcb` (text, no `pcbnew`; pad position = footprint position plus the rotated pad offset, the transform of `analysis/_shared/board_geometry.py`).
- **Publishes:** nothing.

## Layout
- `inputs.py` — the four hand-overs, the netlist, the board pads, the screening distance (`ground_reach_mm`, 5.0 mm: `PLAN.md` Rule 9 says "nearby" and gives no number; the user sets it).
- `models/access.py` — `BRU-01`: net selection rule (rail, supply, power-good, enable, reset, configuration, clock), probe-pad choice (dedicated test point, through-hole pin, passive pad, IC pad; then the shortest distance to a ground pad), `PLAN.md` Rule 9 (a rail without a test point is out of range) and section 5 (no pad on an RF or IF net, the VCO tune line or the PLL loop filter), and where the board file is behind the schematic.
- `models/isolation.py` — `BRU-02`: options (a), (b), (c) with the same fields: breaks, regulators and parts touched (from the netlist), stages, powered states.
- `models/stages.py` — `BRU-03`: the staged first power-up (ladder read from `sequencing.yaml`, expected voltage per test point, 12 V current limit per stage, clocks, enable/reset/power-good levels), every value with its hand-over field; values no hand-over publishes are gaps (BU8).
- `models/bench.py` — `BRU-04`: the RF reading points of the TX, LO and receive chains (u.FL taps only; connector footprints of the board file are access today) and the bench measurements the open findings ask for (finding id, instrument, access today, from `spec/findings.yaml`).
- `views.py`, `survey.py` — rows, `coverage.yaml`, `sim/survey.json`. `run.py` — driver for `tools/analyze.py`.

## Commands
```bash
./run uv run python tools/analyze.py bringup
./run uv run python analysis/bringup/inputs.py
./run uv run python analysis/bringup/survey.py --set ground_reach_mm=3   # what-if, writes nothing
./run uv run pytest -q analysis/bringup/tests
```
