# par-14: Repeatable parts-availability check and report, both boards, in the Rev A layout
Status: done
Goal: parts
Node: any
Deliverable: slides
Accept: user
Verify: ./run uv run pytest tests/test_availability_report.py tests/test_availability_deck.py tests/test_manual.py -q && ./run parts/availability_report.py --offline --check && ./run tools/build_report.py analysis/14_parts_availability --check
Hardware: none

## Goal
One command, runnable any day, that checks the stock of every part on both boards against what
the build needs, and a report of the result in the Rev A layout the user agreed for the parts
decks (`docs/references/par-14-revA/`, 2026-12-01). It holds when
`./run parts/availability_report.py --refresh` followed by the report build gives a dated
snapshot, and a deck and PDF that open with the lines needing a decision, each with its follow-up,
and show what changed since the previous snapshot. (Added 2026-11-24 at the user's request;
revised 2026-12-01 to the Rev A layout: the 2026-11-25 version passed review, the user rejected it
for the layout.)

## Background
The first version (Log, 2026-11-25) built `parts/availability_report.py`, its dated snapshots,
tests and a 7-slide deck. It stays; this revision changes its statuses, adds a check across the
two boards, and rebuilds the report on par-13's template tools. In the Rev A mockup the user saw:
- "short" split in two: the 1-RX mixer (3 bought for 3 boards) was "short" only of its spares;
- a line can be fine for each board alone and short for both: the VCO (U10), 22 at JLC, needs
  5 per board type, 10 for both, and both orders draw on the same JLC stock;
- the slide look, helpers and wording of the par-13 deck (`analysis/13_parts_final/`,
  `tools/deck_template.py`).

## Steps
1. Preconditions: par-13 done (template layouts in `tools/deck_template.py`, figures in
   `analysis/13_parts_final/figures.py`, 2-RX U45 recorded as `jlc-library`). Read
   `docs/references/par-14-revA/` (README and both scripts) and render the mockup once with its
   README commands on the latest snapshot.
2. `parts/availability_report.py`, statuses and the check across boards, with its tests in
   `tests/test_availability_report.py` in the same step:
   - Status per line, worst first: `cannot-build` (stock below refs per board x boards),
     `no-spare` (covers the boards, not the spares), `low-margin` (covers the need with less than
     3 x need left; was `thin`), `unknown` (no data), `ok`; `no part` as now. `summary.json` counts
     the new statuses per board. Older snapshots are read with `short` and `thin` mapped for the
     diff.
   - `shared.csv` in each snapshot: every part (by MPN) on both boards whose route is
     `jlc-stock` or `jlc-library`, with the need of each board, the combined need, the stock
     (JLC stock plus the inventory not yet counted) and a combined status by the same rules.
   - The diff (`changes.csv`) keeps every status change and every stock move of 20 % or more,
     with a column saying whether the line is under 100 x need.
   - Tests: each status boundary, the combined need and status, the mapping of old statuses,
     the diff columns; the existing tests updated, none dropped.
3. [heavy] `analysis/14_parts_availability/` rebuilt in the Rev A layout on
   `reports/templates/CPSL@Duke_Template.pptx` (`template:` in `deck.yaml`), generated from the
   latest snapshot by `deck_gen.py` and `writeup_gen.py`, as par-13 does:
   - `actions.yaml`: one entry per line that needs a decision (board(s), refs), holding the
     plain-language text the snapshot cannot give: title, why it matters, ways to close it, where
     it closes, decision needed, and the fallback if `final_parts.csv` has none. The build fails
     when a flagged line (any status but `ok`, or `low-margin` or worse in `shared.csv`) has no
     entry, and warns on an entry whose line is no longer flagged. Seed it from the four items of
     the mockup (U29 1-RX, U45 2-RX, R19 both, U10 both) as far as the new snapshot still flags
     them.
   - `figures.py`: the stock-margin chart, the how-it-is-bought bars and the need-against-stock
     bars of the mockup; board maps by calling the par-13 figure code (`board_locator` and the
     board geometry in `analysis/13_parts_final/`), not a copy of it.
   - Deck, in the mockup's order: title; at a glance; how each line is checked; outline of the
     lines needing a decision (Boards, How it is bought, Status, Action); stock margin of every
     line; one section per flagged line or shared part (summary with board map,
     need-against-stock chart or schematic, follow-up slide); closest calls (lowest 12 stock /
     need among `ok` lines); both boards on the same JLC stock; parts bought outside JLC stock;
     changes since the previous snapshot; how to rerun; appendix of every line per board.
     New layouts go into `tools/deck_template.py` only if no par-13 layout fits; a deck without
     `template:` is unchanged.
   - `writeup.md` (the PDF): the same sections and figures in prose, plus appendices: every line
     per board with need, stock, inventory, route, status and fallback; `shared.csv`; the full
     changes list; the snapshot provenance.
   - Tests (new `tests/test_availability_deck.py`, in Verify): every flagged line has an
     outline row, a section and a follow-up slide; the committed `deck.yaml` is the generated one;
     no second person in slide text; the template deck passes the overflow check.
     Heavy because: three generators and a record file that must agree with each other and with a
     snapshot that changes every run.
