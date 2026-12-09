# par-22: 2-RX parts decks: deck 13 as the one review of changes to the existing board, deck 14 as availability and buying, the FPGA purchase recorded
Status: approved
Goal: parts
Node: any
Deliverable: slides
Accept: user
Verify: ./run uv run pytest tests/test_sourcing_routes.py tests/test_availability_report.py tests/test_availability_deck.py tests/test_final_parts.py tests/test_par13_deck.py tests/test_manual.py -q && ./run parts/availability_report.py --offline --check && ./run parts/final_parts.py --check && ./run tools/build_report.py analysis/14_parts_availability --check && ./run tools/build_report.py analysis/13_parts_final --check
Hardware: none

## Goal
The user reviews the 2-RX parts work from two decks and nothing else (the user, 2026-12-08: the
1-RX is shelved, and 19_schematic_changes is a history of edits, not the net result). Deck 13
shows every change to the existing (upstream) 2-RX board that is decided today, one per slide,
with upstream, now, why, the fallback and how it is sourced; deck 14 shows where every 2-RX line
comes from and what to buy. It holds when neither deck has a 1-RX section outside one backup
slide, deck 13's list of changes equals a diff of the upstream schematic against `kicad/` made by
the build, and the records show the FPGA (U30) as bought.

## Steps
1. Records. The user bought the XC7A100T-1FTG256I (U30) on 2026-12-08 after finding 59 in stock
   through JLC (par-21's check saw JLC 0 and DigiKey 0). If a JLC library export newer than
   `Parts Inventory on JLCPCB_12082026.xlsx` is in `/home/david/Downloads/`, refresh
   `parts/inventory.csv` from it by par-21 step 1's rules; otherwise add the U30 row with
   `held: user-reported`, 2026-12-08 and quantity 4 (the user: 4 bought; the need is 3, so one
   spare). Never commit a spreadsheet or rows of other
   projects.
2. Global-sourcing stock. JLC global sourcing lists distributors that `parts/sourcing_routes.py`
   does not query. Add `parts/global_stock.csv` (hand-kept: date, MPN, stock, where seen, who),
   read by `sourcing_routes.py` as a third stock source between JLC stock and DigiKey, with the
   U30 row of step 1 (59, JLC global sourcing, the user, 2026-12-08). The route rules and their
   header comment say how a hand-kept row is used and that it carries its date; a row older than
   the stock check is shown with its age. Tests for the new source. `MANUAL.md` names the file.
3. Net changes. A generator (`analysis/13_parts_final`, e.g. `net_changes.py`) lists every
   difference between the upstream 2-RX schematic (the upstream commit the fork started from, as
   `docs/surveys/upstream-survey.md` names it) and `kicad/` today: per refdes the part, value,
   footprint and fields that differ, and parts added or removed, read headless through
   `kicad-cli`. Field-only changes (MPN, DigiKey and LCSC fields from par-04) are one summary
   row, not one slide each. Each change is matched to its decision in `decisions.yaml`; a change
   with no decision, or a decision with no change, fails the build.
4. Deck and report 13, 2-RX only: "Changes to the existing 2-RX board", built to
   `docs/design-review-decks.md` (the user, 2026-12-08: every deck works as a design review;
   `standard: design-review` and `reference: true` in deck.yaml: one slide per change or
   decision is kept; `tests/test_deck_standard.py` passes). Purpose and
   decisions needed; the bottom line (every change in one table with its status and route); one
   slide per change, tagged "Change N", with an assertion title, a left table (upstream, now,
   why, fallback, how it is sourced, status) and the board image with the part highlighted on the
   right, changes with a decision or a risk first; the decisions of 2026-12-03 with their
   fallbacks; risks and actions; Backup (design targets, the full parts table, how to reproduce). The 1-RX is one backup slide (shelved
   2026-12-08, where its record is). A closing slide says that the design changes the analyses
   find (ana-09's change list) are added to this deck, so it stays the one review of changes.
   At most 30 slides. `analysis/19_schematic_changes/README.md` says deck 13 replaces it for
   review; the folder stays as the history.
5. Deck and report 14, 2-RX only: "Where every 2-RX part comes from", to the same standard.
   Purpose and decisions needed (what to buy now, which risks to accept); the bottom line (counts
   per route, the purchase total); the purchase list; one slide per follow-up line, as today (a
   reference deck, `reference: true`: the user keeps a slide per part to remind themselves),
   ordered by importance: decisions and real supply risks first (needs a replacement, single
   source with thin stock), then the lines flagged only for a missing second source; what changed since the last check (U30
   bought); risks and actions; Backup (per-route tables, stock against need, how to reproduce,
   the 1-RX line). Stock on main slides carries the day of the check; the time only in Backup.
6. Tests: deck 13's change list equals the net diff of step 3; neither deck mentions the 1-RX
   outside its backup slide; no identifier in titles or body text (as
   `tests/test_requirements_deck.py` checks); U30 is held and not on the purchase list; the
   global-sourcing rows are read with their date. The runbooks of 13 and 14 are updated.

## Acceptance
- Deck 13 has one slide per change to the 2-RX board against upstream, each tagged "Change N",
  and its change list is the one the build diffs from the two schematics.
- Every change in deck 13 shows upstream, now, why, the fallback and its sourcing route.
- Deck 14 opens on the counts per route and the purchase list; U30 is held and not on the list.
- Neither deck carries the 1-RX outside one backup slide.
- Both decks set `standard: design-review` and `reference: true` and pass
  `tests/test_deck_standard.py`; every change (13) and every follow-up line (14) keeps its slide,
  ordered by importance.
- `parts/global_stock.csv` rows carry their date, and the route check reads them.

## Review
- Open `reports/13_parts_final_ppt.pdf`: one slide per change to the existing 2-RX board, with
  the fallback and the route.
- Open `reports/14_parts_availability_ppt.pdf`: the counts per route, the purchase list, the
  at-risk lines.
- Read `parts/global_stock.csv` and the U30 row of `parts/inventory.csv`.

## Out of scope
- Any schematic or board change; any order, login or upload (the user buys).
- The design changes from the analyses (ana-09 adds them to deck 13).
- The 1-RX beyond its backup slide.

## Rules
- `.env` is never read into output or committed.
- Stock numbers in a report carry the date and time of the check that produced them.
- Before rebuilding a deck the user may have edited by hand (`reports/13_parts_final.pptx`,
  `reports/14_parts_availability.pptx` newer than its build), copy it to `reports/temp/` and
  name it in the Log.

## Allowed commands
- `./run *`

## Log
- 2026-12-08: steps 4 and 5 and Acceptance follow `docs/design-review-decks.md` (the user's
  feedback on decks 13, 14, 17, 18 and 30); the standard and its test are copied in with this
  amendment, identical to friday/analysis 2b4f8eb.
- 2026-12-08: the user bought 4 FPGAs (step 1); the title-slide subtitle is only "Prepared by:
  David Hunt" (the user, on deck 13), added to the standard and its test.
- 2026-12-08: decks 13 and 14 stay reference decks with a slide per part or decision (the user);
  the aggregation in step 5 is dropped.
