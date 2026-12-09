# Audit of the plan, the power analysis and the decks, 2026-12-08

Asked for by the user on 2026-12-08: does the plan make a good audit of the existing board, and
can the reports carry a design review in which the analyses are gone through, opened, run and
modified live. Three independent reviews (the engineering of `analysis/31_power`, a
rerun-and-modify trial, an audience reading of decks 13, 14, 30 and 31) and a reading of the plan
and the directives. What changed because of it: the audit rules in `docs/goals/analysis.md`, the
amended `docs/design-review-decks.md`, and ana-12 (goal `analysis-audit`).

State audited: `friday/analysis` at 9434ac5 (ana-01 done, before the Methods slides of ana-10).

## 1. The plan

Sound as an audit of an inherited, hardware-proven board: requirements first, one model per
subsystem from the netlist, limits before results, a findings register, a design review with a
change list, then layout review. Gaps:

1. Directives ana-02 to ana-09 still capped the deck at 25 (30) slides against the user's lifted
   cap and the Methods section. Fixed in ana-03 to ana-09; waived for the running ana-02.
2. Nothing checked a rail's voltage against what its loads accept (only against damage and
   dropout). Now a goal rule ("operating ranges") and ana-12 step 3.
3. Worst case was stacked without bound: electrical corners were taken at local temperatures of
   200 C that the same report calls "not predictions". Now a goal rule (corners clamped at the
   rated maximum, three cases reported).
4. No model was compared with anything outside itself, although the upstream board ran on
   hardware. Now a goal rule (anchor and validity).
5. Items an analysis cannot show had no owner: buck loop stability with 33 uH, the load step of
   the PA, a buck's output on a fault. Now findings that name the bench measurement (rule), and
   the PA load step goes to ana-05.
6. No single place shows that every changed part's symbol pins and land pattern were checked
   against its datasheet (done piecemeal in par-12, par-17, lay-02). For the `layout-review`
   refresh: one table, every part changed since upstream, pins and pattern, with pages.
7. ana-01 to ana-08 are `Accept: auto` and the user first sees them together at ana-09. The deck
   form is still moving, so decks built overnight may need a refresh pass after the user's
   review of the first one with Methods (the models are the costly part and are not affected).
8. `layout-review` is still written for two boards and the old parts; its refresh is planned but
   not written.

## 2. The power analysis (`analysis/31_power`)

Recomputed by hand and agreeing: U17 on-time 76 ns typical and 62 ns worst; fold-back from 13.1 V;
ripple 25 mA on 1V0 and 82 mA on 5V6; board rise 65 C at 6.5 W and 10 W/m2K; the PA's 324 C as a
sum; U22 headroom -257 mV at the stated corner. Datasheet constants could not be checked against
the PDFs (not in the worktree).

Errors:

1. `thermal.py` `Plate.__init__`: the package term of the "theta JA less the JEDEC plate" parts is
   computed at the swept film coefficient, so it grows with cooling. "The FPGA cannot be cooled
   at any coefficient" is an artefact; with theta JB 6.9 C/W the FPGA is about 82 C on a board
   held at 70 C. The required coefficients of U8, U17 to U19 and U21 are inflated the same way.
   (Confirmed by reading the code.)
2. `bucks.py`, `regulators.py`: worst-case voltages use local temperatures of 195 to 215 C for
   the divider resistors. U22 headroom is -257 mV there, -10 mV at 85 C local and +104 mV over
   tolerance alone; U24 -7, +150, +222 mV. P10 is real but marginal, not "258 mV short".
3. `loads.py`, `thermal.py`: the inductor's resistance is subtracted from an efficiency graph
   that does not contain it. U18's own loss is about 0.48 W, not 0.27 W; the 12 V budget is about
   0.45 W short at the maximum.
4. `loads.py`: the typical efficiency of 3V8 and 1V0 is read from the 500 kHz curve.
5. `vccint.py`: "maximum" static current is the typical at 85 C; "typical" is at a 26 C junction.
6. The TPS7A49 reference appears as 1.185 and 1.188 V, and the quoted range centres on 1.194 V.
7. `thermal.py`: the PA dissipation subtracts 24.4 dBm of RF from a current given at 22 dBm.
8. `regulators.py`: dropout scaled linearly to zero at light load.
9. U22's input reaches 5.98 V against the LD39200's 6.0 V maximum operating input; only a test
   mentions it.
