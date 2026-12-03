# rf-review: RF level plan and 50 ohm impedance review
Status: approved
Base: friday/parts
Land: pr

## Goal
Review-plan Phases 2 and 3. The signal level, noise figure and compression margin at every RF
node are known for a chosen target set, and every RF trace's impedance is computed from the real
layout geometry and a real fab stackup. It holds when both reports rebuild for any target set
with one command and list their findings and open decisions.

## Directives
1. rf-01: RF level plan (gain, noise figure, compression) for TX, LO and RX
2. rf-02: Transmission-line impedance from the layout and fab stackup

## Notes
- 2026-11-22: the 1-RX board is ordered (rx1-04, about 2026-11-27) before this goal runs, so its findings feed the 1-RX bring-up and gate the 2-RX order (late December).
- Amended 2026-12-02 (the user: run it overnight, before the layouts): the 1-RX order slipped, so
  this review now runs before both layouts and its widths and findings feed them. Base is
  `friday/parts` (a stacked PR) so the analyses see the parts goal's schematic changes; retarget to
  `falcon_development` when parts lands. Report folders are `17_rf_chain` and `18_impedance` (02
  and 03 are taken). Target set: `analysis/targets/default.yaml`.
- Written 2026-11-19; re-check against `docs/analysis-tools.md` (fnd-05) and the datasheet
  manifest (par-02) before approval. Needs the user's target set in `analysis/targets/`.
- Carry-overs from fnd-01 (`docs/surveys/upstream-survey.md`), to be decided later by the user
  (2026-11-19):
  - ADF4158 PFD 40 MHz vs a 32 MHz comment in the firmware (rf-01; loop filter in sim-03).
  - IF and ADC numbers from the firmware as design intent (rf-01).
  - One design only, on the JLCPCB stackup (rf-02).
  - Overstress on ADF_DATA and the mixer enable is checked in lay-02.

## Rules
- Reports (the user, 2026-12-02): each report and deck is review-ready in the style of
  `reports/13_parts_final_ppt.pdf` and `reports/14_parts_availability_ppt.pdf` (sources
  `analysis/13_parts_final/`, `analysis/14_parts_availability/`): the answer first on a summary
  slide; findings by board with refdes and board or sheet images; tables whose numbers cite their
  source; checks and results; open decisions and the user's next actions; usable in a design
  review without the Log.
- Runbooks (the user, 2026-12-02): every analysis folder has a `README.md` runbook following
  `analysis/RUNBOOK_TEMPLATE.md` once par-19 adds it (until then, the same sections: "Rebuild
  everything", "Simulations and models", "Inputs and sources", "Outputs", "Tests", "Known gaps"):
  the rebuild command, each simulation or model step with its command and the command to open it
  in a GUI where one exists (`./run --sim-gui ltspice <file>.asc`, openEMS) and what to probe, the
  inputs with sources, the outputs, the tests that check each headline number, and known gaps.
  The deck has a "How to reproduce" slide; `MANUAL.md` indexes the runbook. The reviewer runs the
  runbook's commands.
- Every circuit-level simulation (for example the passive checks in rf-01) is committed both as a
  netlist and as an LTspice schematic (`.asc`) that the user can open with `./run --sim-gui
  ltspice <file>.asc`. The agent draws the first version; the user may modify it. A test checks
  that the two describe the same circuit. (User decision 2026-11-20.)
- Every writeup shows the KiCad schematic sheet or board area it analyses, exported with
  `kicad-cli sch export svg` or `kicad-cli pcb export svg`, naming the refdes and nets involved.
- Two boards (2026-11-22): `kicad/` is the 2-RX board (LTC2292 again since 2026-12-03, par-20; the AD9238 of par-15/par-16 is the fallback; two receive chains) and `kicad-1rx/` the 1-RX board (AD9237, receive chain 2 not fitted, JLC-stock-only substitutes; its changes are in `parts/rx1_changes.csv`). Analyse a circuit once on `kicad/` and state that it covers both when `parts/rx1_changes.csv` does not touch it; otherwise analyse it per board (`--project kicad-1rx`) and report the two side by side. Findings say which board they apply to.

## Log