4. `MANUAL.md` (the new statuses, `shared.csv`, `actions.yaml` and how to add an entry when the
   build asks for one) and `parts/README.md`. Run `./run parts/availability_report.py --refresh`
   for a new snapshot, rebuild the report, open the title, outline, one item section, one table
   and one appendix page of the built PDF deck, and record `friday result write par-14
   --metric cannot_build=<n> --metric no_spare=<n> --metric low_margin=<n> --metric shared_low=<n>
   --file parts/out/availability/<date>/summary.json`.

## Acceptance
- One command produces a dated snapshot without overwriting an earlier one, and the deck and PDF
  rebuild from it; a second snapshot gives a new report with its changes.
- Statuses read cannot build / no spare / low margin / no stock data / in stock; the check across
  both boards lists every JLC part on both boards with the combined need.
- The deck follows the Rev A mockup on the CPSL@Duke template: at a glance, how a line is checked,
  the outline of lines needing a decision, one section per flagged line with a summary, board map
  and follow-up slide, then closest calls, shared stock, bought outside JLC stock, changes, rerun,
  and the appendix of every line. No slide cap.
- Every follow-up comes from `actions.yaml`; the build fails on a flagged line without one.
- The report states the JLC database date and its lag, and the DigiKey source (live or cache).
- Design-review wording: "bought", "hand-soldered", never "you".

## Review
- Open `reports/14_parts_availability_ppt.pdf` next to the mockup
  (`reports/temp/parts_availability_ppt_revA.pdf`): the same structure and look, and whether each
  follow-up reads right against the JLC and DigiKey pages.
- Open `reports/14_parts_availability.pdf`: the same sections and the appendices.
- Open `analysis/14_parts_availability/actions.yaml`: the follow-up texts the report uses.

## Out of scope
- Buying, quoting or uploading anything (the user).
- Changing part choices: a flagged line goes back to the user through its follow-up.
- Restyling par-13's deck or the template.

## Rules
- The agent never logs in, uploads, quotes or orders on DigiKey or JLCPCB.
- Never read `.env` into output.
- Snapshots are new folders, never edits of an earlier one.
- Never commit `reports/*.pdf` or `*.pptx`.
- The layout is the user's (Rev A, 2026-12-01): a change beyond the mockup's structure and look
  goes back to the user.
- Reuse par-13's template layouts and figure code; do not copy them into `analysis/14_*`.
- Check rendered slides on a sample (title, outline, one item section, one table, one appendix
  page), not every page; the overflow check covers the rest.
- A cosmetic difference from the mockup (spacing, a wrapped line) is fixed in the same fix round
  and is not on its own a reason to block.

## Allowed commands
- `./run *`
- `friday result write par-14 *`

## Log

