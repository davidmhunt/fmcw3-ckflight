# analysis: Agreed requirements and one reproducible analysis per subsystem, 2-RX board
Status: blocked: superseded 2026-12-14 by the reset plan (PLAN.md Steps 4-5: goals analysis-breadth and analysis-depth); the user's decision
Base: friday/rf-review
Land: pr

## Goal
The requirements and capabilities of the radar are agreed with the user, and each subsystem of
the 2-RX board (`kicad/`; power tree, power sequencing, RF chain, IF chain and ADC, supply noise, clock and
PLL, FPGA I/O, spurs) has one analysis that rebuilds from the current schematics with one command
and judges every check against a limit written beforehand, at the worst case. It holds when the
target set has no assumed design value, `./run tools/build_all.py --check` passes with the eight
canonical analyses in it, `docs/findings.md` gives every finding a status, and the design review
(ana-09) lists the requirement-by-requirement result and the first change list for the user.

## Directives
1. spec-01: Requirements and capabilities agreed with the user, the derived limits, and the
   findings register
2. ana-01: Power tree: rail loads, buck operating points, regulators, thermal and the 12 V input
3. ana-10: Methods slides for the power deck: one group per evaluation, with the parts, the
   model, the results and how to run it
4. ana-02: Power sequencing, up and down, with the regulator start-up modelled as built
5. ana-03: RF chain: TX, LO and receive levels to the mixer output, with corners
6. ana-13: Shared analysis kit: decks built from review data, and the helpers every analysis
   repeats
7. ana-04: IF chain and ADC to the decimated output: response, noise, aliasing and range
8. ana-05: Supply noise from the bucks to the VCO, PLL, mixer, IF amplifier, ADC and clock
9. ana-06: Clock distribution and the PLL: loop, phase noise, chirp and spurs at the 20 MHz PFD
10. ana-07: FPGA I/O and digital interfaces: levels, timing, overstress and the firmware hand-off
11. ana-08: Frequency plan and spur budget
12. ana-11: Archive the superseded analyses and reports, so analysis/ holds only the current
    2-RX set
13. ana-09: Coverage check, firmware requirements, design review and the first change list

## Notes
- Written 2026-12-03 after the design, analysis and plan review of that day
  (`reports/temp/design_plan_review_2026-12-03.md`, untracked; its findings P1-P9, R1-R9, I1-I5 are
  seeded into `docs/findings.md` by spec-01, so the directives cite the register, not the file).
- The user's decisions, 2026-12-03: analyses first on the schematics as they stand, then change
  passes, iteratively; both boards continue and every analysis covers both; the requirements are
  the first step; the open directives of the old plan are not polished but folded in here.
- The user, 2026-12-08: the 1-RX (`kicad-1rx/`) is shelved (goal `rx1-shelved`), so every
  analysis covers the 2-RX only; this replaces "every analysis covers both" above. The 1-RX
  power-sequencing fixes (the CLK divider, the BAT54C clamps, the 3V0 enable order) are carried to
  the 2-RX, and ana-02 step 6 names the 1-RX rows they come from. Finding I5 (1-RX only) moved to
  `rx1-shelved` with the board.
- Replaces the goal `sim-spurs` (never approved, never run), whose files this plan removes: sim-01
  is ana-05, the buck half of sim-02 is ana-01 and its IF half ana-04, sim-03 is ana-06, sim-04 is
  ana-08. sim-05 (PSpice for TI) is not planned: TI access is still pending, and ana-01 says what
  cannot be shown without the encrypted LMR51420 model.
- Base is `friday/rf-review` (stacked on `friday/parts`). The schematic baseline is the 2-RX
  after par-17 and par-20 (the user, 2026-12-03, now that parts can be bought through JLC global
  sourcing: the 2-RX is back on the LTC2292 with the LP5907 at U39; rx1-07, once part of the
  baseline, is shelved with the 1-RX on 2026-12-08). spec-01 may run before par-20 is accepted;
  ana-01 starts once par-20 is finished (done or awaiting review: the user, 2026-12-08, asked for
  work to continue overnight with par-20 and par-21 awaiting review), with `friday/parts` merged
  into this branch (done 2026-12-08, f3a3a64). The rf-01
  and rf-02 models are the starting point for ana-03. Retarget when the earlier goals land.
- Review findings P8, I4 and I2 concerned the AD9238 and are closed by that decision; the
  directives no longer answer them.
- Run order is the list order: ana-03 and ana-04 give ana-05, ana-06 and ana-08 the levels, the IF
  response and the noise floor they need.
