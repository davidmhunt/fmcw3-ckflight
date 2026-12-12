# ana-13: Shared analysis kit: decks built from review data, and the helpers every analysis repeats
Status: done
Goal: analysis
Node: any
Deliverable: code
Verify: ./run uv run pytest tests/test_deckkit.py tests/test_analysis_kit.py tests/test_deck_standard.py tests/test_build_report.py tests/test_manual.py -q && ./run tools/build_report.py analysis/33_rf_chain --check
Hardware: none

## Goal
The parts of an analysis that the first three (31_power, 32_sequencing, 33_rf_chain) each wrote by
hand become shared tools, so ana-04 to ana-08 write only their models and a review data file. It
holds when the RF-chain deck is rebuilt from review data by the shared builder with no loss of
content, a new analysis folder can be started from a scaffold, and the measured cost of a deck
change drops (the Log states the before and after).

Why (the user, 2026-12-09, after the cost breakdown of ana-01 to ana-03: three agents of ana-02
made 360 to 500 tool calls each and the directive re-read 190 million tokens of context; the
largest were deck builds, each analysis writing a 900-line figure script and a 600-line deck file):
"I'd actually like to go with your plan and your recommendations."

## Steps
1. Inventory, as notes only (`runs/ana-13/notes.md`): what `figures.py`, `deck.yaml`, `run.py`,
   the what-if code, the corner code and the simulation runners of 31, 32 and 33 have in common,
   and the interface each shared tool needs. Read the three folders and `tools/` (whatif, where,
   pictures, build_report, deck_template); change nothing.
2. `tools/deckkit.py` with `tests/test_deckkit.py`: builds a complete `deck.yaml` in the order of
   `docs/design-review-decks.md` from one review data file per analysis
   (`analysis/NN_name/review.yaml`) and the analysis's facts and tables. The data file holds, in
   words and fact references only: the title; the purpose and what is not covered; the
   evaluations (name, question, method, parts, inputs, conditions, limits of the model, picture,
   model diagram, result figures, run commands, test); the system picture; the corners and the
   anchor; the checks (item, requirement, result typical / worst / worst with temperature, limit
   and its type, margin, status rule, method, figure, options with cost, recommendation); the
   decisions (question, options with cost and consequence, recommendation, gate); risks and
   actions; backup tables. The builder lays out every slide type (purpose, how it was checked,
   system picture, corners, a Methods group, the Results divider, bottom line grouped by root
   cause, decision table, item slide, the rest meets, risks, backup), derives each status from
   the numbers and the stated rule (never typed), fills slide references from keys, splits long
   tables, and refuses a number that is not a fact. It writes `build/sources.csv`.
3. The RF-chain deck through the builder: write `analysis/33_rf_chain/review.yaml`, cut the
   slide assembly out of its `figures.py` (the chart functions stay), rebuild, and compare slide
   by slide with the deck ana-03 built (same content, same order; note improvements). Record the
   line counts before and after in the Log.
4. `tools/analysis_kit.py` with `tests/test_analysis_kit.py`, consolidating what 31 and 32
   already have (move, do not rewrite; `tools/whatif.py` is the base): the driver class behind
   each folder's `run.py` (order, iteration to convergence, `--from`, `--case`, `--set`,
   `--whatif`, `--check` that never writes, `--show` as an aligned table, `--help`); the corner
   search over every sign combination with the three reported cases and the clamp at the rated
   temperature; the cached simulation runner (case key from the netlist hash, LTspice batch
   through `--sim-batch`, a job limit of 4, a printed time estimate, `.meas` and a short save
   list); the datasheet-constant table (value, sheet, page) with a lookup the tests import; the
   freshness record. Point 31 and 32 at it only where it is a drop-in.
5. `tools/new_analysis.py NN name`: a scaffold of a folder (run.py, review.yaml with every
   section and a comment per field, README from `analysis/RUNBOOK_TEMPLATE.md` with the What-if
   section, freshness.yaml, a test file with the netlist-dependency and second-method test
   stubs). `analysis/RUNBOOK_TEMPLATE.md` brought up to the rules.
6. Faster iteration: `tools/build_report.py --deck-only` and `--no-pdf` (skip LibreOffice while
   iterating; `--check` unchanged); the Docker `./run uv run` path keeps its environment between
   calls instead of installing 25 packages each time (a named volume or a baked environment;
   `docker/` and MANUAL updated); `./run` prints nothing extra.