### 2026-11-25
Commits:
- 4113245 par-14 step 2: parts/availability_report.py, need against JLC/DigiKey/inventory stock with dated snapshots
- 0bc3796 par-14 step 4: analysis/14_parts_availability, report and deck built from the latest availability snapshot
- 0411192 par-14 step 5: tests/test_availability_report.py, need, inventory first, status boundaries, snapshot naming, diff, --check failures
- a7471cd par-14 step 6: MANUAL and parts/README for the availability report, snapshots, final_parts and inventory
- 1def7ed par-14 step 7: first availability snapshot 2026-11-25 (--refresh) and rebuilt deck
- 3c63a96 par-14: --check validates inputs only and writes no snapshot
Notes:
- step 1: preconditions met. parts/final_parts.csv (214 rows per par-13 step 2) and parts/inventory.csv (3 rows: ADL5802, YAT-3A+, QPA9501) are committed and clean; par-13 results recorded (69cdba7). No tracked files changed.
Verify: Verify passed: ./run uv run pytest tests/test_availability_report.py -q && ./run parts/availability_report.py --offline --check && ./run tools/build_report.py analysis/14_parts_availability --check && ./run uv run pytest tests/test_manual.py -q
Independent review: gaps fixed in second review: 1. parts/availability_report.py:362-394 (main), together with the Verify line in docs/directives/par-14.md:7: '--check' only adds an exit-1 condition. On good input it still writes a full dated snapshot. So every run of this directive's Verify ('./run parts/availability_report.py --offline --check') adds another snapshot folder made from cached DigiKey data only, and that folder becomes the 'latest snapshot' the report is built from and diffed against. The PDF/PPTX the user is told to open under ## Review now come from that Verify run, not from the recorded '--refresh' snapshot. The tracked, generated deck.yaml is also left modified after every Verify. (evidence: Untracked parts/out/availability/2026-11-25-2/provenance.md reads 'command: parts/availability_report.py --offline --check', 'DigiKey: cache only', 'previous snapshot: 2026-11-25'. git status shows 'M analysis/14_parts_availability/deck.yaml', whose title is now 'Parts availability 2026-11-25-2' with note 'DigiKey: cache only'. The committed version (1def7ed) says 2026-11-25 with live DigiKey. results/par-14.json records the 2026-11-25 snapshot.)

Rejected by user: 2026-12-01 revised to the Rev A layout

### 2026-12-01
Unblocked: was blocked: revised to the Rev A layout

### 2026-12-01
Commits:
- 4113245 par-14 step 2: parts/availability_report.py, need against JLC/DigiKey/inventory stock with dated snapshots
- 0bc3796 par-14 step 4: analysis/14_parts_availability, report and deck built from the latest availability snapshot
- 0411192 par-14 step 5: tests/test_availability_report.py, need, inventory first, status boundaries, snapshot naming, diff, --check failures
- a7471cd par-14 step 6: MANUAL and parts/README for the availability report, snapshots, final_parts and inventory
- 1def7ed par-14 step 7: first availability snapshot 2026-11-25 (--refresh) and rebuilt deck
- 3c63a96 par-14: --check validates inputs only and writes no snapshot
- 943a736 par-14 step 2: availability statuses (cannot-build, no-spare, low-margin), shared.csv across boards, diff with 20 % stock moves
- 2e66286 par-14 step 3: analysis/14_parts_availability in the Rev A layout on the CPSL@Duke template
- 1743afe par-14 step 4: MANUAL and parts/README for the new statuses, shared.csv and actions.yaml; snapshot 2026-12-01
- 26cdc44 par-14: no default target slides in the availability deck (deck.yaml targets: false)
Notes:
- step 1: preconditions met. tools/deck_template.py and analysis/13_parts_final/figures.py exist; parts/final_parts.csv has 2-RX U45 as jlc-library (1-RX U45 is jlc-stock).
- Mockup rendered with the README commands on the only snapshot, parts/out/availability/2026-11-25: avail_figs.py gave 169 lines (0 cannot build, 1 no spare, 3 low margin, 2 no stock data, 163 in stock); build_avail_revA.py wrote 33 slides to reports/temp/parts_availability_ppt_revA.pptx. No tracked files changed.
- For steps 2 and 3: only one snapshot exists, so the mockup diff compares it with itself (0 changes) and a second snapshot is needed to see the changes slide.
- The mockup takes its slide helpers by exec of a slice of docs/references/par-13-revA/build_revA.py, not from tools/deck_template.py; step 3 must use the real template layouts.
- The mockup still applies a 2-RX U45 override that final_parts.csv now makes unnecessary; its item texts are literal to the 2026-12-01 snapshot, to be moved into actions.yaml.
Verify: Verify passed: ./run uv run pytest tests/test_availability_report.py tests/test_availability_deck.py tests/test_manual.py -q && ./run parts/availability_report.py --offline --check && ./run tools/build_report.py analysis/14_parts_availability --check
Independent review: not recorded
Blocked: review gaps remain: commit 9457bbae52b905d53ecf653795b353f343959d01 (CLAUDE.md, parts/inventory.csv, parts/watch.csv, docs/par-03-choices.md, PLAN.md, STATUS.md): 'friday commits par-14' still lists this commit as 'untracked'. It has no 'Directive: par-14' line and touches more than plan docs. parts/inventory.csv is an input to the 2026-12-01 snapshot: it adds 3 LT6232CGN for U45, counted in jlc-library stock. The commit message says these are the user's own edits, committed at the user's request, so the content is probably benign. Under the review rule, though, it is still an untracked change inside the directive's range. Only a user acknowledgement can clear it. Rewriting history would not be appropriate. The other two untracked commits, 203be6f (par-13 plan plus its reference scripts) and fbc0e3f (the par-14 Rev A plan revision plus its mockup scripts, made before the unblock), are plan and reference material that set up the directive. They change nothing after it started.

