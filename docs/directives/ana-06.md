# ana-06: Clock distribution and the PLL: loop, phase noise, chirp and spurs at the 20 MHz PFD
Status: blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 4, brd-08 clocks); the user's decision
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_clock_pll.py -q && ./run tools/build_report.py analysis/36_clock_pll --check
Hardware: none

## Goal
A model of the ADF4158 loop as fitted and of the clock that feeds it, for the decided 20 MHz PFD
(R = 1 with RDIV2) and today's 40 MHz: stability, phase noise in the IF band and what it does to
the receive noise floor through the TX leakage, chirp linearity and settling for the required
chirp, and where the PLL's spurs fall. It holds when the `36_clock_pll` report states each against
its limit, recommends the charge-pump setting and any loop-filter values with the evidence, and
findings R2 and R3 are answered in `docs/findings.md`.

## Steps
1. Survey first (the goal's rule "Survey first, then deep dives"; the user, 2026-12-12). Start the
   folder with `tools/new_analysis.py`, then write `coverage.yaml`: the subject selected from the
   netlist (the clock sheet, the PLL, the VCO tune path and every net the clock or the reference
   reaches), one row for every part, rail, net and interface in it, each with a screening
   result (typical and worst with its corner), the limit or reference, the margin, the
   uncertainty and the method. Every core circuit of the subject is simulated here where a model
   can be run, or modelled behaviourally from the datasheet and labelled so. `tools/coverage.py
   --missing` ends empty and `--check` passes. The rows the tool flags (margin under 3 dB or
   10 %, out of range, no runnable model, uncertainty above the margin) are the list of deep
   dives; the steps below are carried out as deep dives of the rows they belong to, a step whose
   subject the survey shows to be clear by a wide margin is reported from the survey row alone,
   and a flagged row no step covers gets its own evaluation. The seeded findings are rows to
   confirm or correct. The survey is its own commit and is not followed by a stop.
2. Extract the loop from the 2-RX netlist and the firmware: C14, C10, R4, the U7 stage with R5 and R6,
   the unused third-pole pads R7 and C29, RSET R1, the charge-pump code, the PFD settings, the
   ramp registers (`docs/firmware-asbuilt.md`), and the HMC431 tuning gain over the band from its
   datasheet curve.
3. [heavy] `analysis/36_clock_pll/pll_model.py`. Open and closed loop with the amplifier pole and
   the sampling delay: crossover and phase margin over the tuning-gain range and the charge-pump
   codes, at 40 MHz and 20 MHz, with R = 3 and 4 for the record. Time-domain response to the
   required chirp: linearity error and settling after flyback. Phase-noise budget: reference,
   PFD and charge pump, sigma-delta noise, VCO, and the U7 stage and resistors at the tune line.
   With the leakage level and delay of ana-03, the phase noise that survives range correlation in
   the IF band, as a receive noise floor beside the thermal floor of ana-04, and the range that
   follows. Integer-boundary, fractional and reference spur locations across the chirp.
   Heavy because: a sampled loop with an active filter, a ramp input, a sigma-delta noise source
   and range correlation is a numerical model to derive and validate, not a formula to look up.
4. Options, evaluated and not applied: the charge-pump code; loop-filter values on the fitted
   footprints, with the third pole; each against the phase-noise limit and the chirp settling
   requirement together. The recommended register settings go into
   `docs/firmware-requirements.md`: `FREQ_PFD`, R2 with R 1 and RDIV2 1, the charge-pump code, the
   cycle-slip bit, the ramp words, lock indication before the PA is enabled.
5. Clock distribution: Y2 through C308 to U6 and on to the FPGA, the ADC and REFIN; the level at
   each load against its input specification, at the LTC2292 with and without the CLK divider
   ana-02 sizes for the 2-RX (ported from the 1-RX R15 and R997; move the simulators
   `analysis/15_rx1_powerup/clock_sim.py` and `clock_jitter.py` and run them on the 2-RX); the
   clock supply noise of ana-05 as reference spurs; jitter against ADC signal-to-noise at
   `if_max_hz`.
6. Cross-check: a checklist for ADIsimPLL if the user wants to run it; not required.
7. Tests (`tests/test_clock_pll.py`: a textbook third-order loop; the fitted loop's crossover and
   phase margin by hand at both PFDs; each headline's test computes it from netlist values and
   datasheet constants written in the test, without calling the model), report and deck with runbook, `docs/findings.md`, and
   BP-03 (the tuning; ana-03 gives the levels), BP-04 to BP-08, BP-16 and BP-17 of
   `docs/board-parameters.md` set to this analysis's worst-case value with its source.
   Of this step do here only the tests and the retiring of superseded folders; the deck, the
   runbook and the records are steps 8 to 10 (split 2026-12-09 to keep each agent small).
8. Review data and deck: `analysis/NN_name/review.yaml` for `tools/deckkit.py` (evaluations,
   system picture, corners and anchor, checks with their three cases and limit types, decisions
   with cost and consequence, risks), the chart functions, the writeup; iterate with
   `--deck-only`, build the PDF once. The Survey section comes first (deckkit builds it from
   `coverage.yaml`), each evaluation names its survey rows (`rows:`), and one corner table holds
   every worst-case factor and placeholder.
9. Runbook and what-if: `run.py` on `tools/analysis_kit.py`, the README from the template with
   three worked what-if examples and their output, the batch and GUI command of each simulated
   circuit, `freshness.yaml`, the MANUAL index row.
10. Records: `docs/findings.md` through its register file, the rows of
   `docs/board-parameters.md` this directive names, and what it cannot show as findings.

## Acceptance
- The survey covers every item of the subject (`tools/coverage.py --check` passes with
  `survey: strict`), it is the first section of the writeup and the deck, every flagged row has a
  deep dive or a finding, and no evaluation lacks a survey row.
- Every loop value cites its refdes and the netlist; every register value cites the firmware file,
  line and commit.
- Crossover and phase margin are given at 40 MHz and 20 MHz over the tuning-gain range, and a test
  reproduces the fitted loop by hand.
- The phase-noise-limited noise floor is stated beside the thermal floor, with its dependence on
  leakage level and delay shown.
- Chirp linearity error is in hertz and as an effect on range resolution for the required chirp.
- The recommended settings are in `docs/firmware-requirements.md`.
- R2 and R3 each end confirmed, corrected or closed in `docs/findings.md`, with options.
- BP-03 to BP-08, BP-16 and BP-17 in docs/board-parameters.md carry this analysis's worst-case
  value and source.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Carried in from earlier analyses
- From ana-03 (`analysis/33_rf_chain`, audit of 2026-12-12): its survey excludes 28 PLL-loop items (the loop filter, the
  tune-line amplifier and the PLL supply; `analysis/33_rf_chain/README.md`). They belong to this survey: every one of them
  gets a row in `36_clock_pll/coverage.yaml`. The hand-over data are the `handover` blocks of `rx_path.json` and
  `overload.json`.
- From ana-05 (`analysis/35_supply_noise`, audit of 2026-12-13): the firmware programs the PLL with cycle-slip reduction,
  charge-pump code 14 and a 40 MHz phase detector, while the datasheet's maximum phase-detector frequency is 32 MHz and
  cycle-slip reduction asks for the minimum charge-pump current. ana-05's loop numbers (the loop gain at the buck tones,
  the tune-line spur of finding P33) are conditional on this. This analysis confirms or corrects the programming with the
  datasheet page and the firmware line, and states what changes in ana-05's numbers if it is corrected.

## Out of scope
- Any schematic or firmware change. Bench measurement.
- The full spur list (ana-08).

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the clock
  check is on the 2-RX with and without the ported CLK divider, and BP-03 to 08, 16 and 17 added
  to the records step.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.
- 2026-12-09: the final step split into four (tests; review data and deck through the kit;
  runbook and what-if; records) so each agent stays small (the user's efficiency plan).
- 2026-12-13: added "Carried in from earlier analyses" (the 28 PLL-loop items excluded by ana-03 and the PLL
  programming caveat of ana-05); the user approved adding the two notes. Steps, Verify and Acceptance unchanged.

### 2026-12-14
Commits:
- (none)
Verify: not run
Independent review: not recorded
Blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 4, brd-08 clocks); the user's decision
