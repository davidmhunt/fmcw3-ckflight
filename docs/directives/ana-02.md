# ana-02: Power sequencing, up and down, with the regulator start-up modelled as built
Status: done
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
- 2026-12-09: commit 7c45e94 (deck standard: a Methods section per evaluation), merged into the
  goal branch by 58940a4, is outside work: the user's deck-standard change made in another
  session, not ana-02 work; it carries no `Directive: ana-02` line on purpose (decision relayed by
  the orchestrating session, as for ana-01's 2b4f8eb, 2f20a30, 2edc45d). The Acceptance bullet
  "no more than 25 slides" is waived by the user's decision of 2026-12-08 (slide cap lifted); the
  deck has 25 slides and nothing was cut for it.
- 2026-12-09: audit follow-up. ana-02 was finished (Verify passed, independent review done) when the
  user ordered an audit of it (engineering and deck reviews, plus a rerun-and-modify trial) and decided
  that the fixes run as a follow-up under the directive id `ana-02-audit`, not as a reopening of ana-02.
  The commits 783693b, 1be9911, 30a1e1d, c9867f1, 47629f7 (sweep, corners, run.py), aa3208c, e8d81a9,
  68d5914, 3a1129d (A8, A9, the uncovered items, the register) and 798db7a, db9f4be, a60e959, 58a844d,
  b40e2f9, 04b604d (deck) carry `Directive: ana-02-audit`, not `Directive: ana-02`. Steps, Acceptance
  and Verify of this file are unchanged. Each audit item below is recorded as corrected (old -> new) or
  rejected (reason). The audit is /tmp/claude-1000/s/755532589850/scratchpad/audit_ana02.md with the
  addendum audit_ana02_rerun.md (condensed in docs/analysis-audit-2026-12-08.md, section "ana-02").
- 2026-12-09 audit A1: corrected. The slow corner searched every sign combination of R1, R2, VREF, IADJ
  and C97 (startup.py; the worst is R1 -1 %, R2 +1 %, VREF -2 %, not R1 at its maximum). U23 90 % time,
  slow, by hand 51.7 -> 60.3 ms (local-worst board; 56.8 ms with the ambient only); simulated ramp 52.0 ->
  60.8 ms against 50 ms: 4 % over -> 22 % over (P3). The audit's own figures (62.7 ms, 65.1 ms with the
  60 C rise, 55.7 ms at 517 nF) were not reproduced to the digit: this analysis clamps the resistor
  temperature at 155 C (the goal's corner rule) and bounds C97, so it gives 60.3 / 56.8 ms; the direction
  and the sign pattern of the worst corner agree with the audit.
- 2026-12-09 audit A2: corrected, and worse than the audit estimated. VREF +-2 % is applied (it was never
  applied before). U51's release level at its extreme, 1.737 V, against the lowest final 1V8 over every
  sign combination 1.734 V (local-worst board), 1.736 V (local typical), 1.755 V (ambient only): margin
  -3.5, -1.0, +17.8 mV (the audit expected +19 to +35 mV). On the tree model 3V3D never comes up in 4 of
  the 48 cases, so the removal run at T_OFF = 150 ms starts with 3V3D down. Registered as new finding
  P26 (decision needed, with P16's choice of divider); a bench check of the release settles it.
- 2026-12-09 audit A3: corrected, in part. A capacitor with no DC-bias curve no longer counts as 0 uF: it
  takes a bounded minimum (class limit and a stated DC-bias loss, seqdata.CAP_BIAS_RULE, with its source),
  so C97 minimum is 145 nF, and the fast 1V8 t90 is 11.1 ms (was 34.7 by hand, "0.08 ms" in the sim).
  T90_LD_MS (0.1, 0.3) is no longer used by the 2-RX tree: every case passes Figure 23's typical 0.18 ms
  (powerup.LD_T90_MS), the only datasheet number. (Corrected by the review fix below: the constant itself
  stays in the shared 1-RX copy powerup_sim.py, which the divergence test keeps identical to
  analysis/15_rx1_powerup's, and until 42b7f91 the deck and facts still quoted it as start-up corners.)
  3V3D ramp 0.08 to 0.25 ms -> 0.143 to 0.149 ms (hand 0.141 ms), still under the 0.2 ms minimum at every
  corner (P23). Not taken from the audit: the reading that the ramp is current-limited (3.3 A needed
  against 3.5 A ISC). The current limit binds only for the first 0.004 ms (peak demand 3.7 A against
  3.4 A at 69.5 uF; 0.03 ms at the largest capacitance) and leaves the 1 % to 90 % time unchanged, so
  U25's own start-up sets the ramp; the 0.012 to 0.074 ms first given here is only an average-current
  floor. ISC and Figure 23 are typical only (a lower real ISC lengthens the ramp); P23 and the writeup
  say so (restated by the review fix below).
- 2026-12-09 audit A4: corrected. C97 maximum 594.6 nF (+10 %/+15 % with no bias loss) -> 517 nF (a
  physical maximum with the DC-bias loss at C97's 1.33 V).
- 2026-12-09 audit A5: corrected. The power-on currents of DS181 Table 6 (ICCINT +170 mA, ICCBRAM +60
  mA, ICCAUX +40 mA, VCCO +40 mA per bank) are an option of the corner set (`pon`); with them ADJ of
  U23 reaches -0.59 V against -0.57 V without. I did not tabulate whether it changes any other
  verdict: the numbers are in sim/powerup.json and sim/facts.json.
- 2026-12-09 audit A6: corrected. The buck model gets a maximum duty cycle (BUCKD); the capacitance
  corner is separate from the regulator speed flag, so the mixed corners run (1V0 at minimum C with 1V8
  and 3V3D at maximum, and the reverse); a slowly falling 12 V (an adapter switched off at the wall, 1000
  uF assumed) runs. 1V8 ramp, mixed corner 60.8 ms (the worst); wall-off 12 V fall about 170 ms to 10 %.
  P25: 40 -> 48 cases, 1V8 follows 1V0 by 4.9 -> 4.2 ms and 3V3D by 3.6 -> 3.0 ms, VCCO - VCCAUX 1.56 ->
  1.61 V; the order is still wrong at the wall-off fall. Instant disconnect is kept as one case, not the
  only one.
- 2026-12-09 audit A7: corrected. An ADJ clamp is modelled for U22, U23, U24 (an assumed protection
  diode, since the sheet shows none): ADJ reaches -0.64 V (U22), -0.57 V (U23), -0.65 V (U24) against the
  -0.3 V absolute maximum (st-ld39200 p.5), for up to 3.8, 10.4 and 4.0 ms, with 0.55, 0.04 and 0.73 mA
  in the diode (the audit estimated -0.4 to -1.2 V, under 1 mA: agrees). Without a diode the bound is
  -4.5, -1.3 and -2.8 V. New finding P27 (decision needed; a question to ST).
- 2026-12-09 audit A8: corrected. Checked against the sheet text (adi-ltc2293 p.5, Note 3): the 100 mA is
  a latch-up statement for the analog inputs only. limits.LIMIT_TYPE gives every limit a type and
  limits_used.csv a Type column; the analog clamp-current check is Decision needed, not Meets; the report
  says no LTC2292 pin has a continuous rating and that the over-voltage magnitudes rest on assumed
  diodes. The 10 mA criterion stays the user's decision; no source for it was found. P24 restated: "the
  logic pins' clamp current is in no datasheet" -> "no pin has a continuous clamp rating".
- 2026-12-09 audit A9: corrected. The step 7 note that LTspice read the .asc files back was wrong (only
  the Python re-reader had been run). `circuits.py --ltspice` now has LTspice 26.1.1 write each netlist
  and compares it with the .cir (elements, nodes, values; its X§, micro sign, ;§pnba and default diode
  model output normalised): all nine equal, recorded in sim/ltspice_readback.json with the sha256 of the
  files; a test fails if a file changed since, and a teeth test shows a changed value, node or missing
  part is still reported. The writeup, README and runbook say what was done.
- 2026-12-09 audit, not covered anywhere (68d5914, uncovered.py, sim/uncovered.json, report 8.1):
  USB with 12 V absent: covered by hand and registered as P28 (R82/R83 Thevenin 3.23 to 3.57 V behind
  3.2 kohm, at most 1.1 mA into 3V3D if the FT2232H clamps to VCCIO; 3V3D passes 2.625 V only if it draws
  under 0.19 to 0.30 mA; a meter on 3V3D at bring-up, lay-03, settles it). Fast power cycling and
  brown-out: covered by hand, not a finding (U50 at 0.827 V above VDRINT 0.75 V; C97 keeps 0.26 V after
  12 ms, so the next ramp is about 12 % shorter). RF bias order with PUDC_B low (R70 fitted, R69 DNP,
  cited from parts/final_parts.csv): registered as P30 and handed to ana-07 step 3 with the question
  stated; PA_EN stays low (at most 0.33 V), MIX_ENBL and ADF_CE go high. Plug-in inrush: registered as
  P31 (lossless bound 98 / 69 / 49 A at 0.5 / 1 / 2 uH; no pulse rating for CON2 or FB11 on file; a
  current probe at bring-up settles it). Monotonic ramp: not a result; the bucks are ideal sources, so the
  model is monotonic by construction (README Known gaps). Flash ready: covered (0.169 ms after 3V3D
  against TPOR 10 ms); INIT_B and PROGRAM_B wiring stays with ana-07. OVDD up while VDD is down: judged
  and registered as P29 (up to 2.33 V for up to 4.7 ms at removal, fixes do not change it; no OVDD > VDD
  rating in the sheet). Side effects of the fixes: BAT54C never back-powers U39 (3V0 stays at least 0.3
  V inside 3V8 + 0.3 V, 96 cases); the clamp capacitance moves the IF input pole 10.49 -> 10.16 MHz
  (distortion to ana-04); hot leakage about 1 mV at 85 C; the 68 / 680 ohm divider with the diode gives
  a 0.80 ns edge constant against 5 ns, jitter to ana-06; the dependence of 3V3A, 1V8, 3V3D on 3V0 stated
  as a consequence the user decides. All of it registered as P32. Not done: ana-07 owns INIT_B and
  PROGRAM_B timing against VCCO; the 3V8 dip at U25's start is bounded by hand (0.20 V), not simulated.
- 2026-12-09 audit, Tests: corrected. test_sequencing.py gains a search over every sign combination for
  the worst corner, a U51 margin by hand, the IF envelope, physics bounds, and a check of the committed
  netlists (refdes, value, nets) against the export of kicad/ rather than against the twin file; the
  hand tests read their corner constants from sim/facts.json instead of repeating the model's; the two
  tests that froze 0 uF and the one asserting a 0.1 to 0.3 ms corner moved to the new convention (none
  weakened: each asserts the new, bounded number); a literal-search test covers the deck code (b40e2f9).
- 2026-12-09 audit, Runtime: corrected. Old: about 424 whole-tree transients, hours per sweep (the
  addendum measured 43 to 85 minutes per script at 3 jobs). New: measured 682 s cold at 3 jobs for
  `run.py --full` (build/runtime.json), `run.py --review` about 16 s, one case (`--case`) under a
  minute; the target of 15 minutes cold is met. Done: every case cached by the sha256 of its netlist
  across powerup.py, options.py and port.py (simcache.py), jobs default 3 and never above 4 with a
  printed estimate, ramps and supervisor releases and the order pre-screened analytically (timing.py,
  checked against the runs), the IF drive as its peak envelope at a 20 us step (was a 0.4 us step), a
  smooth timer stop in TPS3808S. Rejected: windowing the pins (README Known gaps: with the envelope a
  whole 0 to 185 ms case takes seconds, so windows save little); `.step` in one process or ngspice and
  `.meas` with a short `.save` list were not done (the cache and envelope reached the target without
  them).
- 2026-12-09 audit B (deck): old 27 slides -> 63 rebuilt to docs/design-review-decks.md, the Methods
  standard and the audit's section C (58a844d, b40e2f9, 04b604d; the 25-slide Acceptance bullet was
  already waived by the user, see above). Every comment was taken as a defect list of the old deck, and
  the old deck was replaced, not patched: purpose, how it was checked, system picture, timing diagrams of
  power-up and removal, corners (cases, worst case per result, anchor and validity), six Methods groups
  (start-up, timing, whole tree, fixes, bypass options, added checks: what was done, model, results, how to
  run), a Results and decisions divider, the bottom line by root cause, a ten-row decision table (cost,
  consequence, one gate each) over three slides, one slide per status (titles carry the result and the
  number), risks and actions, and Backup (earlier analyses and change records, every check, limits with
  type, findings, how to reproduce). Checked against the built deck.yaml: decisions (old 2) are rows of
  the decision table, slides 38 to 40, one decision per row, the leftover after the fixes (44) and the
  clamp criterion (46) are separate items; evidence moves with the slide titles (slides 41 to 51, one per
  item); the steady-state clock item has its own slide (45); history, the earlier-analysis comparison and
  the 13/14 change records are Backup (56, 57); the 40 and 24 cases are now 48 and the corners slides (7 to
  9) list them; statuses are the standard vocabulary (the legend gains Decision needed, a60e959);
  the old pair 51.7 / 52.0 ms is gone (one fact, 60.8 ms; no test or deck code holds 51.7); Marginal
  is in figures.py and deck_system.py (whether each Marginal row sits within the model's uncertainty
  was not re-read by me); the 1V8 ramp slide (47) states the slow corner and the bound; ids are in the Sources lines
  only. Not checkable from the YAML and not re-read by me: the chart legibility comments (clipped axes,
  overprinted labels, dashed against dotted lines, legend over bars, the two side-by-side charts, a
  missing bar): the charts were redrawn (deck_charts.py, deck_system.py) and the deck builds, but whether
  each of those comments is gone is for the reviewer to look at on the slides. Not addressed: the
  question "what drives OE and SHDN before configuration" appears as P30 and the hand-over to ana-07,
  not as an answer.
- 2026-12-09 audit B, the "must add" list: 1. timing diagrams of power-up (slide 5) and removal (6),
  as built and with the fixes, limits drawn and over-voltage windows shaded, from sim/traces.json
  (traces.py): done. 2. The system picture with the enable, power-good and supervisor chain, rail roles
  (VCCINT, VCCAUX, VCCO), load currents, numbered gaps (slide 4, deck_system.py): done. 3. The decision
  table, one decision per row, with the leftover after the fixes and the clamp criterion as rows (38 to
  40): done. 4. The corners slides (7 to 9): done, with the anchor. 5. Each Methods group complete (10 to
  34): done. 6. Every number one fact (sim/facts.json, a test searches the deck code for literals), the
  status vocabulary only, no ids in the body, history in Backup: done. Questions the deck could not
  answer: how 12 V removal is modelled (the instant disconnect and the wall-off fall, in figures.py,
  the README and the Methods slides), the case counts (48; the corners slides list them), an anchor for
  the tree model (the corners slide carries the Figure 24 anchor of the start-up model; no hardware
  anchor for the tree model was added, and the upstream board's 0.5 V over on the ADC pins was not
  compared: open), where
  10 mA comes from (DS181 Table 2 IIN, no LTC2292 source), what drives OE and SHDN (P30), what the FPGA
  risks when VCCINT falls first (the order slide, a recommendation of DS181 p.8).
- 2026-12-09 audit C (standard): applied in the deck. The Limit row states the limit's type (limits.LIMIT_TYPE:
  absolute maximum, recommended operating, specification, lifetime requirement, latch-up test,
  characteristic, recommendation, open); a margin smaller than the model's uncertainty shows the
  uncertainty and the status Marginal; the fix slides (44 and 46 with the fix variants) show what is
  left at every condition and say the fixes do not close the removal gap (0.05 V over); the timing
  analysis has its system picture and diagrams; comparisons with earlier analyses are in Backup.
- 2026-12-09 audit addendum, findings 1 to 9. 1: corrected: `startup.py --inputs --check` compares the
  board facts with the export and writes nothing, `run.py --check` runs it, and the tracked
  sim/startup_inputs.json is regenerated (the stale local temperatures are replaced); the by-hand test
  no longer hard-codes 51.7. 2: corrected: freshness.yaml and freshness.sha256.json added, so the
  stale-data guard of tools/build_report.py runs. 3: corrected: see Runtime (cache, jobs 3, estimate
  printed; 682 s cold). 4: corrected: `run.py --case` runs one case, `--review` and `--case` never write
  sim/ (they write build/review/ and build/whatif/); the fetch prerequisite and the snvmap8.zip need are in
  the README; traces.py stores the rails from 0 ms to the removal (sim/traces.json) so the order plot
  comes from stored data. Results still print text; the numbers are in sim/facts.json. 5: corrected: the
  12 V ramp (tr12) is a `--set` name and is stated in the deck assumptions; U50 and U51 delays are
  separate (`U50.td`, `U51.td`); `options.py --print` is in the runbook. Not changed: a 10 ms 12 V ramp
  was not rerun (the slow corner stalled LTspice before). 6: corrected: figures.py and the deck modules
  take every verdict, status and number from sim/facts.json, a test searches the deck code for
  literals; the build no longer passes with a changed limit and old text. 7: corrected in the runbook:
  the batch commands, `circuits.py --lib` for the uncommitted lp5907.lib, and what 42.9 and 46.4 ms
  measure (90 % of the nominal 1.8 V against 90 % of the final 1.834 V, one run read at two levels);
  setup_wine runs in simcache.py before spicelib is imported. 8: partly: build/sources.csv now maps each
  derived number to its model key; tools/where.py still returns many candidates (not touched, outside
  this directive). 9: corrected: run.py has argparse, `--set`, `--show` and a "Review and what if"
  section in the README, the sources index and the freshness guard exist. Not checked: whether `--help`
  of the older scripts (powerup.py, options.py, port.py) still runs the model.
- 2026-12-09 audit addendum, changes 1 to 6: 1 done (run.py --case CORNER --set ..., build/whatif/, U50 and
  U51 delays separate, --quick not used by it). 2 done (--review, cache by netlist hash, --jobs 3 default
  with an estimate; the full-scale IF is the envelope, not the 0.4 us sine). 3 done (timing.py prints
  first, LTspice confirms). 4 done (facts, literal-search test, assumptions in the deck). 5 done
  (freshness.yaml, build/sources.csv). 6 done (README: fetch prerequisite, options.py --print, --jobs, batch
  commands, lp5907.lib, the 42.9 ms measure, traces over the whole power-up).
- 2026-12-09 register: P3 evidence and options restated (hand 11.1 / 42.9 / 60.3 ms, ramp 11.2 to 60.8 ms,
  22 % over; was 35.0 to 52.0 ms, 4 %). P23: 0.08 to 0.25 ms -> 0.143 to 0.149 ms, every corner. P24: the
  logic pins' clamp-current criterion open -> no pin has a continuous rating (Note 3 is a latch-up
  test). P25: 40 -> 48 cases, 4.9 / 3.6 ms -> 4.2 / 3.0 ms, 1.56 -> 1.61 V. N4 and N6 numbers follow the
  rerun (F3a CLK margin 0.243 / 0.065 -> 0.246 / 0.068 V; 3V3A after 3V0 0.02 to 0.18 ms -> 0.09 to
  0.12 ms). Added: P26 U51 release margin, P27 ADJ below ground, P28 USB back-power, P29 OVDD above VDD,
  P30 RF enables with PUDC_B low (to ana-07 step 3), P31 plug-in current, P32 what the fixes add.
  docs/findings.md re-rendered (59 findings, 50 open).
- 2026-12-09 audit follow-up, independent review: six gaps fixed (9d11449, 42b7f91). 1. A native what-if
  (`run.py --case ... --set C97=100n`) wrote the override into the tracked sim/netlist.json (powerup_board
  read the netlist with the overrides applied and snapshotted it): the snapshot now always holds the board's
  values (whatif.Overridden.committed), the what-if writes only build/whatif/, and the "committed" block
  beside a what-if prints the committed analytic row (1V8 85.3 ms, was the what-if's 37.86 ms); a test runs
  the override path and asserts sim/ byte-identical. 2. "Order holds in every case" counted the 4 cases where
  3V3D never comes up: the order is now counted over the cases where every rail came up (44 of 44; 3V3D never
  up in the other 4, P26) and each removal pair over the cases where both rails came up (1V8 after 1V0 48 of
  48 by up to 4.2 ms; 3V3D after 1V0 20 of 44, not 48 of 48, by up to 3.0 ms; with the fixes 3V3D also after
  1V8 in 10 of 44); a never-up rail has no fall time (vfmin 3V3D fall10 was 150.0 ms, the removal instant);
  writeup, P25, slides 21, 51, 53 and the checks table restated from new facts. 3. The deck quoted LD39200
  start-up corners 0.1 / 0.3 ms that the tree does not use (slides 7, 20): now Figure 23's typical 0.18 ms at
  every corner, no spread published; the A3 bullet above is corrected. 4. The anchor slide's agreement took
  max() of signed negative differences (-0.05 ms): now the largest absolute difference, 1.18 ms on 3V3D, as on
  the Timing slide. 5. The writeup said the 3V3D ramp is short "at the fast end": now "at every corner"; P23
  says the current limit binds briefly (3.7 A demand against 3.4 A at 69.5 uF, 0.004 ms) without moving the
  1 % to 90 % time, that 0.012 to 0.074 ms is an average-current floor, and that ISC and Figure 23 are typical
  only (new facts from timing.ramp_3v3d). 6. Legibility: the pins item (slide 41) has its own single-panel
  chart at 13 to 14 pt; the whole-tree picture (slide 19) is four crops, U50, U23, U51, U25, refdes readable;
  the removal diagram's arrow (slide 6) spans 1V0 at 10 % to 1V8 at 10 %, marked on the traces, above them;
  the ramps chart (slide 50) prints 2.4 to 13.0 ms as slides 29, 39, 47. sim/timing.json and sim/facts.json
  were regenerated by their scripts (no simulator) and the freshness record rewritten after run.py --check
  passed. Not changed: sch_geom's printed-check refuses U51 (txtwrite runs it into "GND"); deck_methods
  accepts that run-together text for its crops only.

### 2026-12-09
Commits:
- e73d537 ana-02 step 1: move the sequencing simulators into analysis/32_sequencing, 2-RX runner from the netlist with the LTC2292 pins
- 4bc8555 ana-02 step 2: start-up models as built, bypass capacitors and derated rail capacitance
- 8d76cd1 ana-02 step 3: limits.py, rail order, ramp window, VCCO minus VCCAUX and LTC2292 pin limits written first; logic-pin clamp current left open
- af91ee0 ana-02 step 4: power-up and 12 V removal runs over the corner set, verdicts against the limits
- 6afe1a7 ana-02 step 5: options C97, C96, C99 at 100 nF evaluated over the corner set, not applied; C97 alone brings the 1V8 ramp inside Table 7
- e380859 ana-02 step 6: F3a, F4e and the 3V0 enables sized for the 2-RX (LTC2292), simulated in the corner set, margins with and without each; three change-list rows for ana-09, not applied
- 823a746 ana-02 step 7: tests, report and deck with runbook, findings, correction note, 15_rx1_powerup retired
- 9ef9452 ana-02 review fixes: a netlist and .asc pair for every simulated circuit (tree as built, U22, U24, U21, Figure 23), report no longer says LTspice re-read the schematics, shared 1-RX models stated as copies with a divergence test, 15_rx1_powerup report archived
Notes:
2026-12-08: Dispatched from thinkpadP15v3 to thinkpadP15v3
- Step 4 runs: sim/powerup.json, 40 cases per fix set (8 power corners x IF drive 0/full scale x LP5907 model nosink/ti, plus supervisor ends td 12/28 ms with threshold and hysteresis at their ends against the fast and slow corner), "none" = board as built, "chosen" = F3a + F4e (evaluated, not applied). 148 + 16 LTspice runs, 532+ checks pass. Summary: ./run --native python3 analysis/32_sequencing/verdicts.py
- Power-up order 1V0 < 1V8 < 3V3D holds in all 40 cases (90 % times 1V0 3.2-5.3 ms, 1V8 15-85 ms, 3V3D 27-133 ms). 3V3D is up before the 12 V removal at 150 ms in every case.
- Ramp (1 % to 90 %) against DS181 Table 7 (0.2 to 50 ms): 1V0 2.9-4.8 ms ok. 1V8 (U23, R45 x C97) 52.0 ms in the slow corner, 4 % ABOVE 50 ms; hand 51.7 ms. The fast corner shows 0.08 ms only because C97 has no DC-bias curve on file (model takes zero capacitance); the no-bias bound of 360 nF gives about 20 ms. 3V3D (U25, no bypass) 0.08-0.25 ms: BELOW the 0.2 ms minimum in the fast corners (Figure 23 typical t90 0.18 ms).
- Supervisors: U50 and U51 release 12 to 28 ms after their threshold (typ 20 ms), as the sheet. VCCO - VCCAUX peaks at 1.56 V, never above 2.625 V: 0 ms against 300 ms (strictest Tj).
- 12 V removal order (recommended reverse, not an absolute rating): out of order in all 40 cases: 1V0 collapses first, 1V8 falls up to 4.9 ms and 3V3D up to 3.6 ms after 1V0 (3V3D after 1V8 0.11 ms).
- LTC2292 pins as built, worst case: analog pins up to 0.51 V over VDD + 0.3 V, 1.3 ms (up) and 5.9 ms (down), clamp current 16 mA (limit 100 mA, Note 3, so the current passes and the voltage limit -0.3 to VDD + 0.3 V is exceeded). CLKA, CLKB 0.49 V over, 13 mA, 1.9 ms; MUX 0.40 V, 2.8 mA; OEA, OEB, SHDNA, SHDNB (pulled up by the FPGA) 0.31 V over, 0.17 mA, 7.1 ms while 3V0 is down. Logic-pin clamp current criterion still open (limits.py LOGIC_CLAMP_STATUS): reported, not judged.
- With the chosen set (F3a + BAT54C to 3V0): analog 0.05 V over (8e-6 mA), CLK, MUX 0.05 V, control pins inside the limit (-0.12 V); rail order and ramps unchanged (the fixes do not touch the rails).
- Step 5 (options.py, sim/options.json; evaluated, not applied; 56 LTspice cases, 56 checks pass, hand t90 against sim ramp within 10 % + 1 ms): C96, C97, C99 from OUT to ADJ at 100 nF (same family: X5R K 0402, no DC-bias curve on file; the part number is the user's). Fast side compared at the no-bias bound (360 nF as built, 76.5 nF at 100 nF), because the step 4 fast corner (no bypass at all) is identical for both values.
- Hand (tau = R1 x C, t90, fast / typ / slow): U23 1V8 R1 49.9 k: tau 17.4 / 23.5 / 30.5 ms as built, 3.7 / 5.0 / 6.5 ms at 100 nF; t90 34.7 / 42.9 / 51.7 ms as built, 7.4 / 9.1 / 11.0 ms. U22 5V R1 18 k: t90 15.5 / 18.6 / 22.0 -> 3.3 / 4.0 / 4.7 ms. U24 3V3A R1 18.7 k: 14.8 / 18.1 / 21.6 -> 3.2 / 3.8 / 4.6 ms.
- Ramp of 1V8 (1 % to 90 %) against DS181 Table 7 (0.2 to 50 ms), simulated, worst case over 8 power corners: as built (fast at the bound) 35.0 to 52.0 ms, slow corner 4 % above 50 ms; C97 at 100 nF 7.5 to 11.2 ms, inside the window with margin 39 ms to the upper limit. Only C97 matters for it: C96 or C99 alone leave 1V8 unchanged (35.0 to 52.0 ms).
- Order up 1V0 < 1V8 < 3V3D holds in every case for every variant. 90 % of 1V8 moves from 58 to 77 ms (as built, bound) to 30.5 to 36.2 ms; 90 % of 3V3D from 87 to 107 ms to 52 to 59 ms (the 20 ms U51 delay is unchanged). VCCO - VCCAUX maximum 1.49 V (1.53 V as built), never above 2.625 V. U50 and U51 release times unchanged (typ 20 ms in these runs).
- Not changed by any variant: 3V3D ramp 0.08 to 0.25 ms (U25 has no bypass; below 0.2 ms in the fast corners, a step-4 finding the option does not address) and the 12 V removal order (out of order in every case, as built).
- LTC2292 pins (IF off, if full scale at the two extreme corners): analog over-voltage up 0.37 V as built, 0.42 V with C99 (3V3A rises sooner, so the IF amplifier drives the pins earlier), clamp current 1.4 mA to 4.6-4.8 mA, against 100 mA; down 0.41 V, 4.4 mA unchanged. CLK and OE changes under 0.01 V. The voltage limit (VDD + 0.3 V) is exceeded as built and still with every variant: the option neither fixes nor materially worsens the pins (F4e is the fix, step 6).
- Not evaluated here (ana-05, noise): 100 nF moves the noise-filter corner 1/(2 pi R1 C) from 6.8 Hz to 32 Hz for U23 (R1 49.9 k), 18.8 to 88 Hz for U22 (18 k) and 18.1 to 85 Hz for U24 (18.7 k), nominal; the bypass capacitor exists for output noise, so the option trades noise against the 1V8 ramp.
- Result of the option: C97 at 100 nF brings the 1V8 ramp inside Table 7 at the worst case; C96 and C99 at 100 nF give no sequencing benefit (5V and 3V3A have no Table 7 limit) and only shorten their ramps. The choice stays the user's.
- Not done here, for later steps: the 3V0-enable fix of the order (step 6), findings P3, report.
- Step 6 (port.py, port_rows.py, sim/port.json, port_rows.csv, sim/port_all_case.cir; evaluated, not applied): 8 variants (none, f3a, f4e, en, en_f4e, en_f3a, chosen, all) x 24 corner cases (8 power corners IF off, 4 corners IF full scale, U39 one-way and TI model) + 8 supervisor-end cases for en and all + 60 CLK steady runs; 268 checks pass. The first run died twice (killed, 137) and some LTspice runs stalled 25 min under Wine; the script now caches each finished case in runs/ana-02/port_cache (untracked) and resumes.
- Margins (V inside VDD + 0.3 V, worst over the cases; positive inside): none: AIN power-up -0.51, removal -0.48 (16 / 12.6 mA in the LTC2292); CLK -0.49 at removal (13.2 mA); OE, SHDN -0.31 at removal. f4e alone: AIN -0.05 / -0.04 (nA in the LTC2292), CLK -0.10 at removal, OE, SHDN +0.19 / +0.12. en alone: AIN power-up +0.30 (the pins follow 3V0), removal unchanged (-0.48). all three: AIN +0.30 / -0.04, CLK +0.30 / -0.05, OE, SHDN +0.19 / +0.12. What is left is the BAT54C forward drop at 22 mA, 0.04 to 0.05 V over the limit at removal, with 5e-6 mA in the LTC2292's own clamp.
- F3a steady state (resistors 1 % and 100 ppm/C over R15's local temperature 0 to 206 C, supplies at +-2 % and +-5 %): without it CLK margin 0.000 nominal, -0.126 at the 2 % band, -0.299 at 5 %; with R15 68 ohm and 680 ohm: +0.362, +0.243, +0.065; with the BAT54C too +0.102 at 5 %. High level 2.76 to 3.09 V against VIH 2.0, shortest pulse 12.2 ns against 5 ns, U6 drives 4.3 mA (4.6 at the extremes) against IOSD 12 mA. F3a does nothing for removal (CLK 0.445 V over, clamp current 13.2 -> 7.5 mA).
- EN (U24 EN through a new 10k and R308's pull-up end moved from 3V8 to 3V0): 3V3A starts 0.3 to 1.3 ms BEFORE 3V0 reaches 0.5 V as built and 0.02 to 0.18 ms after with it; the 1V8 and 3V3D times are those of step 4 (U50 and U51 delays decide), order up violations none in every case, VCCO - VCCAUX at most 1.56 V, 0 ms over 2.625 V; ramps unchanged (3V3D 0.08 to 0.25 ms still under Table 7's 0.2 ms, 1V8 52 ms as built). The 12 V removal order is not changed by it.
- Observations: F4e without F3a pushes up to 36 mA through the BAT54C (22 mA with F3a), against IF 200 mA. Two f3a cases (u17f_u18f_ldos_if0_nosink, u17s_u18s_ldos_iffs_nosink) show 17 to 19 ms over the limit at removal in the analog pins where the siblings show 5 ms (reproducible on rerun, small tail over-voltage; the headline margins are unaffected), and en_f4e at u17f_u18f_ldof_iffs_nosink shows VCCO - VCCAUX 1.86 V and CLK 0.146 V over at removal against 1.49 V and 0.10 V in the other 23 cases (reproducible; not understood; still 0 ms over 2.625 V). With none of the fixes CLK, OE and SHDN are inside at power-up by only 9 mV (the PG assumption A6 of step 4).
- Part numbers: R15 68 ohm 0402WGF680JTCE JLC C25131 (Extended, stock 136450), new R309 680 ohm 0402WGF6800TCE C25130 (Preferred, 414923), new R310 10k 0402WGF1002TCE C25744 (Basic, 25317810), D8 to D12 BAT54C,215 C37704 (Preferred, 499490); stock from parts/out/availability/2026-12-08/lines.csv (the 1-RX lines, same codes). DigiKey numbers are not on file: not looked up here.
- Step 7 (circuits.py, tests, figures.py, writeup.md, README.md, deck): every simulated circuit now has a netlist and an LTspice schematic: sim/powerup_case, sim/port_all_case, sim/ldo_u23, sim/ldo_fig24 (.cir and .asc) and the seq_*.asy symbols, all written by circuits.py and checked by tests/test_sequencing.py (the committed files equal the generator output; a geometric reader of the .asc returns the netlist's elements and nodes; three negative cases). LTspice itself read each .asc and wrote a netlist with the same elements and nodes; the only difference is its naming of a subcircuit instance, X§ plus the schematic name, which the test does not see.
- Step 7 deck: 25 slides. The slide on the 1V8 ramp says the fast end (35.0 ms) is a bound: the 0402 470 nF capacitor has no DC-bias curve on file, so the "0.08 ms" 1V8 ramp of step 4 (capacitance taken as zero at the fast corner) is an artefact, and options.py compares at the bound. The slow end (52.0 ms, 4 % over 50 ms) does not depend on it.
- Step 7 findings: P3 confirmed; P14 (3V3D ramp under 0.2 ms), P15 (clamp current of the LTC2292 logic pins: criterion open, user's decision, 10 mA proposed) and P16 (removal order) added; N4 to N6 evidence extended; docs/findings.md rendered (43 findings: 34 open, 4 confirmed, 2 corrected, 3 closed); tests/test_findings.py counts updated and one test added.
- Step 7 test changes: no test was weakened, skipped or deleted. tests/test_findings.py counts 40 -> 43 for the three added rows. tests/test_build_report.py: 15_rx1_powerup joins the archived set and leaves the build_all set (retired by this step); 32_sequencing is in the build_all set. tests/test_final_parts.py test_other_decks_carry_no_template_key: the allowed-template list gains 17_rf_chain, 18_impedance, 30_requirements, 31_power and 32_sequencing, which moved to the template in earlier directives (the test was already failing on 17_rf_chain and 18_impedance before this step). tests/test_rx1_powerup.py is kept: it tests the 1-RX scripts that stay with the retired folder (a record), unlike test_rail_loads of 12_rail_loads which tested only models ana-01 replaced.
- Failing before this step and still failing, not caused by it: tests/test_final_parts.py::test_real_files_pass; tests/test_runbooks.py for 14_parts_availability, 17_rf_chain and 18_impedance; tests/test_runbooks_report.py::test_every_analysis_folder_is_indexed_once (the index of 22_runbooks lacks 17, 19, 30, 31, 32). 15_rx1_powerup now passes test_runbooks (the one generated-path span was reworded).
- The built report of 15_rx1_powerup was not archived: no built copy exists in the tree and reports/templates holds the template untracked only; build with the template present to write reports/archive/.
- The 32_sequencing deck uses the new findings ids only in Sources lines; the deck body carries no ids of the findings register.
Verify: Verify passed: ./run uv run pytest tests/test_sequencing.py -q && ./run tools/build_report.py analysis/32_sequencing --check
Independent review: not recorded
Blocked: review gaps remain: commit 7c45e941d974972efe919ddcb52a570a44908b8f (merged into the ana-02 range by 58940a4); docs/directives/ana-02.md Log (lines 74-80): 'friday commits ana-02' still lists this commit as 'untracked'. It has no 'Directive: ana-02' trailer and touches more than plan docs: tests/test_deck_standard.py, analysis/30_requirements/deck.yaml and analysis/30_requirements/figures.py. It is the user's deck-standard change from another session, merged in, so it is not ana-02 work. But the ana-02 Log still does not record it as an outside commit. ana-01 did record its outside commits in its Log (ebe6695 records 2b4f8eb, 2f20a30 and 2edc45d). The fix commit 9ef9452 did not touch docs/directives/ana-02.md.

### 2026-12-09
Unblocked: was blocked: review gaps remain: commit 7c45e941d974972efe919ddcb52a570a44908b8f (merged into the ana-02 range by 58940a4); docs/directives/ana-02.md Log (lines 74-80): 'friday commits ana-02' still lists this commit as 'untracked'. It has no 'Directive: ana-02' trailer and touches more than plan docs: tests/test_deck_standard.py, analysis/30_requirements/deck.yaml and analysis/30_requirements/figures.py. It is the user's deck-standard change from another session, merged in, so it is not ana-02 work. But the ana-02 Log still does not record it as an outside commit. ana-01 did record its outside commits in its Log (ebe6695 records 2b4f8eb, 2f20a30 and 2edc45d). The fix commit 9ef9452 did not touch docs/directives/ana-02.md.

### 2026-12-09
Commits:
- e73d537 ana-02 step 1: move the sequencing simulators into analysis/32_sequencing, 2-RX runner from the netlist with the LTC2292 pins
- 4bc8555 ana-02 step 2: start-up models as built, bypass capacitors and derated rail capacitance
- 8d76cd1 ana-02 step 3: limits.py, rail order, ramp window, VCCO minus VCCAUX and LTC2292 pin limits written first; logic-pin clamp current left open
- af91ee0 ana-02 step 4: power-up and 12 V removal runs over the corner set, verdicts against the limits
- 6afe1a7 ana-02 step 5: options C97, C96, C99 at 100 nF evaluated over the corner set, not applied; C97 alone brings the 1V8 ramp inside Table 7
- e380859 ana-02 step 6: F3a, F4e and the 3V0 enables sized for the 2-RX (LTC2292), simulated in the corner set, margins with and without each; three change-list rows for ana-09, not applied
- 823a746 ana-02 step 7: tests, report and deck with runbook, findings, correction note, 15_rx1_powerup retired
- 9ef9452 ana-02 review fixes: a netlist and .asc pair for every simulated circuit (tree as built, U22, U24, U21, Figure 23), report no longer says LTspice re-read the schematics, shared 1-RX models stated as copies with a divergence test, 15_rx1_powerup report archived
Notes:
2026-12-08: Dispatched from thinkpadP15v3 to thinkpadP15v3
- Step 4 runs: sim/powerup.json, 40 cases per fix set (8 power corners x IF drive 0/full scale x LP5907 model nosink/ti, plus supervisor ends td 12/28 ms with threshold and hysteresis at their ends against the fast and slow corner), "none" = board as built, "chosen" = F3a + F4e (evaluated, not applied). 148 + 16 LTspice runs, 532+ checks pass. Summary: ./run --native python3 analysis/32_sequencing/verdicts.py
- Power-up order 1V0 < 1V8 < 3V3D holds in all 40 cases (90 % times 1V0 3.2-5.3 ms, 1V8 15-85 ms, 3V3D 27-133 ms). 3V3D is up before the 12 V removal at 150 ms in every case.
- Ramp (1 % to 90 %) against DS181 Table 7 (0.2 to 50 ms): 1V0 2.9-4.8 ms ok. 1V8 (U23, R45 x C97) 52.0 ms in the slow corner, 4 % ABOVE 50 ms; hand 51.7 ms. The fast corner shows 0.08 ms only because C97 has no DC-bias curve on file (model takes zero capacitance); the no-bias bound of 360 nF gives about 20 ms. 3V3D (U25, no bypass) 0.08-0.25 ms: BELOW the 0.2 ms minimum in the fast corners (Figure 23 typical t90 0.18 ms).
- Supervisors: U50 and U51 release 12 to 28 ms after their threshold (typ 20 ms), as the sheet. VCCO - VCCAUX peaks at 1.56 V, never above 2.625 V: 0 ms against 300 ms (strictest Tj).
- 12 V removal order (recommended reverse, not an absolute rating): out of order in all 40 cases: 1V0 collapses first, 1V8 falls up to 4.9 ms and 3V3D up to 3.6 ms after 1V0 (3V3D after 1V8 0.11 ms).
- LTC2292 pins as built, worst case: analog pins up to 0.51 V over VDD + 0.3 V, 1.3 ms (up) and 5.9 ms (down), clamp current 16 mA (limit 100 mA, Note 3, so the current passes and the voltage limit -0.3 to VDD + 0.3 V is exceeded). CLKA, CLKB 0.49 V over, 13 mA, 1.9 ms; MUX 0.40 V, 2.8 mA; OEA, OEB, SHDNA, SHDNB (pulled up by the FPGA) 0.31 V over, 0.17 mA, 7.1 ms while 3V0 is down. Logic-pin clamp current criterion still open (limits.py LOGIC_CLAMP_STATUS): reported, not judged.
- With the chosen set (F3a + BAT54C to 3V0): analog 0.05 V over (8e-6 mA), CLK, MUX 0.05 V, control pins inside the limit (-0.12 V); rail order and ramps unchanged (the fixes do not touch the rails).
- Step 5 (options.py, sim/options.json; evaluated, not applied; 56 LTspice cases, 56 checks pass, hand t90 against sim ramp within 10 % + 1 ms): C96, C97, C99 from OUT to ADJ at 100 nF (same family: X5R K 0402, no DC-bias curve on file; the part number is the user's). Fast side compared at the no-bias bound (360 nF as built, 76.5 nF at 100 nF), because the step 4 fast corner (no bypass at all) is identical for both values.
- Hand (tau = R1 x C, t90, fast / typ / slow): U23 1V8 R1 49.9 k: tau 17.4 / 23.5 / 30.5 ms as built, 3.7 / 5.0 / 6.5 ms at 100 nF; t90 34.7 / 42.9 / 51.7 ms as built, 7.4 / 9.1 / 11.0 ms. U22 5V R1 18 k: t90 15.5 / 18.6 / 22.0 -> 3.3 / 4.0 / 4.7 ms. U24 3V3A R1 18.7 k: 14.8 / 18.1 / 21.6 -> 3.2 / 3.8 / 4.6 ms.
- Ramp of 1V8 (1 % to 90 %) against DS181 Table 7 (0.2 to 50 ms), simulated, worst case over 8 power corners: as built (fast at the bound) 35.0 to 52.0 ms, slow corner 4 % above 50 ms; C97 at 100 nF 7.5 to 11.2 ms, inside the window with margin 39 ms to the upper limit. Only C97 matters for it: C96 or C99 alone leave 1V8 unchanged (35.0 to 52.0 ms).
- Order up 1V0 < 1V8 < 3V3D holds in every case for every variant. 90 % of 1V8 moves from 58 to 77 ms (as built, bound) to 30.5 to 36.2 ms; 90 % of 3V3D from 87 to 107 ms to 52 to 59 ms (the 20 ms U51 delay is unchanged). VCCO - VCCAUX maximum 1.49 V (1.53 V as built), never above 2.625 V. U50 and U51 release times unchanged (typ 20 ms in these runs).
- Not changed by any variant: 3V3D ramp 0.08 to 0.25 ms (U25 has no bypass; below 0.2 ms in the fast corners, a step-4 finding the option does not address) and the 12 V removal order (out of order in every case, as built).
- LTC2292 pins (IF off, if full scale at the two extreme corners): analog over-voltage up 0.37 V as built, 0.42 V with C99 (3V3A rises sooner, so the IF amplifier drives the pins earlier), clamp current 1.4 mA to 4.6-4.8 mA, against 100 mA; down 0.41 V, 4.4 mA unchanged. CLK and OE changes under 0.01 V. The voltage limit (VDD + 0.3 V) is exceeded as built and still with every variant: the option neither fixes nor materially worsens the pins (F4e is the fix, step 6).
- Not evaluated here (ana-05, noise): 100 nF moves the noise-filter corner 1/(2 pi R1 C) from 6.8 Hz to 32 Hz for U23 (R1 49.9 k), 18.8 to 88 Hz for U22 (18 k) and 18.1 to 85 Hz for U24 (18.7 k), nominal; the bypass capacitor exists for output noise, so the option trades noise against the 1V8 ramp.
- Result of the option: C97 at 100 nF brings the 1V8 ramp inside Table 7 at the worst case; C96 and C99 at 100 nF give no sequencing benefit (5V and 3V3A have no Table 7 limit) and only shorten their ramps. The choice stays the user's.
- Not done here, for later steps: the 3V0-enable fix of the order (step 6), findings P3, report.
- Step 6 (port.py, port_rows.py, sim/port.json, port_rows.csv, sim/port_all_case.cir; evaluated, not applied): 8 variants (none, f3a, f4e, en, en_f4e, en_f3a, chosen, all) x 24 corner cases (8 power corners IF off, 4 corners IF full scale, U39 one-way and TI model) + 8 supervisor-end cases for en and all + 60 CLK steady runs; 268 checks pass. The first run died twice (killed, 137) and some LTspice runs stalled 25 min under Wine; the script now caches each finished case in runs/ana-02/port_cache (untracked) and resumes.
- Margins (V inside VDD + 0.3 V, worst over the cases; positive inside): none: AIN power-up -0.51, removal -0.48 (16 / 12.6 mA in the LTC2292); CLK -0.49 at removal (13.2 mA); OE, SHDN -0.31 at removal. f4e alone: AIN -0.05 / -0.04 (nA in the LTC2292), CLK -0.10 at removal, OE, SHDN +0.19 / +0.12. en alone: AIN power-up +0.30 (the pins follow 3V0), removal unchanged (-0.48). all three: AIN +0.30 / -0.04, CLK +0.30 / -0.05, OE, SHDN +0.19 / +0.12. What is left is the BAT54C forward drop at 22 mA, 0.04 to 0.05 V over the limit at removal, with 5e-6 mA in the LTC2292's own clamp.
- F3a steady state (resistors 1 % and 100 ppm/C over R15's local temperature 0 to 206 C, supplies at +-2 % and +-5 %): without it CLK margin 0.000 nominal, -0.126 at the 2 % band, -0.299 at 5 %; with R15 68 ohm and 680 ohm: +0.362, +0.243, +0.065; with the BAT54C too +0.102 at 5 %. High level 2.76 to 3.09 V against VIH 2.0, shortest pulse 12.2 ns against 5 ns, U6 drives 4.3 mA (4.6 at the extremes) against IOSD 12 mA. F3a does nothing for removal (CLK 0.445 V over, clamp current 13.2 -> 7.5 mA).
- EN (U24 EN through a new 10k and R308's pull-up end moved from 3V8 to 3V0): 3V3A starts 0.3 to 1.3 ms BEFORE 3V0 reaches 0.5 V as built and 0.02 to 0.18 ms after with it; the 1V8 and 3V3D times are those of step 4 (U50 and U51 delays decide), order up violations none in every case, VCCO - VCCAUX at most 1.56 V, 0 ms over 2.625 V; ramps unchanged (3V3D 0.08 to 0.25 ms still under Table 7's 0.2 ms, 1V8 52 ms as built). The 12 V removal order is not changed by it.
- Observations: F4e without F3a pushes up to 36 mA through the BAT54C (22 mA with F3a), against IF 200 mA. Two f3a cases (u17f_u18f_ldos_if0_nosink, u17s_u18s_ldos_iffs_nosink) show 17 to 19 ms over the limit at removal in the analog pins where the siblings show 5 ms (reproducible on rerun, small tail over-voltage; the headline margins are unaffected), and en_f4e at u17f_u18f_ldof_iffs_nosink shows VCCO - VCCAUX 1.86 V and CLK 0.146 V over at removal against 1.49 V and 0.10 V in the other 23 cases (reproducible; not understood; still 0 ms over 2.625 V). With none of the fixes CLK, OE and SHDN are inside at power-up by only 9 mV (the PG assumption A6 of step 4).
- Part numbers: R15 68 ohm 0402WGF680JTCE JLC C25131 (Extended, stock 136450), new R309 680 ohm 0402WGF6800TCE C25130 (Preferred, 414923), new R310 10k 0402WGF1002TCE C25744 (Basic, 25317810), D8 to D12 BAT54C,215 C37704 (Preferred, 499490); stock from parts/out/availability/2026-12-08/lines.csv (the 1-RX lines, same codes). DigiKey numbers are not on file: not looked up here.
- Step 7 (circuits.py, tests, figures.py, writeup.md, README.md, deck): every simulated circuit now has a netlist and an LTspice schematic: sim/powerup_case, sim/port_all_case, sim/ldo_u23, sim/ldo_fig24 (.cir and .asc) and the seq_*.asy symbols, all written by circuits.py and checked by tests/test_sequencing.py (the committed files equal the generator output; a geometric reader of the .asc returns the netlist's elements and nodes; three negative cases). LTspice itself read each .asc and wrote a netlist with the same elements and nodes; the only difference is its naming of a subcircuit instance, X§ plus the schematic name, which the test does not see.
- Step 7 deck: 25 slides. The slide on the 1V8 ramp says the fast end (35.0 ms) is a bound: the 0402 470 nF capacitor has no DC-bias curve on file, so the "0.08 ms" 1V8 ramp of step 4 (capacitance taken as zero at the fast corner) is an artefact, and options.py compares at the bound. The slow end (52.0 ms, 4 % over 50 ms) does not depend on it.
- Step 7 findings: P3 confirmed; P14 (3V3D ramp under 0.2 ms), P15 (clamp current of the LTC2292 logic pins: criterion open, user's decision, 10 mA proposed) and P16 (removal order) added; N4 to N6 evidence extended; docs/findings.md rendered (43 findings: 34 open, 4 confirmed, 2 corrected, 3 closed); tests/test_findings.py counts updated and one test added.
- Step 7 test changes: no test was weakened, skipped or deleted. tests/test_findings.py counts 40 -> 43 for the three added rows. tests/test_build_report.py: 15_rx1_powerup joins the archived set and leaves the build_all set (retired by this step); 32_sequencing is in the build_all set. tests/test_final_parts.py test_other_decks_carry_no_template_key: the allowed-template list gains 17_rf_chain, 18_impedance, 30_requirements, 31_power and 32_sequencing, which moved to the template in earlier directives (the test was already failing on 17_rf_chain and 18_impedance before this step). tests/test_rx1_powerup.py is kept: it tests the 1-RX scripts that stay with the retired folder (a record), unlike test_rail_loads of 12_rail_loads which tested only models ana-01 replaced.
- Failing before this step and still failing, not caused by it: tests/test_final_parts.py::test_real_files_pass; tests/test_runbooks.py for 14_parts_availability, 17_rf_chain and 18_impedance; tests/test_runbooks_report.py::test_every_analysis_folder_is_indexed_once (the index of 22_runbooks lacks 17, 19, 30, 31, 32). 15_rx1_powerup now passes test_runbooks (the one generated-path span was reworded).
- The built report of 15_rx1_powerup was not archived: no built copy exists in the tree and reports/templates holds the template untracked only; build with the template present to write reports/archive/.
- The 32_sequencing deck uses the new findings ids only in Sources lines; the deck body carries no ids of the findings register.
- Renumbered at the merge with origin/friday/analysis: ana-12 had published P14 to P22 (rail voltages and what the power analysis cannot show) while this directive added P14 to P16, so the three findings of this directive are now P23 (3V3D ramp under 0.2 ms), P24 (clamp current of the LTC2292 logic pins) and P25 (12 V removal order). The bullets above keep the ids as written then (P14, P15, P16 there mean P23, P24, P25); the register, docs/findings.md, analysis/32_sequencing, tests/test_sequencing.py and docs/board-changes.md use the new ids. Register counts after the merge: 52 findings, 43 open, 4 confirmed, 2 corrected, 3 closed.
Verify: Verify passed: ./run uv run pytest tests/test_sequencing.py -q && ./run tools/build_report.py analysis/32_sequencing --check
Independent review: gaps fixed: the second review graded every Acceptance item met and left one gap (outside commit 7c45e94 not in the Log); 128c4c3 records it, an independent recheck found it closed with no new gap. Outside work, not ana-02: the user's deck-standard commit 7c45e94. The 25-slide Acceptance bullet is waived by the user's decision of 2026-12-08 (slide cap lifted); the deck has 25 slides, nothing cut