- `layout-review` (lay-01 to lay-03, plus lay-04 for the impedance rework) follows this goal on
  today's boards and is refreshed while this one runs. The change passes (`changes`) and the layout
  and order work (`build`) are planned after ana-09.
- ana-01 to ana-08 are `Accept: auto`: the independent reviewer grades each against its Acceptance,
  and the user reviews the whole at ana-09 (and spec-01 at the start). Change any of them to
  `Accept: user` before approval if a per-analysis review is wanted.
- The user, 2026-12-12: ana-06 to ana-08 are paused while analyses 31 to 35 are brought up to the
  survey-first rule (`docs/analysis-audit-2026-12-12.md`), and their steps are amended at the
  user's word: each gains a first step, the survey, and its named concerns become deep dives of
  the survey's rows.

## Rules
- Frozen schematics: nothing under `kicad/` is changed in this goal. A change an analysis wants
  becomes a row in `docs/findings.md` with the options and the evidence.
- 2-RX only: every analysis runs for `kicad/` (2-RX) from its own netlist
  (`kicad-cli sch export netlist`, through `./run`). The 1-RX (`kicad-1rx/`) is shelved (goal
  `rx1-shelved`) and is not analysed; a 1-RX design is read only where it is the source of a fix
  carried to the 2-RX (ana-02 step 6).
- Current design: component values, nets and part numbers are read from the netlist export when
  the analysis builds, never typed in. A test fails when a refdes, value or net the model depends
  on is missing or differs from what the model expects.
- Limits before results: system limits come from `analysis/targets/limits.yaml` (spec-01), each
  with its source; datasheet limits cite the datasheet id and page. An analysis that needs a limit
  that does not exist stops and raises it for the user; it does not choose one.
- Worst case: every check reports the typical value and the worst case over component tolerance,
  datasheet minimum and maximum, and the temperature and supply range of the requirements, and is
  judged at the worst case. Ceramic capacitors are derated for DC bias from the vendor curve. A
  headline number states its uncertainty and is not quoted more finely than that.
- Temperature (the user, 2026-12-03): the requirements give a minimum and a maximum ambient. Every
  check is evaluated at both ends, at the local temperature of the part from ana-01
  (`analysis/31_power/local_temperature.csv`: ambient plus board and self heating), not at the
  ambient. A passive takes its temperature coefficient on top of tolerance and DC bias (the
  capacitor's dielectric class, the resistor's TCR, the current derating of inductors and beads);
  an active part takes its datasheet minimum and maximum over temperature, and where its sheet
  gives only 25 C figures the report says so beside the number. A part used outside its rated
  range, or with no rating on file, is a finding.
- One model per subsystem: the existing models each directive names are moved or imported, not
  written again. When a folder is superseded, its README says which canonical folder replaces it,
  it leaves the set `tools/build_all.py` builds, its tests move with the model or are removed with
  the reason in the Log, and its last built report is copied to `reports/archive/`.
- Tests check physics: each headline number has a test against an independent calculation (a hand
  calculation or a second method written in the test), not against the model's stored output.
- Findings: every finding goes into `docs/findings.md` (id, board, severity, what, evidence,
  analysis, options, status). A seeded finding that a directive is told to answer is confirmed,
  corrected or closed there with the evidence.
- Simulated circuits are committed as a netlist and an LTspice schematic (`.asc`) that describe
  the same circuit, with a test that compares them, and the writeup shows the KiCad sheet the
  circuit comes from with the refdes each model part stands for (the user, 2026-11-20).
- Reports and runbooks as in `docs/goals/parts.md` (the user, 2026-12-02): a review-ready report
  and deck in the style of analyses 13 and 14, the answer first, and a `README.md` runbook after
  `analysis/RUNBOOK_TEMPLATE.md`, indexed in `MANUAL.md`.
