# ana-12: Power analysis corrected after the audit: thermal model, corners, rail voltages at the loads, and the deck
Status: approved
Goal: analysis-audit
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_deck_standard.py tests/test_power.py tests/test_temperature_audit.py tests/test_hotplug_circuit.py -q && ./run tools/build_report.py analysis/31_power --check
Hardware: none

## Goal
The power analysis (`analysis/31_power`, ana-01 with the Methods slides of ana-10) corrected for
the errors and holes the audit of 2026-12-08 found (`docs/analysis-audit-2026-12-08.md`), and its
deck brought to the amended `docs/design-review-decks.md`. It holds when each audit item below has
a corrected result or a reasoned rejection in the Log, the findings register carries the changed
numbers, and a reviewer can rerun one evaluation with a changed input from the command line.

## Steps
1. Thermal model (`thermal.py`). The package resistance of a part modelled by "theta JA less the
   JEDEC board's plate resistance" takes that plate resistance at the JEDEC still-air condition,
   fixed, not at the film coefficient being swept (today `Plate.__init__` computes it at the swept
   h, so the package term grows with cooling and the FPGA "cannot be cooled"); where a sheet gives
   theta JB or psi JB use it and say so. Recompute the film coefficient each part needs. The plate
   physics moves out of the retired `analysis/20_adc_2rx_apply/thermal.py` into this folder (no
   monkey-patched default). Anchor: the upstream board ran on hardware in open air
   (`docs/surveys/upstream-survey.md`); state what the model predicts for that condition (room
   ambient, the as-built firmware's duty cycle of the PA) and whether it is believable. The PA's
   dissipation subtracts the RF power at the output level its supply current is specified for.
   Headlines become the cooling each part needs and the junction temperature at that cooling,
   never a temperature above the model's range.
2. Corners (`bucks.py`, `regulators.py`, the goal's audit rule). Local temperatures used for an
   electrical corner are clamped at each part's rated maximum; every check reports typical, worst
   over tolerance, supply and ambient, and worst with local temperature. Break the circular
   dependency between `regulators.json`, `thermal.json` and `local_temperature.csv`: one command,
   a stated iteration. Restate P10 (U22 and U24 headroom) on that basis, with what actually fails
   when a regulator drops out (the output it then gives, against the load's range). Dropout is not
   scaled linearly to zero at light load; use the sheet's curve or its fixed figure.
3. Rail voltage at every load. A table of each rail's output (typical and the corners of step 2)
   against the recommended operating range and the absolute maximum of every part on it, with the
   datasheet page: among others 1V8 against the FPGA's VCCAUX, 3V3A against the ADF4158 and the
   IF amplifier, 5 V against the mixer and the PA, 3V0 against the LNAs and gain blocks, 1V0
   against VCCINT, U22's input against the LD39200's maximum operating input. New findings where
   a range is crossed.
4. Loads and losses. The buck input power uses the 1.1 MHz efficiency curves and accounts for the
   fitted inductor's resistance once (not subtracted from a graph that does not contain it); the
   FPGA core current is typical and maximum-process at the junction temperature the thermal model
   gives (state the tool and settings; if XPE cannot be run, bound it from DS181 and say so); one
   value of the TPS7A49 reference, with its page, used everywhere. Recompute the 12 V budget.
5. What the analysis cannot show, each as a row of `docs/findings.md` naming what settles it:
   buck loop stability with 33 uH (a bench load-step or Bode measurement, for lay-03's bring-up
   list); the load step when the PA is enabled (handed to ana-05, which simulates the 5V6 and
   5 V response); a buck's output over-voltage on a fault; the input capacitors' RMS current
   against their rating; the hot-plug estimate's assumed cable (run the committed LTspice circuit
   over the cable range and compare it with the closed form). Explain in the linear case why the
   peak exceeds twice the input (the capacitors' loss of capacitance with voltage) on the slide
   that quotes it.
6. Constants and tests. Every datasheet constant once, with sheet and page, imported by the tests;
   fix the manifest id of the APS0650 sheet. For each headline at least one test by a second
   method or a datasheet figure. Remove tests that pin a conclusion ("the plate is above 150 C")
   in favour of tests of the physics.
7. What-if. Each evaluation (`loads`, `bucks`, `regulators`, `thermal`, `temperature_audit`,
   `input12v`, `vccint`) runs alone and prints its table; `--set name=value` (repeatable)
   overrides a target, a load, the ambient, the film coefficient or a netlist value by refdes for
   one run, written to a scratch output folder and not to the committed data, and prints the
   changed results beside the committed ones. If a shared helper serves this, put it in `tools/`
   with a test and a MANUAL entry so ana-03 onward use the same one. The runbook gains a
   "What if" section with three worked examples (ambient 85 C; PA current up 20 %; L5 to L7 at
   4.7 uH) and their output.
   Also, as the goal rule now lists (audit section 4): `run.py` as the one driver with the
   iteration to convergence (the two-pass rule of the runbook did not converge in the trial);
   `--check` never writes; `--show` as a table; `temperature_audit.py` reads the ambient from the
   limits (today typed in); labels built from facts; `build/sources.csv` and `tools/where.py`
   (a number or a slide to its data key, model line and input); `./run --sim-batch` (or a
   documented equivalent) for the hot-plug netlists, and the runbook corrected (LTspice is
   installed and the GUI command exists); `tools/build_report.py` refuses or stamps "STALE" when
   a data file is older than its inputs or a model check fails, and names the missing deck
   template with what to do; the thermal solve cached. Shared tools get tests and MANUAL rows.
8. Deck, to the amended standard, in its new order (the Methods section ahead of a "Results and
   decisions" divider, the method tags named: "Method 3: Regulators"; remove the 31_power entry
   of ORDER_PENDING in `tests/test_deck_standard.py`): the decision table with the cost and consequence of each
   option; the bottom line grouped by root cause (still air is one row with its dependents) with
   a consequence column; the power-tree slide drawn from the netlist with the findings numbered
   on it; the corner slide with the anchor; item slides with Result, Limit, Margin and How
   obtained rows and the role of each part named; no number that differs between slides without
   its condition named (board dissipation, the 12 V capacitance, the buck peak currents); no
   finding ids in the body; the chart rules. Fix the defects the audit lists slide by slide.
   Extend `tests/test_deck_standard.py` with the checks that can be automated (the system
   picture and corner slides present, the decision table's columns, one status per slide, no
   finding id in the body, every Gap row of the bottom line present in Risks and actions), with
   a dated pending entry for a deck that predates them, as METHODS_PENDING does.
9. `docs/findings.md` (through its register file), `docs/board-parameters.md` rows this analysis
   owns, `STATUS.md`, the runbook and MANUAL.

## Acceptance
- Each numbered error and hole of `docs/analysis-audit-2026-12-08.md` section 2 has an entry in
  the Log: corrected (old and new number) or rejected with the reason.
- The FPGA, ADC, buck and regulator cooling figures no longer grow with the film coefficient, and
  a test shows the package term is independent of it.
- No headline, title or bottom-line number is a temperature above the model's stated range.
- The rail-voltage table covers every rail and every part on it, with pages.
- Three what-if examples run from the runbook as written and change the printed results without
  changing a tracked file.
- The deck follows the amended `docs/design-review-decks.md`, with its Methods section; no slide
  cap.

## Out of scope
- Any change to the schematics. Bench measurement.
- The sequencing analysis (ana-02) and the later analyses: they follow the goal's audit rules
  themselves.

## Notes
- Runs after ana-10 in the same clone and session, on the branch of its own goal
  (`friday/analysis-audit`, so the run order of `analysis` is untouched); `Accept: auto` and
  merged into `friday/analysis` when done, as ana-10 (the user, 2026-12-08: "run the rest of the
  analyses as well while incorporating the feedback from the audits ... whatever analyses are
  completed are high quality").

## Allowed commands
- `./run *`

## Log
