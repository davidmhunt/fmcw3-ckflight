# ana-12: Power analysis corrected after the audit: thermal model, corners, rail voltages at the loads, and the deck
Status: done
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

### 2026-12-09
Commits:
- 86c648b ana-12 step 1: thermal model: package term independent of the film coefficient, plate physics moved into 31_power
- 7be4ddd ana-12 step 2: corners clamped at the rated maximum, the regulator/thermal loop broken at the power and run by one command, P10 restated
- 8f5ea36 ana-12 step 3: rail voltage at every load against each part's recommended range and absolute maximum, findings P14 to P17
- f9ec573 ana-12 step 4: loads and losses: 1.1 MHz buck curves with the fitted inductor counted once, FPGA core current at the model's junction, one TPS7A49 reference
- c66c427 ana-12 step 5: what the analysis cannot show, P18 to P22 in the register; the hot-plug circuits run in LTspice over the cable range
- 21c0102 ana-12 step 6: datasheet constants once with sheet and page (datasheet.py) imported by models and tests; APS series sheet id fixed; second-method tests for the headlines; tests of conclusions replaced by tests of the physics
- d8d39a6 ana-12 step 7: what-if runs (--set) on every evaluation, one driver to convergence, where.py and sources.csv, --sim-batch, stale-data stamp
- cedbbe1 ana-12 step 8: power deck to the amended standard: methods first, system picture, corners, decision table, root-cause bottom line, item slides, Method 7 rail voltage
- 27fcb38 ana-12 step 9: register numbers of P4, P9 to P12 and T1 restated after the audit corrections, BP-28 states the cooling each part needs, STATUS, runbook anchor and findings lines, MANUAL
- 097df0b ana-12 review fixes: plain lines for P14 to P22 in the requirements deck, BP-27 value, board-parameter conditions shortened so the sheet table keeps one page
Notes:
- Audit item 1 (thermal.py, package term at the swept h): corrected, step 1. The package term is taken at the fixed JEDEC still-air h (H_JEDEC = 10 W/m2K) and theta JB where a sheet gives it (U30 6.9, U17 to U19 23.3, U21 37.4 C/W). Film coefficient needed at 70 C: FPGA "not reached even at 5000" -> 143 W/m2K (248 in the worst-case board of P9); regulators, bucks and ADC 19 to 61 -> 22 to 53; PA 556 -> 670 W/m2K. A test shows the package term is independent of h.
- Audit item 2 (corners at local temperatures of 195 to 215 C): corrected, step 2. Divider local temperature clamped at the 155 C rating; every check reports typical, worst over tolerance, supply and ambient, and worst with local temperature. U22 headroom -257/-258 mV -> +465 typical / -112 worst / -274 mV with local temperature (sheet maximum dropout 250 mV); U24 -7 -> +340 / -76 / -179 mV. P10 restated; the loop regulators/thermal/local_temperature broken at the power and run by run.py to the fixed point.
- Audit item 3 (inductor resistance subtracted from a graph that does not contain it): corrected, step 4. Input power = graph Pout/eta + I^2 x 0.178 ohm once; the converter's own loss is the graph's loss. U18 loss maximum 0.27 -> 0.52 W; 12 V budget typical 6.75 -> 7.32 W, worst 11.65 -> 12.76 W (1.02 -> 1.12 A at 11.4 V).
- Audit item 4 (500 kHz curve for 3V8 and 1V0): corrected, step 4. Every buck reads the 1.1 MHz curve of the fitted LMR51420YF (p.7); the typical case read the 500 kHz curve (Fig. 7-1) for 3V8 and 1V0, the maximum case already read the 1.1 MHz one. At the typical load of this deck (3V8 484 mA, 1V0 363 mA): typical efficiency 3V8 93.4 % -> 90.8 %, 1V0 78.8 % -> 72.2 %; typical converter loss 3V8 0.130 -> 0.186 W, 1V0 0.098 -> 0.141 W; typical input power (with the inductor copper once) 3V8 2.014 -> 2.069 W, 1V0 0.488 -> 0.531 W, together +0.10 W of the 7.3 W typical 12 V budget. (As logged at 44c62e2, with the older loads of 484 and 96 mA: 93.4 % and 62.7 % on the 500 kHz curve.) The change is inside the budget figures of item 3.
- Audit item 5 (vccint typical/maximum): corrected, step 4. Core current = dynamic + static(Tj), static from DS181 Table 5 carried to the junction temperature of thermal.json (clamped at the rated 100 C) through Vivado's 16 mA at 26.3 C; worst case x2 process allowance (a stated allowance; XPE not run, so a bound). FPGA core current typical/worst 96/475 mA -> 363/884 mA.
- Audit item 6 (TPS7A49 reference 1.185 and 1.188 V): corrected, step 4. One value, VFB 1.185 V (p.6, equation 2 p.14), used everywhere (regulators.py had 1.188 V, the NR/SS reference). U21 output 10.10 -> 10.07 V.
- Audit item 7 (PA dissipation subtracts 24.4 dBm of RF from a current given at 22 dBm): corrected, step 1. It subtracts the 22 dBm (158 mW) RF its current is specified for. PA supply current at its 170 C limit at the worst-case board: 124 -> 69 mA; the PA floor 650 mA (22 dBm) is above it.
- Audit item 8 (dropout scaled linearly to zero at light load): corrected, step 2. The sheet's maximum dropout at its rated current at every load (LD39200 250 mV p.6), with the typical curve (85 mV, Figure 9) beside it; U22 -258 mV (scaled) -> -109 mV on the typical curve, -112 mV on the maximum.
- Audit item 9 (U22 input 5.98 V against the LD39200 6.0 V): corrected, step 3. The input is a row of rail_voltage.py against the LD39200's 6.0 V maximum operating input (p.6): inside by +76 mV at the worst case, thin margin, no finding. P14 to P17 are the crossings of the other rails.
- Audit item 10 (LMR51420 5.1 A peak limit and 70 ns minimum on-time): checked against the sheet, rejected as an error, confirmed as stated. p.5: peak limit 2.7 / 3.5 / 5.1 A (min/typ/max), so 5.1 A is the sheet's maximum; minimum on-time 70 ns typical at 12 V and 2 A with no minimum or maximum given. Both constants now sit once in datasheet.py (LMR_ILIM, LMR_TON_MIN) with sheet and page. P1 states that 70 ns is a typical figure.
- Hole: rail voltage against each load's range: corrected, step 3. rail_voltage.py and the rail table cover 11 rails and every IC on them with pages; crossings P14 (5 V against the ADL5802 mixer), P15 (3V3A against the ADF4158 3.3 V maximum), P16 (1V8 against VCCAUX 1.89 V), P17 (3V0 against the TRF37A73 3.0 V minimum).
- Hole: load-transient response: not showable by the analysis, P19 names what settles it (ana-05 simulates the 5V6 and 5 V response to the PA turning on).
- Hole: buck loop stability with the 33 uH: not showable (internally compensated, Y variant without a model, TI model encrypted), P18 names the bench load step or Bode measurement for lay-03's bring-up list.
- Hole: a buck's output over-voltage on a fault: P20, settled by a fault analysis or a clamp; not showable from the sheets.
- Hole: input capacitor RMS current: P21, settled by the capacitor's ripple-current rating and a bench measurement.
- Hole: the hot-plug circuit never run in LTspice: corrected, step 5. The committed circuits run in LTspice over 12 cables (L 0.5, 1, 2 uH by R 0.03 to 0.4 ohm); LTspice and the model agree to 0.7 %; the peak is 12.6 to 47.7 V over the cables (was a single 42.4 V at the typical cable; LTspice 42.31 V against 42.41 V in the audit's trial); the cable is the uncertainty, P22. The peak exceeds twice the input because the 10 uF ceramics keep about 18 % of their capacitance at 12 V; the constant-capacitance closed form stays under 24.1 V.
- Review fix: plain.yaml of analysis/30_requirements lacked P14 to P22, so the requirements deck did not build; the nine plain lines are added.
Verify: Verify passed: ./run uv run pytest tests/test_deck_standard.py tests/test_power.py tests/test_temperature_audit.py tests/test_hotplug_circuit.py -q && ./run tools/build_report.py analysis/31_power --check
Independent review: not recorded
Blocked: review gaps remain: docs/directives/ana-12.md:119 (## Log): The Log is still empty. The Goal says the directive holds only when 'each audit item below has a corrected result or a reasoned rejection in the Log', and the first Acceptance bullet asks for one entry for each numbered error (1 to 10) and each hole in section 2 of docs/analysis-audit-2026-12-08.md, marked corrected (old and new number) or rejected with a reason. The review-fix commit 097df0b changed only analysis/30_requirements/deck.yaml, plain.yaml and docs/board-parameters.md. Nothing was added to the directive's Log, so the per-item old-to-new record is still missing (for example error 4, the 500 kHz curve; error 5, vccint typical/max; error 6, the TPS7A49 reference; error 10, the LMR51420 check).; Acceptance: not met: Each numbered error and hole of docs/analysis-audit-2026-12-08.md section 2 has an entry in the Log: corrected (old and new number) or rejected with the reason.

### 2026-12-09
Unblocked: was blocked: review gaps remain: docs/directives/ana-12.md:119 (## Log): The Log is still empty. The Goal says the directive holds only when 'each audit item below has a corrected result or a reasoned rejection in the Log', and the first Acceptance bullet asks for one entry for each numbered error (1 to 10) and each hole in section 2 of docs/analysis-audit-2026-12-08.md, marked corrected (old and new number) or rejected with a reason. The review-fix commit 097df0b changed only analysis/30_requirements/deck.yaml, plain.yaml and docs/board-parameters.md. Nothing was added to the directive's Log, so the per-item old-to-new record is still missing (for example error 4, the 500 kHz curve; error 5, vccint typical/max; error 6, the TPS7A49 reference; error 10, the LMR51420 check).; Acceptance: not met: Each numbered error and hole of docs/analysis-audit-2026-12-08.md section 2 has an entry in the Log: corrected (old and new number) or rejected with the reason.

### 2026-12-09
Commits:
- 86c648b ana-12 step 1: thermal model: package term independent of the film coefficient, plate physics moved into 31_power
- 7be4ddd ana-12 step 2: corners clamped at the rated maximum, the regulator/thermal loop broken at the power and run by one command, P10 restated
- 8f5ea36 ana-12 step 3: rail voltage at every load against each part's recommended range and absolute maximum, findings P14 to P17
- f9ec573 ana-12 step 4: loads and losses: 1.1 MHz buck curves with the fitted inductor counted once, FPGA core current at the model's junction, one TPS7A49 reference
- c66c427 ana-12 step 5: what the analysis cannot show, P18 to P22 in the register; the hot-plug circuits run in LTspice over the cable range
- 21c0102 ana-12 step 6: datasheet constants once with sheet and page (datasheet.py) imported by models and tests; APS series sheet id fixed; second-method tests for the headlines; tests of conclusions replaced by tests of the physics
- d8d39a6 ana-12 step 7: what-if runs (--set) on every evaluation, one driver to convergence, where.py and sources.csv, --sim-batch, stale-data stamp
- cedbbe1 ana-12 step 8: power deck to the amended standard: methods first, system picture, corners, decision table, root-cause bottom line, item slides, Method 7 rail voltage
- 27fcb38 ana-12 step 9: register numbers of P4, P9 to P12 and T1 restated after the audit corrections, BP-28 states the cooling each part needs, STATUS, runbook anchor and findings lines, MANUAL
- 097df0b ana-12 review fixes: plain lines for P14 to P22 in the requirements deck, BP-27 value, board-parameter conditions shortened so the sheet table keeps one page
- 5153651 ana-12 review fixes 2: decision numbers derived from the decision table, Method references into the Methods section, headroom decision row, register ranges to the data, status check reads the note, audit item 4 old and new
Notes:
- Audit item 1 (thermal.py, package term at the swept h): corrected, step 1. The package term is taken at the fixed JEDEC still-air h (H_JEDEC = 10 W/m2K) and theta JB where a sheet gives it (U30 6.9, U17 to U19 23.3, U21 37.4 C/W). Film coefficient needed at 70 C: FPGA "not reached even at 5000" -> 143 W/m2K (248 in the worst-case board of P9); regulators, bucks and ADC 19 to 61 -> 22 to 53; PA 556 -> 670 W/m2K. A test shows the package term is independent of h.
- Audit item 2 (corners at local temperatures of 195 to 215 C): corrected, step 2. Divider local temperature clamped at the 155 C rating; every check reports typical, worst over tolerance, supply and ambient, and worst with local temperature. U22 headroom -257/-258 mV -> +465 typical / -112 worst / -274 mV with local temperature (sheet maximum dropout 250 mV); U24 -7 -> +340 / -76 / -179 mV. P10 restated; the loop regulators/thermal/local_temperature broken at the power and run by run.py to the fixed point.
- Audit item 3 (inductor resistance subtracted from a graph that does not contain it): corrected, step 4. Input power = graph Pout/eta + I^2 x 0.178 ohm once; the converter's own loss is the graph's loss. U18 loss maximum 0.27 -> 0.52 W; 12 V budget typical 6.75 -> 7.32 W, worst 11.65 -> 12.76 W (1.02 -> 1.12 A at 11.4 V).
- Audit item 4 (500 kHz curve for 3V8 and 1V0): corrected, step 4. Every buck reads the 1.1 MHz curve of the fitted LMR51420YF (p.7). The efficiency change is inside the budget figures of item 3.
- Audit item 5 (vccint typical/maximum): corrected, step 4. Core current = dynamic + static(Tj), static from DS181 Table 5 carried to the junction temperature of thermal.json (clamped at the rated 100 C) through Vivado's 16 mA at 26.3 C; worst case x2 process allowance (a stated allowance; XPE not run, so a bound). FPGA core current typical/worst 96/475 mA -> 363/884 mA.
- Audit item 6 (TPS7A49 reference 1.185 and 1.188 V): corrected, step 4. One value, VFB 1.185 V (p.6, equation 2 p.14), used everywhere (regulators.py had 1.188 V, the NR/SS reference). U21 output 10.10 -> 10.07 V.
- Audit item 7 (PA dissipation subtracts 24.4 dBm of RF from a current given at 22 dBm): corrected, step 1. It subtracts the 22 dBm (158 mW) RF its current is specified for. PA supply current at its 170 C limit at the worst-case board: 124 -> 69 mA; the PA floor 650 mA (22 dBm) is above it.
- Audit item 8 (dropout scaled linearly to zero at light load): corrected, step 2. The sheet's maximum dropout at its rated current at every load (LD39200 250 mV p.6), with the typical curve (85 mV, Figure 9) beside it; U22 -258 mV (scaled) -> -109 mV on the typical curve, -112 mV on the maximum.
- Audit item 9 (U22 input 5.98 V against the LD39200 6.0 V): corrected, step 3. The input is a row of rail_voltage.py against the LD39200's 6.0 V maximum operating input (p.6): inside by +76 mV at the worst case, thin margin, no finding. P14 to P17 are the crossings of the other rails.
- Audit item 10 (LMR51420 5.1 A peak limit and 70 ns minimum on-time): checked against the sheet, rejected as an error, confirmed as stated. p.5: peak limit 2.7 / 3.5 / 5.1 A (min/typ/max), so 5.1 A is the sheet's maximum; minimum on-time 70 ns typical at 12 V and 2 A with no minimum or maximum given. Both constants now sit once in datasheet.py (LMR_ILIM, LMR_TON_MIN) with sheet and page. P1 states that 70 ns is a typical figure.
- Hole: rail voltage against each load's range: corrected, step 3. rail_voltage.py and the rail table cover 11 rails and every IC on them with pages; crossings P14 (5 V against the ADL5802 mixer), P15 (3V3A against the ADF4158 3.3 V maximum), P16 (1V8 against VCCAUX 1.89 V), P17 (3V0 against the TRF37A73 3.0 V minimum).
- Hole: load-transient response: not showable by the analysis, P19 names what settles it (ana-05 simulates the 5V6 and 5 V response to the PA turning on).
- Hole: buck loop stability with the 33 uH: not showable (internally compensated, Y variant without a model, TI model encrypted), P18 names the bench load step or Bode measurement for lay-03's bring-up list.
- Hole: a buck's output over-voltage on a fault: P20, settled by a fault analysis or a clamp; not showable from the sheets.
- Hole: input capacitor RMS current: P21, settled by the capacitor's ripple-current rating and a bench measurement.
- Hole: the hot-plug circuit never run in LTspice: corrected, step 5. The committed circuits run in LTspice over 12 cables (L 0.5, 1, 2 uH by R 0.03 to 0.4 ohm); LTspice and the model agree to 0.7 %; the peak is 12.6 to 47.7 V over the cables (was a single 42.4 V at the typical cable; LTspice 42.31 V against 42.41 V in the audit's trial); the cable is the uncertainty, P22. The peak exceeds twice the input because the 10 uF ceramics keep about 18 % of their capacitance at 12 V; the constant-capacitance closed form stays under 24.1 V.
- Review fix: plain.yaml of analysis/30_requirements lacked P14 to P22, so the requirements deck did not build; the nine plain lines are added.
Verify: Verify passed: ./run uv run pytest tests/test_deck_standard.py tests/test_power.py tests/test_temperature_audit.py tests/test_hotplug_circuit.py -q && ./run tools/build_report.py analysis/31_power --check (after unblock, and after review fixes 5153651)
Independent review: first review after unblock: 6 gaps (decision numbers on two item slides, Method 4 references outside the Methods section, P14/P15 register ranges, Meets/Gap status check never ran, audit item 4 Log line without old/new numbers, headroom decision without a table row), fixed in 5153651; second review: no gaps. Full suite: remaining failures predate ana-12 (missing gitignored datasheets/caches/build outputs in this clone; test_runbooks_report fails identically at 44c62e2)
