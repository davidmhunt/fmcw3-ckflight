# par-21: Sourcing report by route for the 2-RX: in JLC stock, buy now through JLC global sourcing, or needs a replacement; with the purchase list
Status: done
Goal: parts
Node: any
Deliverable: slides
Accept: user
Verify: ./run uv run pytest tests/test_sourcing_routes.py tests/test_availability_report.py tests/test_availability_deck.py tests/test_final_parts.py tests/test_par13_deck.py tests/test_manual.py -q && ./run parts/availability_report.py --offline --check && ./run parts/final_parts.py --check && ./run tools/build_report.py analysis/14_parts_availability --check && ./run tools/build_report.py analysis/13_parts_final --check
Hardware: none

## Goal
The parts reports say, for every BOM line of the 2-RX as it stands after par-20, which of three
routes it takes (the 1-RX is shelved, the user 2026-12-08), and the user has one purchase list to act on. The routes follow
the user's sourcing rule of 2026-12-03 (parts can be bought through JLC global sourcing; a part is
replaced only when neither JLC nor DigiKey has it, or the design needs the change):
- **JLC stock**: JLC holds enough for the build; bought with the assembly order.
- **Global sourcing, buy now**: JLC is short or does not list it and DigiKey has stock; ordered
  through JLC global sourcing now so it is on hand for the assembly order.
- **Needs a replacement**: neither has stock for the build.
It holds when every fitted BOM line of the 2-RX is in exactly one route from a stock check made
in this directive, the purchase list gives each line to buy with quantity, source, stock and
price and leaves out what `parts/inventory.csv` says is already bought, and the availability
report (14) and the final parts report (13) show the routes and the decisions of 2026-12-03.