### 2026-12-01
Unblocked: was blocked: review gaps remain: commit 9457bbae52b905d53ecf653795b353f343959d01 (CLAUDE.md, parts/inventory.csv, parts/watch.csv, docs/par-03-choices.md, PLAN.md, STATUS.md): 'friday commits par-14' still lists this commit as 'untracked'. It has no 'Directive: par-14' line and touches more than plan docs. parts/inventory.csv is an input to the 2026-12-01 snapshot: it adds 3 LT6232CGN for U45, counted in jlc-library stock. The commit message says these are the user's own edits, committed at the user's request, so the content is probably benign. Under the review rule, though, it is still an untracked change inside the directive's range. Only a user acknowledgement can clear it. Rewriting history would not be appropriate. The other two untracked commits, 203be6f (par-13 plan plus its reference scripts) and fbc0e3f (the par-14 Rev A plan revision plus its mockup scripts, made before the unblock), are plan and reference material that set up the directive. They change nothing after it started.

### 2026-12-01
Commits:
- 5a070b6 par-14: unblock
- 866054c par-14: blocked
- 26cdc44 par-14: no default target slides in the availability deck (deck.yaml targets: false)
- 1743afe par-14 step 4: MANUAL and parts/README for the new statuses, shared.csv and actions.yaml; snapshot 2026-12-01
- 2e66286 par-14 step 3: analysis/14_parts_availability in the Rev A layout on the CPSL@Duke template
- 943a736 par-14 step 2: availability statuses (cannot-build, no-spare, low-margin), shared.csv across boards, diff with 20 % stock moves
Notes:
- step 1: preconditions met. tools/deck_template.py and analysis/13_parts_final/figures.py exist; parts/final_parts.csv has 2-RX U45 as jlc-library (1-RX U45 is jlc-stock).
- Mockup rendered with the README commands on the only snapshot, parts/out/availability/2026-11-25: avail_figs.py gave 169 lines (0 cannot build, 1 no spare, 3 low margin, 2 no stock data, 163 in stock); build_avail_revA.py wrote 33 slides to reports/temp/parts_availability_ppt_revA.pptx. No tracked files changed.
- For steps 2 and 3: only one snapshot exists, so the mockup diff compares it with itself (0 changes) and a second snapshot is needed to see the changes slide.
- The mockup takes its slide helpers by exec of a slice of docs/references/par-13-revA/build_revA.py, not from tools/deck_template.py; step 3 must use the real template layouts.
- The mockup still applies a 2-RX U45 override that final_parts.csv now makes unnecessary; its item texts are literal to the 2026-12-01 snapshot, to be moved into actions.yaml.
Verify: Verify passed: ./run uv run pytest tests/test_availability_report.py tests/test_availability_deck.py tests/test_manual.py -q (71 passed) && ./run parts/availability_report.py --offline --check && ./run tools/build_report.py analysis/14_parts_availability --check
Independent review: Review: one gap, no change. friday commits lists 9457bba (CLAUDE.md, PLAN.md, STATUS.md, parts/inventory.csv, parts/watch.csv, docs/par-03-choices.md) as untracked. These are the user's own edits, committed on the user's instruction in chat on 2026-12-01 ('those are ones that I made intentionally and I'd like you to go ahead and commit them'); the inventory row (3 LT6232CGN bought 2026-11-30) is the user's record. 203be6f and fbc0e3f are plan commits that set up par-13 and par-14.

Accepted by user: 2026-12-01