- Decks follow `docs/design-review-decks.md` (the user, 2026-12-08: every deck works as a design
  review; `analysis/30_requirements` is the reference): each deck.yaml sets
  `standard: design-review` and passes `tests/test_deck_standard.py` (purpose and decisions,
  bottom line, item slides by importance, risks and actions, Backup). In short: title-slide subtitle "Prepared by: David Hunt"; an outline with pills; one or two
  slides per item, each tagged with the requirement it checks ("Requirement 3", the summary
  layout's `tag`; numbers from `docs/requirements.md`); words, not identifiers, in titles and body
  (ids only in the Sources line); dates only in a Status row; side material in a Backup section
  after "How to reproduce"; no slide cap for now (the user, 2026-12-08: expand as needed for
  depth).
- Methods slides (the user, 2026-12-08, on the ana-01 deck): every analysis deck carries a
  "Methods" section ahead of the results and decisions (the user, later that day: methods in
  front of decisions; the order is at the top of `docs/design-review-decks.md`), with a group of
  slides per evaluation (model, simulation or audit) tagged "Method N: name" with a one- or
  two-word name: what was done with the parts included (the
  schematic crop with them highlighted, or the board image), the diagram of the simulated circuit
  or of the calculation, the results, and how to run it and view the results. The form is in
  `docs/design-review-decks.md` item 7; `tests/test_deck_standard.py` checks it. ana-02 to ana-08
  build theirs as part of their deck step; ana-10 adds them to the ana-01 deck.
- Audit rules (2026-12-08, from the audit of the ana-01 analysis and deck the user asked for; the
  record is `docs/analysis-audit-2026-12-08.md`). They hold for ana-03 onward and ana-12 brings
  ana-01 up to them:
  - Corners are stated and physical. Each analysis has a corner table (every varied parameter,
    its range, the source, and which combination forms the worst case), in the writeup and on one
    deck slide. Every check reports three cases: typical; worst over tolerance, supply and the
    ambient range; and worst with the local temperature on top. A local temperature used for an
    electrical corner is clamped at the part's rated maximum: a part hotter than its rating is a
    thermal finding of ana-01, not an electrical corner, and a result that exists only above the
    rating is reported as such and is not the headline.
    The worst corner is found, not assumed: where a result depends on several tolerances the
    model evaluates every sign combination (or the monotonic direction is proved in a test); a
    tolerance that is defined is applied. A part with no derating curve takes a bounded,
    physical range with its source (never zero, never above what the dielectric class allows);
    corners of independent parts are not tied to one flag, so mixed cases run. (Audit of
    ana-02: the reported worst case of the 1V8 ramp was 52 ms where the true corner gives 63 ms.)
  - Model validity. Every modelled headline states its range of validity and is compared with an
    anchor that does not come from the model: the upstream board's behaviour on hardware
    (`docs/surveys/upstream-survey.md`, the firmware as built), a vendor evaluation-board figure,
    or a limiting case with a known answer. A number the analysis itself calls "not a prediction"
    is never a title, a bottom-line row or a finding's evidence; the quantity that is valid (the
    cooling needed, the margin at the rated temperature) is.
  - Operating ranges, not only limits of damage. Every supply, input and bias a part of the
    subsystem receives is checked at the worst case against that part's recommended operating
    range (and its absolute maximum), with the datasheet page.
  - What the analysis cannot show is owned. Each item it cannot show (a loop stability, a
    transient, an unpublished figure) is a row of `docs/findings.md` that names the bench
    measurement or the data that settles it, so lay-03's bring-up list and ana-09 pick it up.
  - One source per constant. A datasheet constant is written once, with its sheet and page, and
    imported everywhere else (the tests included). At least one test per headline uses a second
    method or a datasheet figure, not the model's own equation with the model's own constants.
    A model's inputs do not depend on its own outputs through a stored file; where two models
    feed each other the run order is one command and the iteration is stated.
  - What-if (the user, 2026-12-08: analyses are opened, run and modified live in a design
    review). Each evaluation runs alone from the command line and prints its result table. Any
    target, load, ambient or component value can be overridden for one run without editing a
    tracked file (`--set name=value`, repeatable; a netlist value by refdes), the run prints what
    changed against the committed result, and the runbook has a "What if" section with three
    worked examples. Every number in the writeup and the deck comes from a data file through a
    fact or a table, so a rerun changes the slides.
    Run time is a requirement: the whole analysis reruns cold in about 15 minutes and one
    what-if case in about a minute. A sweep is designed for that (what can be computed
    analytically is; a simulation runs once per distinct corner, only over the time window that
    matters; every case is cached by the hash of its netlist and shared between scripts; at most
    4 parallel jobs), and a long run that cannot be avoided is recorded with
    `friday result write` and not rerun by Verify. (Audit of ana-02: about 500 transients, hours.)
    From the rerun-and-modify trial of 2026-12-08 (audit section 4), each analysis folder also has:
    one driver `run.py` that runs its models in order, iterates any loop between them until it
    converges and stops on the first failure (`--from NAME`, `--set`, `--whatif NAME` writing to
    `build/whatif/NAME/`); the same command line on every model (argparse, a working `--help`,
    `--check` compares and never writes, `--show` prints an aligned table and takes a rail or a
    refdes); no input copied into code or text (the ambient, a part value, "33 uH" in a label:
    read from the targets, the netlist or a fact, and a test searches for the literals); a
    source index `build/sources.csv` written with the figures (slide, fact, value, data file and
    key, model file and line, input) so a number on a slide is found in one step; a batch
    command for each simulated circuit in the runbook beside the GUI command
    (`./run --sim-gui ltspice FILE.asc`); and the report build refuses, or marks the deck
    "STALE", when a data file is older than its inputs. Shared pieces go in `tools/` when the
    branch has them (`tools/whatif.py`, the staleness guard in `tools/build_report.py`: ana-12
    builds them); an analysis that starts before they land keeps the same interface inside its
    own folder and ana-09 folds it onto the shared tool.
