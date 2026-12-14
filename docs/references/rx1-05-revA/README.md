# rx1-05 revision mockup and explorations (with the user, 2026-12-01)

Worked through with the user before rx1-05 was revised. The revision builds the real figures, runs
and slides from the records; these scripts are the reference, not the build. Outputs go to
`reports/temp/` (untracked).

- `rx1_power_figs.py`: the 1-RX power tree (what feeds and what enables each rail, the loads on
  each rail) and the power-up / power-down timelines from `analysis/15_rx1_powerup/sim/powerup.json`.
- `build_rx1_power_mock.py`: the mockup slides on the CPSL@Duke template (helpers from
  `../par-13-revA/build_revA.py`): power tree, power-up and power-down step by step, the order
  tables with "where the requirement comes from" (damage limit or recommendation) and "how solid"
  (simulation, datasheet times, schematic), and the F1c slides (part, placement, options, FPGA
  power-up held by design).
- `sup_place_fig.py`: the TPS3808G09 (SOT-23-6) drawn at the F1c spot of `place_fix.csv` on the
  1-RX board (bottom side, 7.7 mm from U23 EN). The spot was searched with a SOT-23-5; SENSE moves
  to the far side on the SOT-23-6.
- `f4e_explore.py`: LTspice on top of `powerup_sim.py`: Schottky clamps from VIN+, VIN-, CLK and
  PDWN to 3V0 with F1c and F3a, two corners x two U39 models, and the CLK edge and duty at 40 MHz
  with the diode capacitance. Assumed BAT54-class model (Is 2e-8, N 1.05, Rs 3, Cjo 10 pF).
- `f4e_nof3a.py`: the CLK Schottky with and without F3a in steady state.

Results seen with the user (2026-12-01, assumed diode models):
- 12 V removal with F1c + F3a + BAT54 on VIN, CLK and PDWN: 0.00 mA into the AD9237 clamps on
  every pin, corner and U39 model; pins at most +0.12 V (TI U39 model) / +0.03 V (one-way U39)
  above AVDD + 0.3 V. Without diodes (F1c + F3a): VIN 12 mA, CLK 12 mA (TI model).
- CLK at 40 MHz, 2 % corner, F3a: 2.98 V high, 50.1 % duty, 0.85 ns edges; with BAT54 on CLK:
  50.9 %, 1.87 / 1.60 ns rise / fall. BAT54 on CLK without F3a conducts every cycle (0.21 mA mean
  nominal, 0.84 mA at the 2 % corner); with F3a 0.004 / 0.08 mA.

Run from the repo root:

    ./run --native python3 -I docs/references/rx1-05-revA/rx1_power_figs.py
    ./run --native uv run python -I docs/references/rx1-05-revA/build_rx1_power_mock.py
    ./run --native python3 docs/references/rx1-05-revA/sup_place_fig.py
    ./run --sim sh -c "xvfb-run -a python3 -u docs/references/rx1-05-revA/f4e_explore.py"
