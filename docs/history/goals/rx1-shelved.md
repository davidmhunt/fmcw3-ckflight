# rx1-shelved: 1-RX board on hold; its open directives kept here as the record
Status: blocked: shelved 2026-12-08 by the user; work goes to the 2-RX only
Base: falcon_development
Land: none

## Goal
Holds the 1-RX (`kicad-1rx/`) directives that were not run when the user shelved the 1-RX on
2026-12-08, so they can be picked up if a 1-RX is needed. The 1-RX is frozen as it stands after
rx1-03 and par-17 (AD9237 ADC, LT6231 op-amp, TDK HHM1907B1 baluns, PL133-37TC-R at U6). Nothing
here runs while the goal is blocked; reviving it means the user unblocks it and these directives
are re-checked against the 2-RX decisions made since.

## Directives
1. rx1-07: 1-RX baluns back to the Johanson 5400BL15B0050001E, and U6 to the industrial grade
2. rx1-06: 1-RX board outline, Update PCB and layout, worked through interactively with the user
3. rx1-04: 1-RX fabrication and JLCPCB order package

## Notes
- The user, 2026-12-08: "with the 1rx shelved ... if all of the parts are available for the 2rx
  board, let's shelve/drop the 1rx directives and mark them as archive for now so that we can just
  focus on the 2rx design and getting it to production." Every 2-RX line was available from JLC
  stock or DigiKey at the check of 2026-12-03; par-21 re-checks it.
- rx1-07 came from `parts` (approved 2026-12-08, not started); rx1-06 and rx1-04 from `build`
  (proposed). Done 1-RX directives (rx1-01, rx1-02, rx1-03, rx1-05) stay in `parts` as the record.
- Differences from the 2-RX that a revived 1-RX carries: receive chain 2 not fitted, the AD9237
  (with its straps, VCMB bias, reference decoupling and PDWN resistor), the LT6231 dual op-amp, the
  CLK divider (F3a) and two BAT54C clamps to 3V0 (F4e), U50/U51 on the bottom; and, until rx1-07
  runs, the TDK baluns and the commercial-grade U6.

## Log
- 2026-12-08: goal created, blocked (shelved) by the user's decision; rx1-07 moved from `parts`,
  rx1-06 and rx1-04 from `build`.