## Steps
1. Preconditions. Stop with `blocked` if par-20 is neither done nor awaiting review.
   Bring `parts/inventory.csv` up to date before the check (it is the only source for "already
   bought"). The source is the user's JLC parts-library export of 2026-12-08,
   `/home/david/Downloads/Parts Inventory on JLCPCB_12082026.xlsx` (amended 2026-12-08, the
   user: the most up-to-date record of every part bought to date). It covers all of the user's
   projects: take only the rows whose LCSC number or MPN matches a fitted BOM line of the 2-RX
   and whose JLCPCB, global-sourcing or consigned quantity is above zero; record each with
   its quantity, `2026-12-08` as the date and `jlc-library` as `held`. Never commit the
   spreadsheet or the rows for other projects. A matching row with all quantities zero (the
   LTC2292IUP#PBF on 2026-12-08) is not bought. Read it with a throwaway environment
   (`uv run --no-project --with openpyxl python -I ...`); add no dependency to the project.
2. Stock check, the 2-RX: the par-14 check, online (`analysis/14_parts_availability/README.md`
   gives the commands; DigiKey through the API with the keys in `.env`, never printed; JLC from
   its parts database), then `./run parts/watch.py` for the watched parts. Record the date and
   time of the check in the data files.
3. Routes: `parts/sourcing_routes.py` writes `parts/out/routes.csv`, one row per 2-RX BOM line
   (the tool takes `--project` like the others, but the 1-RX is not run): need for `board_quantity`, JLC stock,
   DigiKey stock, lifecycle and lead weeks, the route, and for a line needing a replacement the
   candidates from `parts/watch.csv`. Rules, stated in the file's header comment and tested:
   JLC stock at or above the need plus the spares is `jlc-stock`; otherwise DigiKey stock at or
   above it is `global-sourcing`; otherwise `needs-replacement`; hand-soldered parts (the SMAs)
   are `digikey-direct`; a part marked not-for-new-designs or with DigiKey stock under twice the
   need is flagged `at risk` whatever its route. Spares per line come from
   `parts/spares.csv` (new, hand-kept; seeded from the list the user agreed on 2026-12-03 in
   `docs/par-03-choices.md`), never from a default.
4. Purchase list: `parts/out/purchase_list.csv` and a table in `docs/par-03-choices.md`
   generated from it: per line the refs, boards, need, spares, quantity to buy, the route and
   source, stock, unit and extended price, what is already bought, and a `buy now` mark for the
   global-sourcing lines and for any JLC-stock line where JLC is the only source and its stock is
   under five times the need (the HMC431LP4E and the FPGA today). Totals per route.
5. Reports. `analysis/14_parts_availability` (generators `avail_data.py`, `writeup_gen.py`,
   `deck_gen.py`, `actions.yaml`): the answer first as three counts per board with the purchase
   list; one section per route; the at-risk lines; what changed since the last check; one line
   that the 1-RX is shelved (2026-12-08) and not checked. The
   earlier "consign" and "JLC stock only" wording goes. `analysis/13_parts_final`
   (`decisions.yaml` and its generators): the decisions of 2026-12-03 (2-RX ADC back to the
   LTC2292 with the AD9238 as the fallback, U39 the LP5907 again, the fallbacks now open for U21
   and U12, the sourcing rule), the 1-RX shelved on 2026-12-08 (its sections kept as the record,
   marked shelved), and a route column in its tables.
   Both runbooks updated; `MANUAL.md` gains `parts/sourcing_routes.py`.
6. Tests: `tests/test_sourcing_routes.py` (each rule on fixture rows; every fitted BOM line of
   the 2-RX has exactly one route; the purchase list equals the lines to buy less the
   inventory; no spare count without a row in `parts/spares.csv`). The existing tests of 13 and
   14 pass; those failing before this directive (`test_final_parts.py`, `test_par13_deck.py`)
   are fixed here, with the cause in the Log.

## Acceptance
- Every fitted BOM line of the 2-RX is in exactly one route, with the JLC and DigiKey stock and
  the date of the check beside it.
- The purchase list names quantity, source, stock and price per line, marks what to buy now and
  leaves out what is already bought; its totals recompute from its rows.
- Each `needs-replacement` line lists its candidates, or the report says none is needed today.
- Decks 13 and 14 open on the answer: counts per route and the purchase list; neither says
  "consign" or "JLC stock only" for the current plan.
- The 2026-12-03 decisions appear in report 13 with their reasons and the fallback for each.
- Each deck has no more than 30 slides.

## Review
- Open `reports/14_parts_availability_ppt.pdf`: the three routes for the 2-RX and the purchase
  list.
- Open `reports/13_parts_final_ppt.pdf`: the 2026-12-03 decisions.
- Read the purchase table at the bottom of `docs/par-03-choices.md`: quantities and spares are
  yours; change any in `parts/spares.csv`.

## Out of scope
- Placing any order, any login to DigiKey or JLC, any upload: the user buys.
- Any schematic change. The ordering BOM files (par-05, in the `build` goal).
- The 1-RX (shelved 2026-12-08, goal `rx1-shelved`).

## Rules
- `.env` is never read into output or committed.
- Stock numbers in a report carry the date and time of the check that produced them.

## Allowed commands
- `./run *`

## Log
- 2026-12-08: scope narrowed to the 2-RX by the user's decision to shelve the 1-RX (rx1-07 moved
  to `rx1-shelved`); "what is bought" taken from the user's JLC library export of 2026-12-08.

### 2026-12-08
Commits:
- 89629a1 par-21 step 1: parts/inventory.csv brought up to date from the JLC library export of 2026-12-08 (2-RX lines only; LTC2292 and the zero rows not bought)
- 889c708 par-21 step 2: stock check of the 2-RX, online 2026-12-08 (JLC database of the day, DigiKey live), snapshot 2026-12-08 and watch.csv
- 25acbe0 par-21 step 3: parts/sourcing_routes.py writes parts/out/routes.csv (route per 2-RX line: jlc-stock, global-sourcing, needs-replacement, digikey-direct; at-risk flag), parts/spares.csv seeded from the 2026-12-03 list, tests, MANUAL entry
- b40d291 par-21 step 4: purchase list parts/out/purchase_list.csv and its generated table in docs/par-03-choices.md (buy-now marks, totals per route), tests, MANUAL entry
- 3bc0916 par-21 step 5: reports 13 and 14 by route (answer first, counts per route, purchase list, decisions of 2026-12-03 with fallbacks, 1-RX shelved), 13 deck condensed to 24 slides, runbooks; fixes test_final_parts and test_par13_deck
- 4ddd67f par-21 review fixes: DigiKey asked for every line (not listed / not asked, never none), R19 row not fitted so only the FPGA needs a replacement, deck 13 mixer reason, 10 new at-risk follow-ups, tests
Notes:
2026-12-08: Dispatched from thinkpadP15v3 to thinkpadP15v3
- Cause of the earlier test_final_parts.py failure (step 6): test_other_decks_carry_no_template_key listed the decks without the template key but the decks 16_adc_2rx, 20_adc_2rx_apply and 22_runbooks had moved to the template; the list lacked 16, 20 and 22. The list was corrected, the check kept.
- Cause of the earlier test_par13_deck.py failures (step 6): rx1-05 was still listed there as awaiting review although it is done, and analysis/13_parts_final/deck.yaml was stale against its generator (the committed deck was not the generated one). The per-item schematic, analysis and follow-up slide checks were rewritten for the condensed 24-slide deck of step 5 (3bc0916); the committed deck.yaml is regenerated and compared to the generator again.
- Review fixes (2026-12-08): DigiKey is now asked for every line, not only the thin ones (sourcing_routes.py no longer gates the live lookup); a part DigiKey does not list reads "not listed", a line with no part number to ask for reads "not asked", a 0 is a listed part with no stock. 12 lines are at risk. The 2-RX row R19 of final_parts.csv (old reference of C308) is marked not fitted, so the answer is to replace 1 (the FPGA). The deck 13 mixer reason now says 3 held, 2 more through global sourcing.
Verify: Verify passed: ./run uv run pytest tests/test_sourcing_routes.py tests/test_availability_report.py tests/test_availability_deck.py tests/test_final_parts.py tests/test_par13_deck.py tests/test_manual.py -q && ./run parts/availability_report.py --offline --check && ./run parts/final_parts.py --check && ./run tools/build_report.py analysis/14_parts_availability --check && ./run tools/build_report.py analysis/13_parts_final --check
Independent review: not recorded
Blocked: review gaps remain: docs/directives/par-21.md ## Log (lines 101-103): Step 6 says the earlier test_final_parts.py and test_par13_deck.py failures are fixed 'with the cause in the Log'. The Log still has only the 2026-12-08 scope entry. No cause is written there for either test. This was earlier gap 4 and is still open.; analysis/13_parts_final/decisions.yaml:363 (route_note of item 4, rendered by route_data.py:89-93 into report 13): The review fix marked the R19 row not fitted (parts/final_parts.csv), so R19 is no longer a route line. Report 13 item 4 still says the opposite: 'Its record row still reads as a line that needs a replacement until the row is marked not fitted (report 14, follow-up 2).' This contradicts the fix and the deck's own count of 1 to replace.; analysis/13_parts_final/route_data.py:85: Report 13 still prints 'DigiKey no answer' for lines DigiKey was asked about but does not list, for example Y2 X1G0054210307 and L5-L7 APS0650M330A. routes.csv has a dk_checked time and the note 'not listed at DigiKey' for both. Report 14 now says 'not listed' / 'not asked', but this report-13 path was not updated, so report 13 says DigiKey gave no answer when it did.

### 2026-12-08
Unblocked: was blocked: review gaps remain: docs/directives/par-21.md ## Log (lines 101-103): Step 6 says the earlier test_final_parts.py and test_par13_deck.py failures are fixed 'with the cause in the Log'. The Log still has only the 2026-12-08 scope entry. No cause is written there for either test. This was earlier gap 4 and is still open.; analysis/13_parts_final/decisions.yaml:363 (route_note of item 4, rendered by route_data.py:89-93 into report 13): The review fix marked the R19 row not fitted (parts/final_parts.csv), so R19 is no longer a route line. Report 13 item 4 still says the opposite: 'Its record row still reads as a line that needs a replacement until the row is marked not fitted (report 14, follow-up 2).' This contradicts the fix and the deck's own count of 1 to replace.; analysis/13_parts_final/route_data.py:85: Report 13 still prints 'DigiKey no answer' for lines DigiKey was asked about but does not list, for example Y2 X1G0054210307 and L5-L7 APS0650M330A. routes.csv has a dk_checked time and the note 'not listed at DigiKey' for both. Report 14 now says 'not listed' / 'not asked', but this report-13 path was not updated, so report 13 says DigiKey gave no answer when it did.

### 2026-12-08
Commits:
- 89629a1 par-21 step 1: parts/inventory.csv brought up to date from the JLC library export of 2026-12-08 (2-RX lines only; LTC2292 and the zero rows not bought)
- 889c708 par-21 step 2: stock check of the 2-RX, online 2026-12-08 (JLC database of the day, DigiKey live), snapshot 2026-12-08 and watch.csv
- 25acbe0 par-21 step 3: parts/sourcing_routes.py writes parts/out/routes.csv (route per 2-RX line: jlc-stock, global-sourcing, needs-replacement, digikey-direct; at-risk flag), parts/spares.csv seeded from the 2026-12-03 list, tests, MANUAL entry
- b40d291 par-21 step 4: purchase list parts/out/purchase_list.csv and its generated table in docs/par-03-choices.md (buy-now marks, totals per route), tests, MANUAL entry
- 3bc0916 par-21 step 5: reports 13 and 14 by route (answer first, counts per route, purchase list, decisions of 2026-12-03 with fallbacks, 1-RX shelved), 13 deck condensed to 24 slides, runbooks; fixes test_final_parts and test_par13_deck
- 4ddd67f par-21 review fixes: DigiKey asked for every line (not listed / not asked, never none), R19 row not fitted so only the FPGA needs a replacement, deck 13 mixer reason, 10 new at-risk follow-ups, tests
- cb0c292 par-21 review gaps: report 13 item 4 R19 note says the row is not fitted; DigiKey 'not listed'/'not asked' instead of 'no answer'
Notes:
2026-12-08: Dispatched from thinkpadP15v3 to thinkpadP15v3
- Cause of the earlier test_final_parts.py failure (step 6): test_other_decks_carry_no_template_key listed the decks without the template key, but the decks 16_adc_2rx, 20_adc_2rx_apply and 22_runbooks had moved to the template; the list lacked 16, 20 and 22. The list was corrected and the check kept.
- Cause of the earlier test_par13_deck.py failures (step 6): rx1-05 was still listed there as awaiting review although it is done, and analysis/13_parts_final/deck.yaml was stale against its generator. The per-item slide checks were rewritten for the condensed 24-slide deck (3bc0916) and deck.yaml is regenerated and compared to the generator again.
- Review fix: report 13 item 4 (Y2) route_note no longer says R19 still reads as a line needing a replacement; it says the R19 row of parts/final_parts.csv is marked not fitted, so R19 is not a route line.
- Review fix: report 13 route text (analysis/13_parts_final/route_data.py) prints "DigiKey not listed" when DigiKey was asked (dk_checked set) and lists no such part, and "not asked" when there was no check, never "no answer", as report 14 does.
- Check after the fixes: the Verify command passes (153 tests; both --check builds ok, deck 13 24 slides, deck 14 29 slides).
Verify: not run
Independent review: not recorded

### 2026-12-08
Commits:
- 89629a1 par-21 step 1: parts/inventory.csv brought up to date from the JLC library export of 2026-12-08 (2-RX lines only; LTC2292 and the zero rows not bought)
- 889c708 par-21 step 2: stock check of the 2-RX, online 2026-12-08 (JLC database of the day, DigiKey live), snapshot 2026-12-08 and watch.csv
- 25acbe0 par-21 step 3: parts/sourcing_routes.py writes parts/out/routes.csv (route per 2-RX line: jlc-stock, global-sourcing, needs-replacement, digikey-direct; at-risk flag), parts/spares.csv seeded from the 2026-12-03 list, tests, MANUAL entry
- b40d291 par-21 step 4: purchase list parts/out/purchase_list.csv and its generated table in docs/par-03-choices.md (buy-now marks, totals per route), tests, MANUAL entry
- 3bc0916 par-21 step 5: reports 13 and 14 by route (answer first, counts per route, purchase list, decisions of 2026-12-03 with fallbacks, 1-RX shelved), 13 deck condensed to 24 slides, runbooks; fixes test_final_parts and test_par13_deck
- 4ddd67f par-21 review fixes: DigiKey asked for every line (not listed / not asked, never none), R19 row not fitted so only the FPGA needs a replacement, deck 13 mixer reason, 10 new at-risk follow-ups, tests
- cb0c292 par-21 review gaps: report 13 item 4 R19 note says the row is not fitted; DigiKey 'not listed'/'not asked' instead of 'no answer'
Notes:
2026-12-08: Dispatched from thinkpadP15v3 to thinkpadP15v3
- Cause of the earlier test_final_parts.py failure (step 6): test_other_decks_carry_no_template_key listed the decks without the template key, but the decks 16_adc_2rx, 20_adc_2rx_apply and 22_runbooks had moved to the template; the list lacked 16, 20 and 22. The list was corrected and the check kept.
- Cause of the earlier test_par13_deck.py failures (step 6): rx1-05 was still listed there as awaiting review although it is done, and analysis/13_parts_final/deck.yaml was stale against its generator. The per-item slide checks were rewritten for the condensed 24-slide deck (3bc0916) and deck.yaml is regenerated and compared to the generator again.
- Review fix: report 13 item 4 (Y2) route_note no longer says R19 still reads as a line needing a replacement; it says the R19 row of parts/final_parts.csv is marked not fitted, so R19 is not a route line.
- Review fix: report 13 route text (analysis/13_parts_final/route_data.py) prints "DigiKey not listed" when DigiKey was asked (dk_checked set) and lists no such part, and "not asked" when there was no check, never "no answer", as report 14 does.
- Check after the fixes: the Verify command passes (153 tests; both --check builds ok, deck 13 24 slides, deck 14 29 slides).
Verify: Verify passed: ./run uv run pytest tests/test_sourcing_routes.py tests/test_availability_report.py tests/test_availability_deck.py tests/test_final_parts.py tests/test_par13_deck.py tests/test_manual.py -q && ./run parts/availability_report.py --offline --check && ./run parts/final_parts.py --check && ./run tools/build_report.py analysis/14_parts_availability --check && ./run tools/build_report.py analysis/13_parts_final --check
Independent review: no gaps

Accepted by user: 2026-12-14
