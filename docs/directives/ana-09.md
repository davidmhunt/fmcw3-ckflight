# ana-09: Coverage check, firmware requirements, design review and the first change list
Status: blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 4 brd-11 and Step 5); the user's decision
Goal: analysis
Node: any
Deliverable: slides
Accept: user
Verify: ./run tools/build_all.py --check && ./run uv run pytest tests/test_coverage.py tests/test_findings.py -q && ./run tools/build_report.py analysis/39_design_review --check
Hardware: none

## Goal
The analyses brought together for the user's decisions: which requirements the 2-RX board meets
at the worst case, every finding with its options, what the firmware must change, what only hardware
can answer, and the list of changes proposed for the first change pass. It holds when every
requirement and every board change points to the analysis that covers it, the whole set rebuilds
with one command, and the `39_design_review` deck gives the user a decision per proposed change.

## Steps
1. Coverage: `tests/test_coverage.py` checks that every requirement of `docs/requirements.md` and
   every applied or chosen row of `docs/board-changes.md` names a canonical analysis
   (`analysis/31_power` to `38_spurs`) that exists and builds, and that every superseded folder is
   out of `tools/build_all.py`'s set with a pointer in its README.
2. Register: every row of `docs/findings.md` has a status; a row that proposes a change has its
   options, the evidence for each and a recommendation; findings that two analyses see
   differently are settled or stated as open with what settles them.
3. `docs/firmware-requirements.md`: complete, ordered by what it buys, each item with the firmware
   file and line, the analysis behind it and a bench test that confirms it.
4. `docs/board-changes.md` made readable: each row cut to what, why, status and the covering
   analysis; today's full text kept unchanged as `docs/references/board-changes-2026-12-03.md`.
5. Design-review report and deck (`analysis/39_design_review`, built from the register and the
   analyses' data files, not retyped): a compliance matrix, one row per requirement, with pass,
   marginal, fail or not shown at the worst case, the cold and the hot end of the required
   ambient each stated; the temperature audit of ana-01 in one table (parts outside their range,
   commercial-grade parts, ratings not on file); the findings by severity; the proposed change
   list split into schematic changes, value changes, layout-only changes and firmware changes,
   each with its evidence, cost and what it does to the 2-RX; what only a board on the bench
   can answer, as a measurement list for the bring-up procedure (board temperatures under load
   and a hot and cold functional run among them); the open decisions.
6. `STATUS.md`, `PLAN.md` and `MANUAL.md` brought up to date; the hand-off for `layout-review` and
   the `changes` goal in the Log.

## Acceptance
- `./run tools/build_all.py --check` passes with the eight canonical analyses in the set.
- Every requirement has a row in the compliance matrix with the analysis and the number behind
  the verdict.
- Every finding in `docs/findings.md` has a status, and every proposed change appears in the deck
  with its options and a recommendation.
- No number in the deck is typed in: each is read from an analysis data file, and a test checks it.
- `docs/board-changes.md` rows each name their covering analysis, and the earlier text is kept in
  `docs/references/`.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Review
- Open `reports/39_design_review_ppt.pdf`: the compliance matrix first, then decide each item of
  the change list (accept, decline or defer). Your decisions become the `changes` goal.
- Read `docs/firmware-requirements.md`: the order of the items.
- Skim `docs/findings.md` for anything marked open.

## Out of scope
- Applying any change (the `changes` goal, planned from the user's decisions here).
- Layout findings (`layout-review`).

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the
  compliance matrix and change list are for the 2-RX alone.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.

### 2026-12-14
Commits:
- (none)
Verify: not run
Independent review: not recorded
Blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 4 brd-11 and Step 5); the user's decision