10. To check against the sheet: the LMR51420's 5.1 A peak limit and 70 ns minimum on-time.

Holes: rail voltage against each load's range (by hand: 1V8 worst 1.90 V against 1.89 V for
VCCAUX; 3V3A 3.46 V worst against the ADF4158); load-transient response; buck loop stability
(declared not showable, no owner); a buck's output over-voltage on a fault; input capacitor RMS
current; the hot-plug circuit was never run in LTspice.

Tests: independent for the plate resistance, the hot-plug closed form and the netlist drift; most
"hand" tests repeat the model's equation with the model's constants; some read the stored output
or pin a conclusion.

Traceability: the writeup's numbers are facts filled at build time (good: nothing typed), but the
chain behind U22's headroom is circular (`regulators.json` to `thermal.json` to
`local_temperature.csv` and back) and the plate physics sits in a retired folder.

## 3. The decks

Deck 31 has the right skeleton; its two headline results (junction temperatures, the hot-plug
voltage) are asserted from models the deck does not show (ana-10's Methods slides address that),
and numbers differ between slides. Defects by slide (deck 31 as built at 0022a1a):

- 2: decisions without cost or consequence; one is a wait, not a decision; a bare finding id.
- 3 to 4: nine Gap rows of which three are one cause (still air); "556 W/m2K" without meaning;
  a 16 mV margin shown as Gap; the hot plug quoted against 38 V when 24 and 25 V are crossed
  first; 4.7 uF each against 16.3 uF on slide 14.
- 5: half-empty boxes, no power tree, the legend not the standard's.
- 6 to 7: 197 to 324 C in titles while the deck says such numbers are not predictions; 6.5 and
  11.4 W here, 6.8 and 11.7 W on slide 14 with no condition named; a note over the axis.
- 8, 15: the same content twice; a topic title; finding ids; FB4 "no rating" against deck 13's
  2.2 A.
- 9: a Gap declared against a typical-only limit; the footnote and the chart disagree on which
  frequency corner is worst; no consequence of fold-back.
- 10: the evidence row is not about ripple; bars not aligned with labels.
- 11: 5.382 V is not explained by the stated tolerances; what fails in dropout is not said; Gap
  beside "wait".
- 12 to 13: notes over axes; the hot-plug circuit and cable not shown; more than twice the input
  not explained.
- 14, 16: a Meets slide holding a Gap row; a miss listed under "the rest meets".
- 17: rows without a gate; three open items missing.
- 19 to 20: buck peaks 1.28, 0.51, 1.08 A against 1.24, 0.49, 1.03 A elsewhere.

Across decks: the built decks 13 and 14 predate the standard (par-22 rebuilds them); the deck 30
that was read tags the ambient as Requirement 6 where `docs/requirements.md` has REQ-05 (to
confirm on a fresh build); table slides leave the lower 40 % empty at the smallest type.

Changes made to the standard: a decision table with cost and consequence; the bottom line by root
cause with a consequence; a system picture and a corner slide; Result, Limit, Margin and How
obtained rows; one status per slide; what changes with each option; one fact per number; no
out-of-range headline; chart rules; no finding ids in the body.

## 4. Rerun and modify

A trial on a scratch copy of `analysis/31_power`: rerun from the runbook, one evaluation alone,
three what-ifs (ambient 85 C, PA current up 20 %, 22 uH inductors), the hot-plug simulation, and
tracing one slide number to its source.

What works: Docker is picked up with no setup; the models rerun in about a minute and the report
in under a minute; the writeup and deck are generated (88 facts, 16 tables), so headline numbers,
titles and tables follow a rerun.

What does not:

1. Every what-if needed edits to tracked files, and the inductor one needed an assert removed;
   there is no override. A question took 2 to 4 minutes to reach a slide.
2. 10 to 14 commands per question; the runbook's "second pass is the fixed point" did not
   converge; `--check` writes for six models and only compares for three.
3. The report built, exit 0, from an inconsistent state twice (stale data, a crashed model).
4. Inputs copied into code and text: the ambient in `temperature_audit.py`, "33 uH" and "22 dBm"
   in labels, so the deck said "inside 0 to 85 C" over a 70 C audit.
5. `--show` prints raw dictionaries; `--help` runs the model.
6. The 31 runbook says LTspice is not installed and nothing opens the circuits; both are wrong
   (`./run --sim-gui ltspice FILE.asc` works). No batch command exists. LTspice gives 42.31 V at
   the jack against the model's 42.41 V.
7. Slide to source: five hops and three searches; no index.
8. The first report build fails on the uncommitted deck template, which the 31 runbook does not
   name.

Each is now in the goal's what-if rule and in ana-12 step 7.

## ana-02

Audit of `analysis/32_sequencing` (directive ana-02, finished), 2026-12-09: an engineering review, a deck
review and a rerun-and-modify trial. The fixes ran as the follow-up `ana-02-audit`, decided by the user
(trailers `Directive: ana-02-audit`); the ana-02 Log records each item as corrected or rejected.

Engineering. Agreed on recomputation: the typical 1V8 and 3V3D times, the supervisor delays, the TPS7A49
soft start, the F3a clock level and the Figure 24 anchor. Nine errors: the slow corner was not the worst
(sign search now: U23 90 % at 60.3 ms by hand, ramp 60.8 ms, 22 % over 50 ms, was 51.7 / 52.0 ms and 4 %);
VREF +-2 % was never applied and U51's release level can sit above the lowest 1V8 (margin -3.5 mV, 3V3D
never up in 4 of 48 cases); a capacitor with no bias curve counted as 0 uF (now a bounded minimum, C97
145 nF; 3V3D ramp 0.08 to 0.25 ms became 0.143 to 0.149 ms, set by U25's start-up, not its current limit);
C97 maximum 594.6 -> 517 nF; no power-on currents (added); no mixed corners, dropout or slow 12 V fall
(added; P25 now 48 cases, 4.2 / 3.0 ms, 1.61 V); no ADJ clamp (ADJ reaches -0.65 V against -0.3 V); the
100 mA of LTC2292 Note 3 is a latch-up figure, not a clamp rating (every limit now carries a type); the
Log wrongly said LTspice had read the .asc files (it now has, all nine equal their .cir). All nine
corrected; one detail not taken: the audit's reading of the 3V3D ramp as current-limited.

Not covered, now covered or registered. USB with 12 V absent (P28), RF enables with PUDC_B low (P30,
handed to ana-07 step 3), plug-in current (P31), OVDD above VDD (P29) and the side effects of the fixes
(P32) are findings that name what settles them; brown-out, fast cycling, flash timing and the BAT54C
back-power are covered by hand or on the tree model; the monotonic ramp is a stated limit of the model;
INIT_B and PROGRAM_B stay with ana-07.

Tests and runtime. The by-hand tests repeated the model's constants and could not catch the worst-corner
error: they now read facts, and a test searches every sign combination; the netlist is compared with the
export of kicad/, not its twin. A full sweep took hours; the cache by netlist hash, an analytic pre-screen
and the IF as its peak envelope bring it to 682 s cold at 3 jobs, the review set to about 16 s, one case
under a minute. Windowing, `.step` and ngspice were not done.

Deck. 27 slides, none answering a decision (no cost, gate or evidence, "40 cases" unlisted, mixed statuses,
no system picture, timing diagram or corners slide, illegible crops, history in the body). Rebuilt to 63
slides to the design-review standard: purpose, system picture, timing diagrams of power-up and removal,
corners and anchor, six Methods groups, a ten-row decision table, one slide per status, risks, Backup.
Every number is a fact of sim/facts.json and a test searches the deck code for literals. Chart-legibility
comments were fixed by redrawing and need a reviewer's look on the slides. The 25-slide cap was already
waived.

Rerun trial. A what-if needed a code edit and 43 to 85 minutes; a limit change built with wrong text; the
tracked inputs rewrote themselves; 32 had no freshness guard. Now `run.py --review`, `--case` with `--set`
(writing to build/whatif/), freshness.yaml, build/sources.csv, facts-driven text and a runbook with the
fetch prerequisite and batch commands. Not changed: the candidates `tools/where.py` returns.

Outcome. Corrected: errors 1 to 9, the tests and runtime paragraphs, the deck, the standard's items (type
of limit, uncertainty, what a fix leaves). Rejected: one reading of the 3V3D ramp, windowing the pins.
Registered: P26 to P32 (new), P3, P23, P24, P25 restated; 59 findings, 50 open.
