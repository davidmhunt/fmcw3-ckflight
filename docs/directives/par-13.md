# par-13: Final parts report and deck for both boards: one section per decision, the record of every parts choice
Status: done
Goal: parts
Node: any
Deliverable: slides
Accept: user
Verify: ./run uv run pytest tests/test_final_parts.py -q && ./run parts/final_parts.py --check && ./run tools/build_report.py analysis/13_parts_final --check && ./run tools/build_all.py --check
Hardware: none

## Goal
One deck and one PDF report that are the record of every parts decision on both boards, easy to
skim in a design review: for each decision, what changed, why, where the part is on the board and
in the schematic, the options and analysis behind it, how it is bought, and every follow-up still
open, each on its own slide so it can be worked from directly. With the availability report
(par-14) they replace the earlier parts reports, which move to `reports/archive/`. It holds when
`reports/13_parts_final_ppt.pdf` and `reports/13_parts_final.pdf` build from the committed records
in the Rev A layout the user agreed (`docs/references/par-13-revA/`), and every decision, changed
part and follow-up in the records appears in both. (Added 2026-11-24 at the user's request:
condense the par-03, par-07, par-09, par-11 and rx1-02 decks into one. Revised 2026-11-30 at the
user's request: the 2026-11-25 deck had too many words per slide and no diagrams; the user and
the agent built the Rev A mockup slide by slide on the CPSL@Duke template, one section per
decision with no slide cap, and the user asked for it to become par-13 and for the PDF to follow
it.)

## Steps
1. Preconditions and inputs. Stop with `blocked` if par-03 is not accepted. Read the records:
   the par-03 accept note, `docs/par-03-choices.md`, `parts/decisions.csv`,
   `parts/rx1_changes.csv`, `parts/choices.json`, `docs/board-changes.md`, `parts/inventory.csv`,
   the par-14 snapshot under `parts/out/availability/`, and the Logs of par-07, par-09, par-11,
   rx1-02, par-14 and rx1-05. A directive still awaiting review (rx1-05 today) goes in with its
   status, and its open choices go in as follow-ups. Read the agreed layout:
   `docs/references/par-13-revA/` (`README.md`, `build_revA.py`, `revA_figs.py`) and the template
   `reports/templates/CPSL@Duke_Template.pptx`; render the mockup once with the README commands
   to see it. Its structure, wording style and figures are the target; its literal text and
   numbers are a starting point only, each re-checked against the records.
2. Records (built 2026-11-25 in commits 6e35ecb, 896add6, 6631d06): keep `parts/final_parts.csv`,
   `parts/inventory.csv` and `parts/final_parts.py --check`, and bring them up to date with the
   records: the 2-RX U45 route is `jlc-library` with its inventory row (LT6232CGN#PBF x 3,
   2026-11-30), and any other row the records changed since.
3. `analysis/13_parts_final/decisions.yaml`, the decision register the deck and the report are
   built from: the numbered items in the mockup's outline order (1 FPGA to 18 FB4), each with its
   title, one-line reason, boards, board change and buying route (per board where they differ),
   refs per board, summary rows, figures, slide bullets, sources, and its follow-ups (issue, why
   it matters, what is known, ways to close it, where it closes, decision needed). Every number
   names its source (manifest id and page, a record file, or an analysis folder).
   `parts/final_parts.py --check` also fails when a changed row of `parts/final_parts.csv` is in
   no item or in two, or an item names a ref that has no row.
4. Template decks in `tools/deck_template.py` and `tools/build_report.py`: an optional `template:`
   key in `deck.yaml` (a path) builds on that file's title slide and its "Body slide Type 1"
   layout, drops the template's sample slides and the theme's shape shadows. Layouts the Rev A
   mockup uses: `outline` (numbered rows with Boards, Board change and How it is bought chips),
   `summary` (labelled rows with a figure and caption), `figure` (with a caption or bullets),
   `figure_pair`, `figure_bullets`, `table` (split across slides when long, cell colours by rule),
   `followup` (the "Open follow-up" tag and its labelled fields). A deck without the key builds as
   today. The `--check` overflow estimate covers the new layouts (a title on one line, text inside
   its box). Update `MANUAL.md` and the report tests.
5. [heavy] Figures in `analysis/13_parts_final/figures.py`, ported from `revA_figs.py`: board maps
   (whole board and close-up, on `kicad/` and on `kicad-1rx/` where the 1-RX differs), close-ups
   with part previews drawn from datasheet dimensions (U12, L5-L7, U21), schematic crops (headless
   `kicad-cli sch export pdf`, symbol boxes from the sheet files, rotated and multi-unit symbols,
   hierarchical sheet instances), options matrices and charts. Data comes from the records
   (`parts/final_parts.csv`, `decisions.yaml`, the analysis `build/` CSVs of par-03, par-07,
   par-11, rx1-02 and rx1-05, the par-14 snapshot, the target set); figures reused from another
   analysis are read from its `build/` folder after `tools/build_all.py` builds it. Dense tables
   from other analyses are drawn as slide tables, not pasted as images. Heavy because: the board
   and schematic geometry has to stay right as the boards change, and pcbnew is only on the
   native path, so the build has to work through `./run tools/build_report.py`.