7. Records: MANUAL rows for each tool, `docs/design-review-decks.md` gains a short "How decks are
   built" section pointing at `review.yaml`, the goal's rules name the kit, and the Log states
   the measured before and after (lines an analysis writes for its deck; time and tool calls to
   change one check and rebuild).

## Rules
- Small agents (the user, 2026-12-09): each step is done by its own implementer; an implementer
  that passes about 120 tool calls commits what is finished, reports what remains, and the step
  is continued by a fresh one.
- Move and generalise existing code; do not write a second implementation beside a first.
- No change to any analysis result: the rebuilt 33 deck carries the same numbers.

## Out of scope
- Converting the 31_power and 32_sequencing decks to `review.yaml` (ana-09 does it if time
  allows; their decks stay as built).
- Any model, schematic or requirement change.

## Allowed commands
- `./run *`

## Log

### 2026-12-12
Commits:
- 1839aa9 ana-13 step 2: tools/deckkit.py builds a design-review deck.yaml from review.yaml and the analysis facts
- 63a5833 ana-13 step 3: the RF-chain deck is built from review.yaml by tools/deckkit.py; figures.py and methods.py keep facts, charts and tables
- 7f702f8 ana-13 step 4: tools/analysis_kit.py (driver, corner search, cached simulation runner, constants table, freshness); 31 and 33 run.py, 31 datasheet and clamp, 32 simcache built on it
- 3bca15c ana-13 step 5: tools/new_analysis.py scaffolds an analysis (run.py, review.yaml, runbook with What if, freshness.yaml, test stubs); RUNBOOK_TEMPLATE brought up to the rules
- 02e3258 ana-13 step 6: build_report --deck-only and --no-pdf; ./run keeps the uv environment in a named volume
- 241d004 ana-13 step 7: design-review-decks gains How decks are built (review.yaml, deckkit, new_analysis)
- ee58446 ana-13: kit Driver keeps the --check/--set refusal wording (test_whatif passes); tests for build_report --deck-only and --no-pdf
Notes:
- Step 1 inventory (read only; nothing changed). Sizes now: figures.py 1010 / 798 / 1020 lines (31 / 32 / 33); deck.yaml 1412 / 1404 / 1194; methods 791 (31) / 571 (33) / deck_methods+deck_charts+deck_system 994 (32); run.py 156 / 291 / 171.
- tools/deckkit.py, tools/analysis_kit.py, tools/new_analysis.py do not exist yet; tools/whatif.py (435), where.py (255), pictures.py (368), freshness.py, build_report.py (395), deck_template.py (1141) do. The directive's rules already name deckkit and analysis_kit as if present: steps 2 and 4 create them.
- figures.py common skeleton in all three: req_numbers() (reads docs/requirements), J()/table() loaders, write(name, head, rows) CSV writer, style()/save() matplotlib, a facts dict F (31 and 33 via rfdata V/D/S recorder; 32 via f/fa/fs), judge(margin, unc) -> Meets/Marginal/Gap, checks()/statuses(), tables() writing the *_deck.csv files, class Pos(dict) (slide number by key, "@@key@@" placeholder) with _subst() (byte-identical in 31, 32, 33), deck() building the slide list, main() writing deck.yaml with a "Written by ..." header, facts.json, facts_sources.csv and where.build_sources(). Only the chart functions and the text differ per analysis.
- deck() slide order in 33 (the template for deckkit): title; purpose (summary, rows This review / Not covered / Evaluations / Reading order); method ("How it was checked", steps); system picture (figure, with numbered marks); corners (table); anchor (table); Methods group slides from methods.build(C, P) (returns slides and the key positions); Results divider (bullet); bottom line (outline layout, heads # / Root cause and what depends on it / Key number / Status / Consequence; rows built by row(key, title, dependents, number, consequence, evid)); decisions (table: question, options with cost, recommendation, gate, evidence slide); item slides (summary layout, pills "Result: status", tag, rows Finding / Why it matters / Result / Limit / Margin / How obtained / Options / Recommendation / Status, optional figure + caption + sources); "The rest meets" table; Risks and actions table (fill by owner); Backup divider and CSV tables (layout table with `table:` file); How to reproduce (steps). Layouts used across the three decks: summary 55, table 45, figure 41, steps 22, bullet 9, outline 6, title 3, method 3. 31 and 32 follow the same order.
- Status is typed per item in 33 (STATUS_BY from statuses(), judge(margin, scale=3.0)) and 31 (judge(margin, scale, tight=0.10)); 32 judge(margin, uncertainty, scale). The rule differs only in the tightness (3 dB or 10 %); deckkit needs: value typ / worst / worst-with-temperature, limit, limit type (min, max, band), margin unit (dB, %, V), tightness, uncertainty; the builder computes the margin and the word.
- Methods slides: 33 methods.py and 32 deck_methods.py group by evaluation with the same per-group slide kinds (what: rows Parts included / Inputs / Conditions / Limits of the model + schematic crop or board picture; diagram of the circuit or calculation; results figure; how to run and view = steps with commands and a test). tag "Method N: name". Crops through tools/pictures.sch_crop / board_picture / circuit_diagram (32 adds its own tiled_crop, deck_methods.py line 71, to move into pictures or deckkit). 31 methods.py is the same again.
- Interface deckkit needs (review.yaml): title; board; purpose (covers, not covered, reading order); evaluations[] {name, question, method, parts (refdes + sheet), inputs, conditions, limits_of_model, picture {sheet crop refs | board refs | circuit .net/.asc}, diagram, figures[], run {commands, gui, test}}; system {figure, marks keyed by check id}; corners[] {parameter, range, source, worst_combination}; anchor[] {headline, anchor, source}; checks[] {id, item, requirement, typ, worst, worst_temp (fact keys), limit, limit_type, margin_rule, tight, method, figure+caption, why, options with cost, recommendation, root_cause group, decision id}; decisions[] {id, question, options {text, cost, consequence}, recommendation, gate, check}; risks[] {item, owner, action, check}; backup[] {title, csv or table, size}. Facts: a module-level fact lookup (key -> text with value, source file+key, model line) as rfdata.V/D/S does today; refuse any digit string in review.yaml prose that is not a {fact} reference (a regex check, with an allow list for requirement numbers and slide numbers); slide references written as @@key@@ and resolved by Pos/_subst; table splitting by deck_template.split_rows; sources.csv via where.build_sources plus facts_sources.csv.
- run.py in the three: 31 (digest of results, run_model via subprocess, loop to fixed point, --check/--show/--set/--whatif), 33 (the same, PRE/LOOP/POST lists, OWNS map name -> model, LOOP_FILES digest, max-iter 6, copy scratch to build/whatif/LABEL), 32 (different: --full/--review/--case/--check/--jobs, simulation steps, no fixed-point loop). Common: argparse with the docstring as help and epilog, model order list, subprocess run with exit on first failure, env with whatif.ENV removed, the --set -> owning model routing, the scratch folder copy, writing freshness.sha256.json after a whole run, --from. Differences to carry in the class: order groups (pre, loop, post), the loop digest files, OWNS, extra modes (--case, --full, --review) as hooks. Driver interface: Driver(here, order=[...], loop=[...], loop_files=[...], owns={...}, extra=callable) with main(argv).
- what-if code: tools/whatif.py already shared (early, parser, run, data_dir, scratch_dir, sets_from, compare_rows, print_table, cached, scale_rows, apply_netlist). 33 reuses it; 32 reuses it for --set parsing but has its own name tables (CASE_NAMES, SUP_NAMES, apply_part_sets, name_set) and prints through its own print_case. analysis_kit moves nothing from whatif; it imports it.
- corner code: no shared module. 31 bucks.py and rail_voltage.py: part_temps(ref, case, clamp) clamps the local temperature at the rated maximum (R_T_MAX_C), vout_corners with itertools.product over the tolerances, three cases typ / worst / local_worst. 33 build_stages.py and splitter.py: product over resistor signs and datasheet min/max. 32 sequence.py and startup.py: product over capacitance and divider corners (capk, adjk). Shared pieces to extract: sign_combinations(params) generator, three_cases(fn, typ, tol, local) returning typ / worst / worst_local, clamp_temperature(t_local, t_rated_max), and an assertion helper "monotonic direction proved" for the tests. The three implementations use different data shapes, so the first drop-in is 31 bucks.part_temps and the product loop; 33 and 32 keep their loops until their shape fits (ana-13 step 4 says drop-in only).
- simulation runners: 32 simcache.py (142 lines: ensure_wine, key = hash of the netlist text + ton, cached(text), run(text, names, ton_us, timeout), Raw/_Trace wrapper, pmap(fn, items, jobs, label, est_s) with the job limit and a time estimate, summary()). 31 hotplug_ltspice.py and 33 passives_sim.py / coupler_sim.py call spicelib or openEMS directly with no cache by netlist hash (coupler_sim caches by inputs in data/). The shared runner is simcache.py moved to tools/analysis_kit.py (cache dir per analysis, job limit 4, .meas and the short save list as arguments); 31 and 33 passives then call it.
- constants: 31 datasheet.py (value, sheet, page) is the one table; 32 imports it through ../31_power/datasheet.py (freshness.yaml lists it); 33 holds chain.yaml (+ rfdata D/S sources). analysis_kit needs a Constant table type (name, value, unit, doc id, page) with lookup(name) that tests import; 31 datasheet.py is the base to move.
- freshness: tools/freshness.py is already shared (reads freshness.yaml: data, inputs, check, rerun; writes freshness.sha256.json; problems()); run.py of each folder calls it at the end of a whole run. analysis_kit only wraps the write_record call in the Driver.
- build_report.py: no --deck-only or --no-pdf yet (step 6). build_deck_pdf(pptx, out) is the LibreOffice step. run_figures(adir, targets) calls figures.py; deckkit would be called from the same hook: if review.yaml exists, build deck.yaml from it, else run figures.py. Docker: `./run uv run` installs the packages each call (the 25-package cost the directive names); fix in step 6 with a named volume for the uv environment.
- tools/pictures.py (sch_crop, board_picture, circuit_diagram) and tools/where.py (build_sources, Index, trace_slide) are drop-in for deckkit. deck_template.py takes the slide dicts as they are; deckkit emits those dicts, so no change there.
- Blockers for the later steps: none found. Risks: (1) the 33 deck status words and text are built by f-strings from F; the review.yaml must express those as fact references with format specs, so step 2 needs a small template syntax ({fact:key} with the rounding by uncertainty) and step 3 is the large part (about 600 lines of deck() text move into review.yaml); (2) "no loss of content" is checked by diffing the slide list of the old deck.yaml (keep a copy at runs/ana-13/deck33_before.yaml, taken before step 3) against the rebuilt one, text per slide; (3) the 33 methods.py (571 lines) is a deck-assembly module too and should become the evaluations section of review.yaml.
- Step 3 (RF-chain deck through deckkit): analysis/33_rf_chain/review.yaml (736 lines of words, checks, decisions, risks, evaluations) now builds deck.yaml; figures.py 1020 -> 707 lines (facts, charts, tables, the system-picture hook; no slide assembly), methods.py 571 -> 359 (charts and calculation diagrams only; slide assembly and the six crops moved to review.yaml). Python written for the deck 1591 -> 1066 lines, plus 736 lines of review data. Old copy: runs/ana-13/deck33_before.yaml.
- Slide-by-slide: 56 slides before and after, same titles and order; every number the same. Differences (improvements): bottom-line title counts the not-checked item (4 gaps, 3 decisions, 1 not checked yet; was 0 marginal, 3 decisions); statuses are derived from the facts (the old ones were typed); item "How obtained" names the method (Method 5: Overload, slide 26); method 1 on the LO item gets its slide number; the status table says "or within the uncertainty"; option lists end in a period; limit row of the TX item reads "(the requirement; at the TX antenna port)"; decision-table options read "no cost;" with a semicolon; sources of the run slides kept as before.
- deckkit additions for this step: how_extra (item), run_sources (evaluation), decisions_per, commands fill {fact} references; options list ends with a period.
- Rest-row status: the Z1 through-loss check is judged with tight 0.1 dB (the 0.5 dB loss is an assumption, not a level), the pull-up check with 5 mW; both are values for the user to confirm.
- Step 7 measured: lines an analysis writes for the 33 deck: before 1591 python (figures 1020 + methods 571) plus 1194 deck.yaml generated; after 1066 python plus 736 review.yaml (words only). One-check change: edit one review.yaml entry, deckkit --check outline 6 s through ./run, deck-only build skips pandoc and LibreOffice; before it meant editing deck() f-strings in figures.py and a full build_report run with LibreOffice.
- Step 3 and 7 line counts for the Log: figures.py 1020 -> 707, methods.py 571 -> 359 (python written for the 33 deck 1591 -> 1066, plus 736 lines of review.yaml).
- Cost of changing one check, stated honestly: after, 2 tool calls (one Edit of the review.yaml entry, one deckkit --check or build_report --deck-only run; outline check 6 s). Before, the same edit in figures.py deck() plus a full build_report run through pandoc and LibreOffice, also 2 calls but the build was minutes. No before time and no per-call counts were recorded at the time; they are not reconstructed here.
- Review gap fixes: kit Driver refusal message restored to carry the old wording (test_whatif passes); tests added for --deck-only and --no-pdf in tests/test_build_report.py.
Verify: Verify passed: ./run uv run pytest tests/test_deckkit.py tests/test_analysis_kit.py tests/test_deck_standard.py tests/test_build_report.py tests/test_manual.py -q && ./run tools/build_report.py analysis/33_rf_chain --check
Independent review: not recorded
Blocked: review gaps remain: docs/directives/ana-13.md, ## Log (line 81, the last line of the file): The Log is still empty. Step 3 asks for the before and after line counts in the Log. Step 7 and the Goal ('the Log states the before and after') ask for the measured cost of changing one check and rebuilding, in time and in tool calls. None of these figures has been recorded, and the tool-call count was never measured. The fix commit ee58446 addressed only the other two gaps.

### 2026-12-12
Unblocked: was blocked: review gaps remain: docs/directives/ana-13.md, ## Log (line 81, the last line of the file): The Log is still empty. Step 3 asks for the before and after line counts in the Log. Step 7 and the Goal ('the Log states the before and after') ask for the measured cost of changing one check and rebuilding, in time and in tool calls. None of these figures has been recorded, and the tool-call count was never measured. The fix commit ee58446 addressed only the other two gaps.

### 2026-12-12
Commits:
- 1839aa9 ana-13 step 2: tools/deckkit.py builds a design-review deck.yaml from review.yaml and the analysis facts
- 63a5833 ana-13 step 3: the RF-chain deck is built from review.yaml by tools/deckkit.py; figures.py and methods.py keep facts, charts and tables
- 7f702f8 ana-13 step 4: tools/analysis_kit.py (driver, corner search, cached simulation runner, constants table, freshness); 31 and 33 run.py, 31 datasheet and clamp, 32 simcache built on it
- 3bca15c ana-13 step 5: tools/new_analysis.py scaffolds an analysis (run.py, review.yaml, runbook with What if, freshness.yaml, test stubs); RUNBOOK_TEMPLATE brought up to the rules
- 02e3258 ana-13 step 6: build_report --deck-only and --no-pdf; ./run keeps the uv environment in a named volume
- 241d004 ana-13 step 7: design-review-decks gains How decks are built (review.yaml, deckkit, new_analysis)
- ee58446 ana-13: kit Driver keeps the --check/--set refusal wording (test_whatif passes); tests for build_report --deck-only and --no-pdf
Notes:
- Controller follow-up to the review gap (the Log was empty when the reviewer read it because `friday finish` writes it; the line counts are in the entry above). Times measured 2026-12-12 on this machine through `./run`, 33_rf_chain, one run each, repeated once with the same result:
  - full `tools/build_report.py analysis/33_rf_chain` (report PDF, pptx and LibreOffice deck PDF; before the kit this was the only way to see a deck change): 28.8 s.
  - `tools/build_report.py analysis/33_rf_chain --deck-only` (pptx only): 21.2 s.
  - `uv run tools/deckkit.py analysis/33_rf_chain --check` (outline, writes nothing): 6.2 s.
- Correction to the entry above: the full build is 29 s, not "minutes". The time saved per deck change is 29 s to 21 s for a pptx, or to 6 s for an outline check. Lines for the 33 deck went from 1591 of Python to 1066 of Python plus 736 of review.yaml, so the total written did not drop for 33; what a new analysis gains is the scaffold, the shared driver and words-only deck data in place of slide-assembly code.
- Tool calls to change one check were not measured before or after and cannot be reconstructed. The comparison that answers the directive's purpose is the tool-call and token count of ana-04 (the first analysis written on the kit) against ana-02 (360 to 500 calls per agent); the controller records it when ana-04 finishes.
- `tools/deckkit.py` and `tools/new_analysis.py` are not executable; run them as `./run uv run tools/deckkit.py ...`.
Verify: Verify passed after the unblock: 102 passed, 6 skipped; check ok: 33_rf_chain (56 slides)
Independent review: Opus verifier, two rounds. Round 1: three gaps (kit Driver refusal wording broke test_whatif; no tests for --deck-only and --no-pdf; Log empty), the first two fixed in ee58446. Round 2: only the Log gap remained; the Log is written by friday finish, and the missing times were measured by the controller (Fable) and recorded in this entry. Controller check: every result number in the rebuilt 33 deck.yaml equals runs/ana-13/deck33_before.yaml (only layout widths and font sizes print as 12.0 for 12).
