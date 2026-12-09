# ana-13: Shared analysis kit: decks built from review data, and the helpers every analysis repeats
Status: approved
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