- Survey first, then deep dives (the user, 2026-12-12, after the audit of analyses 31 to 35 they
  asked for; the record is `docs/analysis-audit-2026-12-12.md`: "each analysis should evaluate the
  board in its entirety first (and clearly report/explain that) and then do a deep dive of specific
  concerns that come from that not the other way around"). These rules hold for ana-06 onward, and
  analyses 31 to 35 are brought up to them by commits with the trailer `Directive: <id>-audit`:
  - Stage 1, the survey. Every analysis has `coverage.yaml`: one row for every part, rail and net
    of its subject, the subject being read from the netlist (the sheets, nets or part classes the
    file names), never typed as a list of parts. A row gives what the item is, the screening
    result (typical, and the worst case with its corner), the limit or reference, the margin, the
    uncertainty, the method (`simulated`, `behavioural`, `calculated`, `datasheet`, or
    `not evaluated` with the reason and the finding that owns it), the evaluation that produced
    it, and a status. `tools/coverage.py` checks it against the netlist and a test fails when an
    item of the subject has no row or a row names something the netlist no longer has. The survey
    is the first section of the writeup and the first section of the deck after the purpose, with
    the count by method and by status, before any single concern.
  - Simulate what can be simulated. Every core circuit of the subject (each regulator and
    converter with its filter, each amplifier stage with its bias, each filter and matching
    network) is simulated in the survey where a model can be run (LTspice, openEMS, an
    S-parameter cascade). Where the vendor model cannot be run (encrypted TI models, a file not
    fetched) a behavioural model built from the datasheet is used and the row says
    `behavioural` with the sheet figures it is fitted to (the user, 2026-12-12: this counts as
    simulated when labelled). A row judged from a datasheet number alone says `datasheet`.
  - Stage 2, deep dives. A row gets a deep dive when its worst-case margin is under 3 dB or
    10 %, when it is out of range, when it has no runnable model, or when its uncertainty exceeds
    its margin (thresholds agreed by the user, 2026-12-12). Each deep dive names the survey row
    it comes from; an evaluation with no survey row behind it is a gap. A seeded finding is a row
    to confirm or correct, not the agenda. The analysis does not stop for review between the
    stages; the survey is its own commit.
  - One corner table holds every worst-case factor: each varied parameter, its range and source,
    every placeholder input with the range it is given (an open target, an assumed isolation, a
    figure taken from another analysis and the spread it brings), and the combination that forms
    the worst case of each check. No worst-case factor exists in code that is not a row of the
    table; a test compares the two. The worst case is searched on the effect being judged, in the
    unit of its limit, not on an intermediate quantity. Each headline states how much of its
    spread comes from this analysis and how much is inherited.
  - Tests from the physics. The test of a headline computes it again from netlist values and
    datasheet constants written in the test, without calling the model's functions; a test that
    calls the model to check the model does not count. The reviewer reproduces the worst case of
    two headlines by hand from the corner table before the first review round.
  - A comparison with a reference that is not a limit (an open limit's formula, a noise floor)
    uses the reference words of `tools/deckkit.py`, never "Gap" or "Meets".
  - A person can review it (the user, 2026-12-12: "a human person should be able to go through
    and review each analysis that was performed in code or in a spice simulator as well as
    reviewing the artifacts"). `analysis/INDEX.md` lists every folder with its status (current,
    superseded by, reference), directive, question, report and the reading order. Each README
    opens with a generated evaluation map (question, model, inputs, simulation, results, figure,
    slides, findings, test). Each simulated circuit's `.asc` is drawn with wires, left to right,
    with board reference designators and engineering values, and the runbook gives the trace to
    plot and the number to expect. A number on a slide is traced in one step through
    `build/sources.csv`. Inputs are in `data/`, committed results in `sim/`, generated files in
    `build/`. `tools/build_report.py --check` writes no tracked file, and every analysis rebuilds
    at HEAD.
  - The numbers do not move without a reason. When a fix changes a headline, the Log (or the
    audit record) gives the old value, the new value and the cause in one line.
- Review of each analysis (the user, 2026-12-08: "do the same sort of evaluations as possible
  for each of the remaining analyses"; made leaner on 2026-12-09 at the user's word after the
  cost of ana-01 to ana-03 was measured: one review, not two). The directive's independent
  reviewer applies `docs/analysis-review-checklist.md` in full (engineering, the rerun and
  what-if trial it performs itself, the deck read slide by slide), and the orchestrating session
  adds one outside engineering review of the subsystem before the next analysis starts. Gaps are
  fixed inside the directive; findings found after it is finished are commits with the trailer
  `Directive: <id>-audit`. The record of each is appended to
  `docs/analysis-audit-2026-12-08.md`, and a lesson that holds for every analysis is added to
  these rules, the checklist or `docs/design-review-decks.md`.
- Efficiency (the user, 2026-12-09: get through every analysis at this depth). Each analysis is
  started with `tools/new_analysis.py` and uses `tools/analysis_kit.py` (driver, corner search,
  cached simulation runner, constants) and `tools/deckkit.py`: it writes its models, its tests
  and `review.yaml`; it does not write slide layout. Each step has its own implementer, and an
  implementer that passes about 120 tool calls commits what is finished, reports what remains
  and is continued by a fresh one. Iterate with `tools/build_report.py --deck-only`; build the
  PDF once at the end. Search with one `grep` instead of opening files in turn. One analysis
  runs at a time.
- Archive (the user, 2026-12-08): a superseded analysis folder goes to `analysis/archive/` and its
  report to `reports/archive/` (ana-11 for the folders that exist now; a later directive that
  supersedes a folder archives it the same way).
- The firmware repo `davidmhunt/fmcw3-ckflight-fw` is read only (clone in `runs/fnd-01/fw`).
  Firmware-facing results go into `docs/firmware-requirements.md`, each with the firmware file,
  line and commit it concerns.
- Bash may read and search files (`grep`, `cat`, `head`, `sed -n`; the user, 2026-12-09); files are
  created and changed only with Edit and Write.

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the title,
  Goal, the frozen-schematics and board rules and the ana-01 gate (par-20 only) changed.
- 2026-12-08: the user asked for work to continue overnight; ana-01 may start with par-20 and
  par-21 awaiting review (`friday/parts` merged); a rule added for the deck style of the
  requirements review.
- 2026-12-08: the user asked for methods slides in every analysis deck (a group per evaluation:
  what was done, the parts with a picture, the simulation diagram, the results, how to run and
  view it); the deck standard, its test and a goal rule added, and ana-10 added before ana-09 to
  bring the ana-01 deck (done) up to it.
- 2026-12-08: the user asked to preview ana-10 now: approved and moved to run after ana-01, on its
  own branch (Land: pr) in a second session while ana-02 runs. ana-11 added and approved, after
  ana-08 (the user's request to archive the superseded analyses and reports).
- 2026-12-08: audit of the plan, the ana-01 analysis and the decks (the user asked for it;
  `docs/analysis-audit-2026-12-08.md`): the audit rules added, the slide cap removed from the
  Acceptance of ana-03 to ana-09, the deck standard amended, and ana-12 (goal `analysis-audit`)
  added to correct the power analysis in a second clone.
- 2026-12-08: the user moved the Methods section ahead of the results and decisions and asked
  for a one- or two-word name in each method tag; the deck standard, its test and the Methods
  rule changed (decks 31 and 32 are pending: ana-12 and the audit fix of ana-02).
- 2026-12-08: the user asked for the audit of ana-01 to be repeated for every analysis and for
  the rules to follow what it teaches; the "Audit after each analysis" rule added.
- 2026-12-09: lessons of the ana-02 audit added to the Audit rules (the worst corner searched, bounded
  derating, mixed corners, run time) and to the deck standard (the limit's type, margin against
  uncertainty, what a fix leaves, the timing diagram, history in Backup).
- 2026-12-09: the user took the efficiency plan after the cost breakdown of ana-01 to ana-03:
  ana-13 (the shared kit) added before ana-04; one review per analysis by the checklist plus one
  outside engineering review; small agents; the final step of ana-04 to ana-08 split; one analysis
  at a time; Bash may read files.