6. The deck: title; design targets in plain words (label, value, parameter name); the three-page
   outline (same on both boards; differs by board; other changes and the follow-up table, which
   names each follow-up's item and where it closes); then items 1-18 in order, each with a
   summary slide and board map, its schematic, its options and analysis slides, and one follow-up
   slide per open follow-up at the end of its section. No slide cap. Design-review wording:
   "bought", "hand-soldered", never "you"; plain and short.
7. The report `writeup.md`: the same items in the same order with the same figures, with the full
   reasoning where the deck abbreviates, then appendices: `parts/final_parts.csv` per board, the
   2-RX JLC sourcing order, the DigiKey hand-solder order, the inventory, a dated list of every
   decision, and every follow-up.
8. Archive (step 6 of 2026-11-25, commit 9d0cc63) stays: 00, 01, 02, 03, 11 and 12 build into
   `reports/archive/`. 14 (availability) and 15 (rx1-05, awaiting review) stay current.
   `reports/README.md` names 13 as the record of the parts decisions.
9. `tests/test_final_parts.py`, extended: every changed row of `parts/final_parts.csv` is in
   exactly one item; every follow-up has a slide in its item's section and a row in the outline
   table; every item has a summary, a schematic (or a stated reason why none) and an options or
   analysis slide; every source names a manifest id with a page or a file in the repo; the
   template deck builds and passes the overflow check; a deck without `template:` is unchanged.

## Acceptance
- The deck follows the Rev A layout on the CPSL@Duke template: title, design targets in plain
  words, the three-page outline, then items 1-18 in outline order, each with a summary slide and
  board map, its schematic (or the reason there is none), its options or analysis slides, and one
  slide per open follow-up at the end of its section.
- Every substitution in the par-03 accept note, the rx1-02 and par-09 decisions and
  `docs/board-changes.md`, and every changed row of `parts/final_parts.csv`, is in exactly one
  item with its reason, evidence (manifest id and page) and fallback (or the follow-up that sends
  a missing one to the user).
- Every follow-up in the records is in the outline table and has its own slide with the issue,
  what is known, where it closes and the decision needed.
- Every number on a slide or in the report names its source; dense tables are slide tables, not
  images.
- The PDF report covers the same items with the same figures plus the appendices of step 7.
- Directives awaiting review are marked as such where their content appears.
- The earlier parts reports build into `reports/archive/`; 13 and 14 are the current parts
  reports.

## Review
- Open `reports/13_parts_final_ppt.pdf` next to the mockup (`reports/temp/parts_final_ppt_revA.pdf`,
  or render it from `docs/references/par-13-revA/`): the same structure and look, and every
  decision you made reads correctly.
- Open `reports/13_parts_final.pdf`: the same items with the full reasoning and the appendices.
- Open `parts/final_parts.csv`, `parts/inventory.csv` and
  `analysis/13_parts_final/decisions.yaml`: the records both are built from.

## Out of scope
- Schematic or board edits (par-04, par-12, rx1-03).
- New part decisions, and closing any follow-up: anything missing or open goes back to the user.
- Live stock checks (par-14).
- The template for other decks.

## Rules
- Never write `kicad/` or `kicad-1rx/`; read them headless only.
- Every number in the report comes from a file on record (manifest id and page, or an analysis
  folder); nothing from memory.
- Never commit `reports/*.pdf` or `*.pptx`, in `reports/archive/` too.
- The layout is the user's (Rev A, 2026-11-30): a change beyond the mockup's structure and look
  goes back to the user.

## Allowed commands
- `./run *`

## Log

### 2026-11-25
Commits:
- 6e35ecb par-13 step 2: parts/final_parts.csv, the one parts record for both boards (214 rows: 2rx and 1rx)
- 896add6 par-13 step 3: parts/inventory.csv, the parts bought into the JLC library (ADL5802 x3, YAT-3A+ x10, QPA9501 x8)
- 6631d06 par-13 step 4: parts/final_parts.py --check, the final parts record checks and report tables
- 0c5a354 par-13 step 5: analysis/13_parts_final report and deck from parts/final_parts.csv
- 9d0cc63 par-13 step 6: archive: true in deck.yaml sends old analyses to reports/archive/
- 5a9b2b2 par-13 step 7: tests/test_final_parts.py, the --check failures, the real record and archive routing
- e70b8a1 par-13: page evidence for U14 and FB4, applied/decided status, inventory dates, fallbacks to the user
Notes:
- Step 1 (preconditions), 2026-11-25. Read-only; nothing under kicad/ or kicad-1rx/ touched, nothing committed.
- par-03 is accepted: Status done, "Accepted by user: 2026-11-24 Choices per docs/par-03-choices.md". Precondition met, not blocked.
- par-09 is accepted (2026-11-24, routes per docs/par-03-choices.md); rx1-02 is accepted (2026-11-25, 1-RX choices per rx1- key). Neither awaits review, so no choice goes in as `pending review` and the title slide needs no pending-review line today. par-07 (U14 QPA9501TR13, accepted 2026-11-21) and par-11 (Accept auto, aps0650_ok = 1; its Log shows a blocked/unblocked review cycle that was fixed) are done. If a later directive reopens one, status in final_parts.csv is `pending review`.
- Records read: docs/par-03-choices.md (all keys incl. per-board tgrade, balun, opamp; atten U12 YAT-3A+, FB4 B with fallback A, ldo TPS7A4901DGNR with fallback, CON2 PJ-102AH, J2 C68234, LEDs KT-0603R, mixer U29 ADL5802 both, library A), parts/decisions.csv (53 refs, columns ref,MPN,Manufacturer,LCSC,DigiKey PN,Tolerance,Voltage,Dielectric,DNP,status,datasheet_id,page,reason; some rows still say for-user or user-choice and predate the accepted choices), parts/rx1_changes.csv (87 rows rx1-001.., kinds swap/net/value/new/dnp, board_row links to docs/board-changes.md), docs/board-changes.md (Part changes table with Board column; several rows still read "proposed" although the par-03 note decided them; the line "get a row here once the user decides them" is not yet done for the par-03 choices).
- Gaps for step 2 (final_parts.csv) to resolve from the records, not from memory: decisions.csv rows U3, U8, U12, U21, U30, U26-U28 carry old status/for-user text and must be overridden by the par-03 accept note; board-changes.md status for U30, FB4, U45, U26-U28, U21, SMA, U12, L5-L7, D1-D7, CON2/J2 is stale ("proposed") against the accept note and the par-03-choices table.
- Inventory facts for step 3: ADL5802ACPZ-R7 x3 C657785 2026-11-22 (1-RX U29); YAT-3A+ x10 C5205332 2026-11-24; QPA9501TR13 x8 C2911573 2026-11-24 (docs/par-03-choices.md).
- Open items to carry into the report: U21 fit (par-12 step 5), FB4 in sim-01, LT6232CGN pre-order/restock, rx1-05 simulation, TX 0.7 to 1.7 dB short of 25 dBm, 10 uF X5R derating on 12 V.
Verify: Verify passed: ./run uv run pytest tests/test_final_parts.py -q && ./run parts/final_parts.py --check && ./run tools/build_report.py analysis/13_parts_final --check && ./run tools/build_all.py --check
Independent review: gaps fixed in second review: 1. parts/final_parts.csv, U14 rows (2rx and 1rx) and FB4 rows (2rx and 1rx); report entries in analysis/13_parts_final (entries_rf and entries_power): Acceptance needs evidence given as manifest id and page for every substitution. The PA swap (TQP5525 to QPA9501TR13) and the FB4 bead swap list manifest ids with no page anywhere. The step-4 check only tests that the ids exist, so this was not caught. (evidence: U14 evidence = 'qorvo-qpa9501-datasheet; qorvo-qpa9501-sparams; qorvo-tqp5525-datasheet'. FB4 evidence = 'murata-blm18pg181sn1d-datasheet; murata-blm18kg221sn1d-model'. The built facts.json renders these as '**Evidence (manifest id, page):** 'qorvo-qpa9501-datasheet'; ...' with no page. CON2, U8 (2rx), U12 and U30 also have ids without pages, but each has at least one paged id.) 2. parts/final_parts.csv, status/applied_by columns (131 rows: 66 for 2rx, 65 for 1rx, all change none) and analysis/13_parts_final/writeup.md:32-33 with the counts tables built by figures.py: These rows say status 'applied' with an empty 'applied_by'. The report defines 'applied' as 'written into the board'. None of these parts has an MPN, LCSC or DigiKey field in the schematic: par-04 still has to write them. So the 'Status applied (written into the board)' counts on the counts slide and in the PDF are wrong, and so is the split between applied and decided. Because of this, U22-U25 (LD3920 to LD39200DPUR, a change listed in docs/board-changes.md:31) is also left out of the report entries. (evidence: A headless BOM export of kicad/ (bom.export_rows) gives MPN='' for U1 (row: ADF4158CCPZ-RL7, applied), U22 (LD39200DPUR, applied), U25, U33 and C28. The strings LD39200DPUR, FT2232HL-REEL and ADF4158CCPZ-RL7 do not appear in any kicad/*.kicad_sch. par-04 step 2 writes fields 'for each ref in parts/decisions.csv'. In figures.py, in_entries() drops rows with change none and status applied, so the U22-U25 board-changes row has a CSV row but no report entry.) 3. parts/inventory.csv lines 3-4; writeup.md section 3.3 and line 165; deck.yaml slide 'Inventory' note and the 'Open items (2 of 2)' bullet: The purchase dates of the YAT-3A+ and the QPA9501TR13 are left blank, and the report and deck say these dates are not on record. They are on record. This breaks the 'every number from a file on record' rule, and the report lists a records gap that does not exist. (evidence: docs/par-03-choices.md:33-35: 'YAT-3A+ x 10 (C5205332, 2026-11-24: ...), QPA9501TR13 PA x 8 (U14, C2911573, 2026-11-24; ...)'. inventory.csv has 'YAT-3A+,C5205332,10,,jlc-library,...' and 'QPA9501TR13,C2911573,8,,jlc-library,...'. Commit 896add6 says 'Purchase dates for YAT-3A+ and QPA9501 are not on record'.) 4. parts/final_parts.csv 1rx rows U8 (AD9237BCPZ-40), U26;U27 (HHM1907B1), U45 (LT6231CS8), U6 (PL133-37TC-R); 2rx and 1rx U3, U10: Acceptance needs a fallback in each substitution entry. These substitutions show 'none recorded' as the fallback. The report's open items do not send the missing fallbacks back to the user, as the Out of scope section requires for anything missing from the records. The record does name alternatives for some of them, for example rx1-opamp option A for U45. (evidence: The built entries show '**Alternatives and fallback:** none recorded' for the 1-RX U26/U27 balun, U8 AD9237, U45 LT6231, U3 and U10. writeup.md section 4 lists no missing fallbacks.) 5. Acceptance: not met: Every substitution named in the par-03 accept note, the rx1-02 and par-09 decisions and docs/board-changes.md has a row in parts/final_parts.csv and an entry in the report with its reason, evidence (manifest id and page) and fallback. (evidence: Every named substitution I checked has a CSV row: U30, U8 for both boards, U6 for each board, Y2/R19, L5-L7, U21, FB4, U14, U12, U3, U10, the baluns, U29, U45 for each board, the SMA connectors, LEDs, J2, CON2, J1, U17, the AD9237 decoupling, the straps, and receive chain 2 not fitted. But the U14 and FB4 entries have no page in any evidence id. The board-changes row for U22-U25 (LD3920 to LD39200DPUR) has a row but no report entry, because the row is marked change none and status applied. Several 1-RX substitutions (U8, U26/U27, U45) show 'none recorded' as the fallback.)

Rejected by user: 2026-12-01 revised to the Rev A layout

### 2026-12-01
Unblocked: was blocked: revised to the Rev A layout

### 2026-12-01
Commits:
- 6e35ecb par-13 step 2: parts/final_parts.csv, the one parts record for both boards (214 rows: 2rx and 1rx)
- 896add6 par-13 step 3: parts/inventory.csv, the parts bought into the JLC library (ADL5802 x3, YAT-3A+ x10, QPA9501 x8)
- 6631d06 par-13 step 4: parts/final_parts.py --check, the final parts record checks and report tables
- 0c5a354 par-13 step 5: analysis/13_parts_final report and deck from parts/final_parts.csv
- 9d0cc63 par-13 step 6: archive: true in deck.yaml sends old analyses to reports/archive/
- 5a9b2b2 par-13 step 7: tests/test_final_parts.py, the --check failures, the real record and archive routing
- e70b8a1 par-13: page evidence for U14 and FB4, applied/decided status, inventory dates, fallbacks to the user
- 836be22 par-13 step 2: 2-RX U45 route jlc-library (LT6232CGN#PBF x 3 bought 2026-11-30)
- d3d329a par-13 step 3: analysis/13_parts_final/decisions.yaml, the decision register (items 1-18), and its --check in parts/final_parts.py
- 66cb1e0 par-13 step 4: template decks (template: key; outline, summary, figure_pair, figure_bullets, table, followup layouts) in tools/deck_template.py and build_report.py
- 83b3955 par-13 step 5: figures in analysis/13_parts_final/figures.py, ported from revA_figs.py
- 49ece62 par-13 step 6: the deck, analysis/13_parts_final/deck.yaml made by deck_gen.py from decisions.yaml
- f73314f par-13 step 7: the report writeup.md, items 1-18 and appendices A-F made from decisions.yaml by writeup_gen.py
- ae85a89 par-13 step 8: reports/README.md names 13 as the record of the parts decisions; 14 and 15 stay current, archive set unchanged
- 24b2f6d par-13 step 9: tests/test_final_parts.py checks the committed deck: follow-up slides and outline rows, item slides, template build and overflow, other decks untemplated
- 6eff87d par-13: review fixes: par-14 marked where its stock numbers appear, titles on one line, word-wrap check, MODE row 5.1k/12k, fallbacks follow-up, L5-L7 alternatives
Notes:
- Step 1 (preconditions), 2026-11-25. Read-only; nothing under kicad/ or kicad-1rx/ touched, nothing committed.
- par-03 is accepted: Status done, "Accepted by user: 2026-11-24 Choices per docs/par-03-choices.md". Precondition met, not blocked.
- par-09 is accepted (2026-11-24, routes per docs/par-03-choices.md); rx1-02 is accepted (2026-11-25, 1-RX choices per rx1- key). Neither awaits review, so no choice goes in as `pending review` and the title slide needs no pending-review line today. par-07 (U14 QPA9501TR13, accepted 2026-11-21) and par-11 (Accept auto, aps0650_ok = 1; its Log shows a blocked/unblocked review cycle that was fixed) are done. If a later directive reopens one, status in final_parts.csv is `pending review`.
- Records read: docs/par-03-choices.md (all keys incl. per-board tgrade, balun, opamp; atten U12 YAT-3A+, FB4 B with fallback A, ldo TPS7A4901DGNR with fallback, CON2 PJ-102AH, J2 C68234, LEDs KT-0603R, mixer U29 ADL5802 both, library A), parts/decisions.csv (53 refs, columns ref,MPN,Manufacturer,LCSC,DigiKey PN,Tolerance,Voltage,Dielectric,DNP,status,datasheet_id,page,reason; some rows still say for-user or user-choice and predate the accepted choices), parts/rx1_changes.csv (87 rows rx1-001.., kinds swap/net/value/new/dnp, board_row links to docs/board-changes.md), docs/board-changes.md (Part changes table with Board column; several rows still read "proposed" although the par-03 note decided them; the line "get a row here once the user decides them" is not yet done for the par-03 choices).
- Gaps for step 2 (final_parts.csv) to resolve from the records, not from memory: decisions.csv rows U3, U8, U12, U21, U30, U26-U28 carry old status/for-user text and must be overridden by the par-03 accept note; board-changes.md status for U30, FB4, U45, U26-U28, U21, SMA, U12, L5-L7, D1-D7, CON2/J2 is stale ("proposed") against the accept note and the par-03-choices table.
- Inventory facts for step 3: ADL5802ACPZ-R7 x3 C657785 2026-11-22 (1-RX U29); YAT-3A+ x10 C5205332 2026-11-24; QPA9501TR13 x8 C2911573 2026-11-24 (docs/par-03-choices.md).
- Open items to carry into the report: U21 fit (par-12 step 5), FB4 in sim-01, LT6232CGN pre-order/restock, rx1-05 simulation, TX 0.7 to 1.7 dB short of 25 dBm, 10 uF X5R derating on 12 V.
- Step 1 redone for the Rev A revision, 2026-12-01. Read-only; nothing under kicad/ or kicad-1rx/ touched, nothing committed.
- Precondition: par-03 Status done (accepted 2026-11-24, choices per docs/par-03-choices.md; that file's last section says "Still open: none"). Not blocked.
- Directive statuses: par-03, par-07, par-09, par-11, rx1-02 done (par-11 Accept auto, aps0650_ok = 1). par-14 and rx1-05 are `awaiting review`: they go in with that mark. rx1-05 passed its independent review after the courtyard fix (2ad356d) but its choices are open: CLK fix F3a/F3b, VIN fix F4a (200/499 ohm) or F4b (Schottky), rail-order fix F1b (RC) / F1c (1V0 supervisor) / rx1-seq B, power-off fixes F2a/F2b (none forces the order). Those become follow-ups. par-14 snapshot 2026-11-25: JLC database 2026-11-25, 179 lines, short 2, thin 1, unknown 2, ok 164, no part 10 (1rx short 1 thin 1; 2rx short 1), no earlier snapshot.
- par-14 snapshot predates the LT6232CGN x3 purchase (2026-11-30); parts/inventory.csv has it (4 rows: ADL5802 x3, YAT-3A+ x10, QPA9501TR13 x8, LT6232CGN#PBF x3). The deck cites the snapshot as dated 2026-11-25 and says so.
- Records now out of date against each other (for steps 2 and 3, not changed here): parts/final_parts.csv has 214 rows (87 2rx, 127 1rx; change none 134, fields 26, footprint 8, design 46; status decided 200, applied 14; route jlc-stock 158, jlc-library 5, jlc-sourcing 4, hand-solder 2, none 45). Its 2rx U45 row still reads route jlc-stock with the old reason "all three on the JLC sourcing order ... DigiKey 611" and fallback text; docs/par-03-choices.md and inventory.csv say the 3 were bought 2026-11-30 (C673022, JLC library, lead under 1 week, no spare). Step 2 changes it to jlc-library. `parts/final_parts.py --check` passes today on the 214 rows and 4 inventory rows.
- docs/board-changes.md: most par-03 rows still read "proposed" (U30, U8 2-RX, baluns, U45, U21, SMA, U12, L5-L7 "proposed ... APS0650M330A chosen", LEDs, CON2/J2, FB4 "proposed (user choice)"), against the choices in docs/par-03-choices.md (FPGA I-grade, U12 YAT-3A+, U21 TPS7A4901DGNR, SMA stays CONSMA003.062 hand-soldered, CON2 PJ-102AH, FB4 B with fallback A, Y2/R19, LEDs, J2). The rows for U21, U12, SMA, CON2/J2 also still describe the earlier options. Its line "get a row here once the user decides them" (the par-03 choices: Y2, U6, buck variant, ADC grade) is not done: no Y2/R19, U6 or LMR51420 row. Rows rx1-05 added (rail order, F3a/F4a/F4b) are `proposed` and say nothing applied. Open design findings: TX 0.7 to 1.7 dB short of 25 dBm, band 5.60-5.90 against the ISM band, 10 uF X5R derating at 12 V. par-13 reads these as they are; a stale status is reported in the deck's follow-ups or fixed in the record only by the directive that owns it (out of scope here: no new decisions).
- Follow-ups found in the records so far (each gets one slide at the end of its item): U21 TPS7A4901DGNR fit on the board (par-12 step 5; fallback LP2985A-10DBVR on 2-RX, TPS7A2401DBVR on 1-RX); U12 YAT-3A+ land needs about 0.2 mm nudge between R11 and C300; FB4 B in sim-01 5 V branch (fallback A); LT6232CGN#PBF closed 2026-11-30 (no spare; no follow-up beyond no-spare); 2-RX JLC sourcing order the user places: LTC2292IUP#PBF U8, PL133-37TI-R U6, 5400BL15B0050001E U26-U28, ADL5802ACPZ-R7 U29 x 3 boards each; DigiKey hand-solder order CONSMA003.062 x 15 plus spares, 1-RX six must arrive with the 1-RX boards; whether JLC places CON2 and J2 (through-hole) to be confirmed in the order tool; 1-RX TDK HHM1907B1 balun has no S-parameters on file (rf-01); 1-RX U45 LT6231CS8 grade; TX power short of 25 dBm; band vs ISM; 10 uF X5R derating; rx1-05 choices above (CLK steady state on the limit, 12 V removal fails 16 of 16, FPGA rail order timing-only, U6/PG assumption: 13 mV margin depends on PG behaviour below VIN 1.25 V); par-14 short lines (2) and thin (1) from the snapshot; library pruning (par-03 "library" revisit once parts final); U8 2-RX LTC2292IUP consigned/sourced.
- Mockup: ran both README commands (revA_figs.py, then build_revA.py): it wrote reports/temp/parts_final_ppt_revA.pptx, 93 slides. The existing PDF reports/temp/parts_final_ppt_revA.pdf (2026-11-30) is the render I compare against. Template reports/templates/CPSL@Duke_Template.pptx is on file (untracked). `./run --native uv run python -I` works; pcbnew figures run on the native path as the directive says.
- Things the later steps must handle: reports/temp, reports/templates, docs/agent-trial-brief.md, results/par-11.json, results/par-14.json and parts/out/* are untracked in the tree: the template must be tracked (or the build must say where it comes from) for `template:` in deck.yaml to build from a clean clone; ask the user whether reports/templates/ is committed.
Verify: Verify passed: ./run uv run pytest tests/test_final_parts.py -q && ./run parts/final_parts.py --check && ./run tools/build_report.py analysis/13_parts_final --check && ./run tools/build_all.py --check
Independent review: not recorded
Blocked: review gaps remain: tools/deck_template.py:552-568 (TemplateDeck._title); built reports/13_parts_final_ppt.pdf page 1: Leftover from earlier gap 2, title slide only. The fix in 6eff87d names the layout font on body-slide titles (new_slide), but _title() never sets a font on the title-slide run. LibreOffice therefore still falls back to DejaVu Sans there, and the title 'Final parts for the FMCW3 radar boards (Rev A)' wraps onto two lines. In the Rev A mockup it fits on one line. --check misses this because the title-slide test only compares height against the 1.6 in box, and two lines at 44 pt fit inside it. It is cosmetic: the second line ends above the red rule. It is still a visible difference from the agreed Rev A look that the Review asks to match.; commit 203be6f (plan: par-13 revised to the Rev A layout): 'friday commits par-13' still lists it as untracked. It touches more than plan docs: it adds docs/references/par-13-revA/build_revA.py (+1196) and revA_figs.py (+822), the mockup code the directive uses as its reference. The commit is the user's revision and has no Directive: par-13 line.; commit 9457bba (plan: PLAN.md and STATUS.md, LT6232CGN x3 bought ...): 'friday commits par-13' still lists it as untracked. Besides plan docs, it changes record files that par-13 step 2 reads (parts/inventory.csv, the LT6232CGN#PBF row; docs/par-03-choices.md), and also CLAUDE.md and parts/watch.csv. The commit message says these are the user's own edits.

### 2026-12-01
Unblocked: was blocked: review gaps remain: tools/deck_template.py:552-568 (TemplateDeck._title); built reports/13_parts_final_ppt.pdf page 1: Leftover from earlier gap 2, title slide only. The fix in 6eff87d names the layout font on body-slide titles (new_slide), but _title() never sets a font on the title-slide run. LibreOffice therefore still falls back to DejaVu Sans there, and the title 'Final parts for the FMCW3 radar boards (Rev A)' wraps onto two lines. In the Rev A mockup it fits on one line. --check misses this because the title-slide test only compares height against the 1.6 in box, and two lines at 44 pt fit inside it. It is cosmetic: the second line ends above the red rule. It is still a visible difference from the agreed Rev A look that the Review asks to match.; commit 203be6f (plan: par-13 revised to the Rev A layout): 'friday commits par-13' still lists it as untracked. It touches more than plan docs: it adds docs/references/par-13-revA/build_revA.py (+1196) and revA_figs.py (+822), the mockup code the directive uses as its reference. The commit is the user's revision and has no Directive: par-13 line.; commit 9457bba (plan: PLAN.md and STATUS.md, LT6232CGN x3 bought ...): 'friday commits par-13' still lists it as untracked. Besides plan docs, it changes record files that par-13 step 2 reads (parts/inventory.csv, the LT6232CGN#PBF row; docs/par-03-choices.md), and also CLAUDE.md and parts/watch.csv. The commit message says these are the user's own edits.

### 2026-12-01
Commits:
- 6ed223c par-13: unblock
- 024d6a9 par-13 review fix: title slide names its point size, so the title fits on one line as in the Rev A mockup
- deb72b8 par-13: blocked
- 6eff87d par-13: review fixes: par-14 marked where its stock numbers appear, titles on one line, word-wrap check, MODE row 5.1k/12k, fallbacks follow-up, L5-L7 alternatives
- 24b2f6d par-13 step 9: tests/test_final_parts.py checks the committed deck: follow-up slides and outline rows, item slides, template build and overflow, other decks untemplated
- ae85a89 par-13 step 8: reports/README.md names 13 as the record of the parts decisions; 14 and 15 stay current, archive set unchanged
- f73314f par-13 step 7: the report writeup.md, items 1-18 and appendices A-F made from decisions.yaml by writeup_gen.py
- 49ece62 par-13 step 6: the deck, analysis/13_parts_final/deck.yaml made by deck_gen.py from decisions.yaml
- 83b3955 par-13 step 5: figures in analysis/13_parts_final/figures.py, ported from revA_figs.py
- f0081ec par-14: blocked
- 66cb1e0 par-13 step 4: template decks (template: key; outline, summary, figure_pair, figure_bullets, table, followup layouts) in tools/deck_template.py and build_report.py
- d3d329a par-13 step 3: analysis/13_parts_final/decisions.yaml, the decision register (items 1-18), and its --check in parts/final_parts.py
- 836be22 par-13 step 2: 2-RX U45 route jlc-library (LT6232CGN#PBF x 3 bought 2026-11-30)
Notes:
- Step 1 (preconditions), 2026-11-25. Read-only; nothing under kicad/ or kicad-1rx/ touched, nothing committed.
- par-03 is accepted: Status done, "Accepted by user: 2026-11-24 Choices per docs/par-03-choices.md". Precondition met, not blocked.
- par-09 is accepted (2026-11-24, routes per docs/par-03-choices.md); rx1-02 is accepted (2026-11-25, 1-RX choices per rx1- key). Neither awaits review, so no choice goes in as `pending review` and the title slide needs no pending-review line today. par-07 (U14 QPA9501TR13, accepted 2026-11-21) and par-11 (Accept auto, aps0650_ok = 1; its Log shows a blocked/unblocked review cycle that was fixed) are done. If a later directive reopens one, status in final_parts.csv is `pending review`.
- Records read: docs/par-03-choices.md (all keys incl. per-board tgrade, balun, opamp; atten U12 YAT-3A+, FB4 B with fallback A, ldo TPS7A4901DGNR with fallback, CON2 PJ-102AH, J2 C68234, LEDs KT-0603R, mixer U29 ADL5802 both, library A), parts/decisions.csv (53 refs, columns ref,MPN,Manufacturer,LCSC,DigiKey PN,Tolerance,Voltage,Dielectric,DNP,status,datasheet_id,page,reason; some rows still say for-user or user-choice and predate the accepted choices), parts/rx1_changes.csv (87 rows rx1-001.., kinds swap/net/value/new/dnp, board_row links to docs/board-changes.md), docs/board-changes.md (Part changes table with Board column; several rows still read "proposed" although the par-03 note decided them; the line "get a row here once the user decides them" is not yet done for the par-03 choices).
- Gaps for step 2 (final_parts.csv) to resolve from the records, not from memory: decisions.csv rows U3, U8, U12, U21, U30, U26-U28 carry old status/for-user text and must be overridden by the par-03 accept note; board-changes.md status for U30, FB4, U45, U26-U28, U21, SMA, U12, L5-L7, D1-D7, CON2/J2 is stale ("proposed") against the accept note and the par-03-choices table.
- Inventory facts for step 3: ADL5802ACPZ-R7 x3 C657785 2026-11-22 (1-RX U29); YAT-3A+ x10 C5205332 2026-11-24; QPA9501TR13 x8 C2911573 2026-11-24 (docs/par-03-choices.md).
- Open items to carry into the report: U21 fit (par-12 step 5), FB4 in sim-01, LT6232CGN pre-order/restock, rx1-05 simulation, TX 0.7 to 1.7 dB short of 25 dBm, 10 uF X5R derating on 12 V.
- Step 1 redone for the Rev A revision, 2026-12-01. Read-only; nothing under kicad/ or kicad-1rx/ touched, nothing committed.
- Precondition: par-03 Status done (accepted 2026-11-24, choices per docs/par-03-choices.md; that file's last section says "Still open: none"). Not blocked.
- Directive statuses: par-03, par-07, par-09, par-11, rx1-02 done (par-11 Accept auto, aps0650_ok = 1). par-14 and rx1-05 are `awaiting review`: they go in with that mark. rx1-05 passed its independent review after the courtyard fix (2ad356d) but its choices are open: CLK fix F3a/F3b, VIN fix F4a (200/499 ohm) or F4b (Schottky), rail-order fix F1b (RC) / F1c (1V0 supervisor) / rx1-seq B, power-off fixes F2a/F2b (none forces the order). Those become follow-ups. par-14 snapshot 2026-11-25: JLC database 2026-11-25, 179 lines, short 2, thin 1, unknown 2, ok 164, no part 10 (1rx short 1 thin 1; 2rx short 1), no earlier snapshot.
- par-14 snapshot predates the LT6232CGN x3 purchase (2026-11-30); parts/inventory.csv has it (4 rows: ADL5802 x3, YAT-3A+ x10, QPA9501TR13 x8, LT6232CGN#PBF x3). The deck cites the snapshot as dated 2026-11-25 and says so.
- Records now out of date against each other (for steps 2 and 3, not changed here): parts/final_parts.csv has 214 rows (87 2rx, 127 1rx; change none 134, fields 26, footprint 8, design 46; status decided 200, applied 14; route jlc-stock 158, jlc-library 5, jlc-sourcing 4, hand-solder 2, none 45). Its 2rx U45 row still reads route jlc-stock with the old reason "all three on the JLC sourcing order ... DigiKey 611" and fallback text; docs/par-03-choices.md and inventory.csv say the 3 were bought 2026-11-30 (C673022, JLC library, lead under 1 week, no spare). Step 2 changes it to jlc-library. `parts/final_parts.py --check` passes today on the 214 rows and 4 inventory rows.
- docs/board-changes.md: most par-03 rows still read "proposed" (U30, U8 2-RX, baluns, U45, U21, SMA, U12, L5-L7 "proposed ... APS0650M330A chosen", LEDs, CON2/J2, FB4 "proposed (user choice)"), against the choices in docs/par-03-choices.md (FPGA I-grade, U12 YAT-3A+, U21 TPS7A4901DGNR, SMA stays CONSMA003.062 hand-soldered, CON2 PJ-102AH, FB4 B with fallback A, Y2/R19, LEDs, J2). The rows for U21, U12, SMA, CON2/J2 also still describe the earlier options. Its line "get a row here once the user decides them" (the par-03 choices: Y2, U6, buck variant, ADC grade) is not done: no Y2/R19, U6 or LMR51420 row. Rows rx1-05 added (rail order, F3a/F4a/F4b) are `proposed` and say nothing applied. Open design findings: TX 0.7 to 1.7 dB short of 25 dBm, band 5.60-5.90 against the ISM band, 10 uF X5R derating at 12 V. par-13 reads these as they are; a stale status is reported in the deck's follow-ups or fixed in the record only by the directive that owns it (out of scope here: no new decisions).
- Follow-ups found in the records so far (each gets one slide at the end of its item): U21 TPS7A4901DGNR fit on the board (par-12 step 5; fallback LP2985A-10DBVR on 2-RX, TPS7A2401DBVR on 1-RX); U12 YAT-3A+ land needs about 0.2 mm nudge between R11 and C300; FB4 B in sim-01 5 V branch (fallback A); LT6232CGN#PBF closed 2026-11-30 (no spare; no follow-up beyond no-spare); 2-RX JLC sourcing order the user places: LTC2292IUP#PBF U8, PL133-37TI-R U6, 5400BL15B0050001E U26-U28, ADL5802ACPZ-R7 U29 x 3 boards each; DigiKey hand-solder order CONSMA003.062 x 15 plus spares, 1-RX six must arrive with the 1-RX boards; whether JLC places CON2 and J2 (through-hole) to be confirmed in the order tool; 1-RX TDK HHM1907B1 balun has no S-parameters on file (rf-01); 1-RX U45 LT6231CS8 grade; TX power short of 25 dBm; band vs ISM; 10 uF X5R derating; rx1-05 choices above (CLK steady state on the limit, 12 V removal fails 16 of 16, FPGA rail order timing-only, U6/PG assumption: 13 mV margin depends on PG behaviour below VIN 1.25 V); par-14 short lines (2) and thin (1) from the snapshot; library pruning (par-03 "library" revisit once parts final); U8 2-RX LTC2292IUP consigned/sourced.
- Mockup: ran both README commands (revA_figs.py, then build_revA.py): it wrote reports/temp/parts_final_ppt_revA.pptx, 93 slides. The existing PDF reports/temp/parts_final_ppt_revA.pdf (2026-11-30) is the render I compare against. Template reports/templates/CPSL@Duke_Template.pptx is on file (untracked). `./run --native uv run python -I` works; pcbnew figures run on the native path as the directive says.
- Things the later steps must handle: reports/temp, reports/templates, docs/agent-trial-brief.md, results/par-11.json, results/par-14.json and parts/out/* are untracked in the tree: the template must be tracked (or the build must say where it comes from) for `template:` in deck.yaml to build from a clean clone; ask the user whether reports/templates/ is committed.
Verify: Verify passed after the title fix: ./run uv run pytest tests/test_final_parts.py -q && ./run parts/final_parts.py --check && ./run tools/build_report.py analysis/13_parts_final --check && ./run tools/build_all.py --check (9 analyses)
Independent review: Second review: 3 gaps. (1) Title slide fell back to a wider font and wrapped onto two lines; fixed in 024d6a9 (title run sized at 32 pt), rendered page 1 checked: one line. (2) 203be6f and (3) 9457bba listed as untracked by friday commits: both are plan commits made on the user's instruction (the Rev A revision of par-13 and the user's own record edits, LT6232CGN x3 bought), not directive work; no change.

Accepted by user: 2026-12-01
