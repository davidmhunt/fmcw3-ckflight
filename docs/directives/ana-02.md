# ana-02: Power sequencing, up and down, with the regulator start-up modelled as built
Status: approved
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_sequencing.py -q && ./run tools/build_report.py analysis/32_sequencing --check
Hardware: none

## Goal
The power-up and 12 V removal behaviour of the 2-RX board, simulated with every regulator starting
the way the fitted parts make it start: rail order, each ramp time, the supervisor timing and the
stress on the ADC pins. It holds when the `32_sequencing` report states each of these against its
limit at the worst case, corrects the rx1-05 numbers that change in the `docs/board-changes.md`
rows the 2-RX port uses, and finding P3 is answered in `docs/findings.md`.

## Steps
1. Move the simulators into `analysis/32_sequencing`: `analysis/15_rx1_powerup` (`powerup_sim.py`,
   `chosen_sim.py`, `sequence.py`, `bat54c.py`, `passcheck.py`), and the 2-RX rail and supervisor
   model of `analysis/20_adc_2rx_apply` (`powerup.py`, `powerup_board.py`) with its AD9238 pin
   checks replaced by the LTC2292's; one runner for the 2-RX from its netlist. The 1-RX models
   are kept only as the source of the fixes of step 6.
2. Start-up models as built: the adjustable LD39200s with their bypass capacitors (C96, C97, C99
   from OUT to ADJ; st-ld39200-datasheet Figures 23 and 24 and the R times C of each divider), the
   fixed LD39200 U25, the LP5907s, the TPS7A4901 with its soft-start capacitor, the LMR51420
   soft-start spread; every capacitor at its derated value; loads from ana-01.
3. Limits, written first in `limits.py` of the folder: rail order and ramp-time window from
   amd-ds181-artix7-datasheet (Table 7 and the power-on sequence), VCCO minus VCCAUX, each ADC
   pin's absolute maximum. The clamp current an ADC pin tolerates is in no datasheet on file: state
   the criterion used and its source, or raise it for the user as the goal rule says.
4. Runs, power-up and 12 V removal, over the corner set (supervisor delay ends, soft-start
   spread, tolerance, hot and cold): rail order; each rail's ramp time; supervisor release times;
   ADC pin over-voltage and clamp currents (the LTC2292, which has no clamps, against its absolute
   maximum and the clamp current its datasheet states); the FPGA-driven control pins of the
   LTC2292 while 3V0 is down.
5. Options, evaluated and not applied: C97 (and C96, C99) at 100 nF.
6. Port the 1-RX sequencing fixes to the 2-RX (the user, 2026-12-08: keep the 1-RX power-sequencing
   fixes and carry them to the 2-RX; par-20 removes the AD9238 versions with the rest of par-16).
   For each, size it for the 2-RX with the LTC2292 from the runs of step 4 and the LTC2292
   datasheet (pin, value, part, JLC/DigiKey number), simulate it in the corner set, and state the
   pin margin with and without it: F3a, the CLK divider (R15 68 ohm and a shunt; 1-RX rows R15,
   R997 and the par-16 rows R15, R315 of `docs/board-changes.md`); F4e, BAT54C clamps to 3V0 on
   every LTC2292 pin the FPGA or the IF amplifier can drive while 3V0 is down (1-RX D8, D9;
   par-16 D8-D12 as the AD9238 precedent); the rail order with U24 and U23 enabled from 3V0
   (1-RX row "U24, U23 enables from 3V0"). Each becomes a row of the first change list (ana-09)
   with its evidence; nothing is applied here. F1c (U50) and F1d (U51) are already on the 2-RX.
7. Tests (`tests/test_sequencing.py`: the start-up time constants and supervisor times by hand;
   netlist and `.asc` agreement), report and deck with runbook, `docs/findings.md`, a dated
   correction note on the `docs/board-changes.md` rows the 2-RX port of step 6 uses whose rx1-05
   numbers change, and
   `15_rx1_powerup` and the power-up part of 20 retired as the goal rule says.

## Acceptance
- The simulated 1V8, 3V3A and 5V start-up with the bypass capacitors matches the datasheet's
  Figure 24 time scale, and a test checks each time constant by hand.
- Every rail's ramp time is stated against the DS181 Table 7 window, at the worst case.
- The report lists each rx1-05 statement that the 2-RX port uses and that changes, with the old
  and new value.
- Every simulated circuit has a netlist and an `.asc` that a test shows to be the same circuit.
- P3 ends confirmed, corrected or closed in `docs/findings.md`; each option of step 5 has a result.
- F3a, F4e and the 3V0 enable order each have a 2-RX (LTC2292) design with part numbers, a
  simulated pin margin with and without it, and a change-list row for ana-09.
- The deck has no more than 25 slides.

## Out of scope
- Any change to the schematics. Bench measurement (the bring-up procedure takes the probe list).
- Steady-state ripple and noise (ana-05).
- The 1-RX runs: the AD9237 pins with D8 and D9, and its PDWN low level against D9 leakage
  through R992 (the sequencing part of finding I5, 1-RX only, moved to `rx1-shelved` with the
  board).

## Allowed commands
- `./run *`

## Log
- 2026-12-08: step 6 added by the user's decision: the 1-RX sequencing fixes (F3a, F4e, the 3V0
  enable order) are sized for the 2-RX LTC2292 here and go to the first change list; par-20
  stays a clean revert. The 1-RX is shelved (goal `rx1-shelved`); its parts of steps 1 and 4 serve
  only as the source of the fixes.
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the 1-RX
  runs, the R992/D9B option and the sequencing part of I5 left the scope, step 6 unchanged.
