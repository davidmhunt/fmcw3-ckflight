# ana-02: Power sequencing, up and down, with the regulator start-up modelled as built
Status: approved
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_sequencing.py -q && ./run tools/build_report.py analysis/32_sequencing --check
Hardware: none

## Goal
The power-up and 12 V removal behaviour of both boards, simulated with every regulator starting
the way the fitted parts make it start: rail order, each ramp time, the supervisor timing and the
stress on the ADC pins. It holds when the `32_sequencing` report states each of these against its
limit for both boards at the worst case, corrects the rx1-05 numbers that change, and finding P3
and the sequencing part of I5 are answered in `docs/findings.md`.

## Steps
1. Move the simulators into `analysis/32_sequencing`: `analysis/15_rx1_powerup` (`powerup_sim.py`,
   `chosen_sim.py`, `sequence.py`, `bat54c.py`, `passcheck.py`), and the 2-RX rail and supervisor
   model of `analysis/20_adc_2rx_apply` (`powerup.py`, `powerup_board.py`) with its AD9238 pin
   checks replaced by the LTC2292's; one runner for both boards from the netlists.
2. Start-up models as built: the adjustable LD39200s with their bypass capacitors (C96, C97, C99
   from OUT to ADJ; st-ld39200-datasheet Figures 23 and 24 and the R times C of each divider), the
   fixed LD39200 U25, the LP5907s, the TPS7A4901 with its soft-start capacitor, the LMR51420
   soft-start spread; every capacitor at its derated value; loads from ana-01.
3. Limits, written first in `limits.py` of the folder: rail order and ramp-time window from
   amd-ds181-artix7-datasheet (Table 7 and the power-on sequence), VCCO minus VCCAUX, each ADC
   pin's absolute maximum. The clamp current an ADC pin tolerates is in no datasheet on file: state
   the criterion used and its source, or raise it for the user as the goal rule says.
4. Runs, both boards, power-up and 12 V removal, over the corner set (supervisor delay ends,
   soft-start spread, tolerance, hot and cold): rail order; each rail's ramp time; supervisor
   release times; ADC pin over-voltage and clamp currents (the 1-RX AD9237 with its clamps D8
   and D9; the 2-RX LTC2292, which has no clamps, against its absolute maximum and the clamp
   current its datasheet states); the 1-RX PDWN low level against D9 leakage at the maximum
   ambient using the worst-case leakage, not the typical curve; the FPGA-driven control pins of
   the 2-RX LTC2292 while 3V0 is down.
5. Options, evaluated and not applied: C97 (and C96, C99) at 100 nF; the R992 value or D9B removed.
6. Tests (`tests/test_sequencing.py`: the start-up time constants and supervisor times by hand;
   netlist and `.asc` agreement), report and deck with runbook, `docs/findings.md`, a dated
   correction note on the `docs/board-changes.md` rows whose rx1-05 numbers change, and
   `15_rx1_powerup` and the power-up part of 20 retired as the goal rule says.

## Acceptance
- The simulated 1V8, 3V3A and 5V start-up with the bypass capacitors matches the datasheet's
  Figure 24 time scale, and a test checks each time constant by hand.
- Every rail's ramp time is stated against the DS181 Table 7 window for both boards, at the worst
  case.
- The report lists each rx1-05 statement that changes, with the old and new value.
- Every simulated circuit has a netlist and an `.asc` that a test shows to be the same circuit.
- P3 ends confirmed, corrected or closed in `docs/findings.md`; each option of step 5 has a result.
- The deck has no more than 25 slides.

## Out of scope
- Any change to the schematics. Bench measurement (the bring-up procedure takes the probe list).
- Steady-state ripple and noise (ana-05).

## Allowed commands
- `./run *`

## Log
