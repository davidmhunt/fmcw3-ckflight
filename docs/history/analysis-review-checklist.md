# Review checklist for an analysis directive

Used by the directive's independent reviewer (the user, 2026-12-09: one review, not two; it
replaces the separate rerun trial and deck reading of `docs/analysis-audit-2026-12-08.md`). One
outside engineering review of the subsystem is added by the orchestrating session. A "no" is a gap
the directive fixes before it is done.

## 0. Survey (check this first)
Rule: "Survey first, then deep dives" in `docs/goals/analysis.md` (audit of 2026-12-12).
- `./run --native python3 tools/coverage.py analysis/NN_name --check` passes and `--missing` lists nothing: every part, rail and
  net of the subject (selected from the netlist, never typed) is in one row or excluded with a reason. Read the selectors: is
  the subject the whole subsystem, or only its named paths?
- Every core circuit (each regulator and converter with its filter, each amplifier stage with its bias, each filter and
  matching network) is `simulated`, or `behavioural` with the sheet figures it is fitted to; `datasheet` and `calculated` rows
  are not core circuits, and `not evaluated` rows name their reason and finding.
- Every flagged row (`--show --flagged`) leads to a deep dive (an evaluation) or a finding; no deep dive (evaluation of
  `review.yaml`) without a survey row behind it; a seeded finding is a row to confirm, not the agenda.
- The survey is the first section of the writeup and of the deck after the purpose, with the counts by method and status.

## 1. Engineering
- Before the first review round, reproduce the worst case of two headlines by hand from the corner table alone.
- One corner table holds every worst-case factor: each varied parameter, its range and source, every placeholder input with
  its range (an open target, an assumed isolation, a figure from another analysis), and the combination that forms each worst
  case; a test compares it with the factors in code. Each headline says how much of its spread is inherited.
- The worst case is searched on the effect judged, in the unit of its limit, not on an intermediate quantity.
- Tests come from the physics: a headline is recomputed in the test from netlist values and datasheet constants written in the
  test, without calling the model's functions.
- A comparison with a reference that is not a limit uses the reference words (Above, At, Below reference floor; against a
  minimum-type reference Below, At, Above reference minimum, the wrong side first), never Gap or Meets.
- Recompute two or three headline numbers by hand from netlist values and datasheet constants.
- The worst corner is searched (every sign combination) or its direction is proved in a test; a
  tolerance that is defined is applied; no corner is unphysical (zero capacitance, a temperature
  above the rating).
- Three cases per check: typical; worst over tolerance, supply and ambient; worst with local
  temperature (clamped at the rating).
- Each limit has its type (absolute maximum, recommended, test figure) and its sheet and page.
- Every supply and input of the subsystem's parts is checked against the recommended range.
- A headline is inside its model's validity and has an anchor outside the model.
- What cannot be shown is a finding that names what settles it.
- At least one test per headline uses a second method; no test pins a conclusion.

## 2. Rerun and modify (do it, time it)
- From the runbook alone: `run.py` cold (about 15 minutes or less), then the report build.
- One evaluation alone, shown as a table.
- One what-if from the runbook's examples and one of your own with `--set`: under about a
  minute, no tracked file changed, the changed results printed beside the committed ones.
- Change a limit or an input and rebuild: every title, pill and sentence follows (no typed
  number or status); a stale data file stops the build.
- One simulated circuit run in batch with the runbook's command; the GUI command is given.
- One slide number traced to its source in one step: `./run python3 tools/where.py analysis/NN_name "24.4 dBm"`
  (or `--slide N`, `--fact NAME`); hits from the deckkit index say `exact`, value matches say `guess`.

## 3. Deck (read every slide as an audience member)
- The order of `docs/design-review-decks.md` (methods first, named method tags).
- Purpose lists the evaluations; the system picture and the corners slide are there.
- Each Methods group: what was done with part roles, the model and where it comes from,
  results, how to run.
- Each decision can be answered: options with cost and consequence, a gate, the evidence slide.
- Each item slide: result (three cases), limit with its type, margin against uncertainty, how
  obtained; a proposed fix shows what is left.
- The same quantity is the same number everywhere; slide references point to the right slide.
- No ids in the body, parts named with their role, only the six status words.
- No clipped or overlapping text, no unreadable figure, no mostly empty slide.
