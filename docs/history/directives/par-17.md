# par-17: Strict BOM check (no --defer), U21 divider 150k/20k and the SW1/SW2 B3U-1000P footprint, both boards
Status: done
Goal: parts
Node: any
Deliverable: code
Accept: user
Verify: ./run checks/run_checks.sh && ./run checks/run_checks.sh --project kicad-1rx && ./run parts/bom.py --offline --check && ./run parts/bom.py --project kicad-1rx --offline --check && ./run uv run pytest tests/test_bom.py tests/test_manual.py tests/test_par17_changes.py -q && ./run tools/build_report.py analysis/19_schematic_changes --check
Hardware: none

## Goal
Three follow-ups the user decided on 2026-12-02 during the overnight review, so both schematics are
ready for the user's Update PCB in one pass:
- **No `--defer`.** par-04 added `bom.py --check --defer ID` so missing MPNs could pass while
  par-12 and rx1-03 were pending. Both are accepted and every placed part has an MPN, so the
  exemption is removed everywhere (bom.py, tests, MANUAL.md, parts/README.md, par-04's Verify).
  Nothing in the repo may still name `--defer` as a bom.py option.
- **U21 feedback divider 150k / 20k** on both boards, in place of R306 15k / R307 2k (same ratio:
  1.185 V x (1 + 150/20) = 10.07 V, ti-tps7a49-datasheet p.6; R2 <= 237k, p.5; divider current
  about 59 uA >= 5 uA, p.14). 150k is LCSC C25755 (JLC Preferred), 20k is LCSC C25765 (JLC Basic).
  C309 (CFF 10 nF) stays; its zero moves from about 1.06 kHz to about 106 Hz (checked with the user
  2026-12-02: the 10 V rail feeds only U7 TLV172 driving the HMC431 VTUNE, 0-10 V, abs max 11 V).
- **SW1/SW2 footprint** to the Omron B3U-1000P land pattern on both boards (the par-12 package
  scan found the B3U-1000P on the Panasonic EVP-AWBA2A pattern, a 0.4 mm span difference; par-12
  Log, MISMATCH 2). The KiCad library footprint `Button_Switch_SMD:SW_SPST_B3U-1000P`, checked
  against dk-b3u-1000p.
It holds when Verify passes, `git grep -- --defer` finds no bom.py option use, the netlists differ
from the pre-par-17 state only by the rows of `parts/par17_changes.csv`, and the footprint check is
recorded.

## Steps
1. Preconditions. Stop with `blocked` if par-04, par-12 or rx1-03 is not done. Run
   `./run --native tools/kicad_ipc.py status` and `status --project kicad-1rx`; if either does not
   print `closed`, stop and ask the user to close KiCad. Export both netlists (`kicad-cli sch export
   netlist`) to `runs/par-17/` as the before state.
2. Remove `--defer`:
   - `parts/bom.py`: drop the `--defer` option, `deferred_refs`, `split_deferred` and their use and
     docstring lines; `--check` fails on any placed part without an MPN, as before par-04 step 5.
   - `tests/test_bom.py`: drop the `--defer` tests; add one test that `--defer` is rejected
     (argparse error) and keep a test that a missing MPN fails `--check`.
   - `MANUAL.md` and `parts/README.md`: drop the option and its text.
   - `docs/directives/par-04.md`: Verify becomes `./run checks/run_checks.sh && ./run parts/bom.py
     --offline --check && ./run checks/run_checks.sh --project kicad-1rx && ./run uv run pytest
     tests/test_apply_fields.py tests/test_bom.py -q` (header line only; the Log stays as written),
     in a `plan:` commit.
   - `parts/final_parts.csv`: keep the `applied_by` column (it records history) unless nothing reads
     it; say which.
   - Run both strict checks (`bom.py --offline --check`, and with `--project kicad-1rx`); both exit 0.
3. `parts/par17_changes.csv`, columns as `parts/par03_changes.csv`, one row per ref per board:
   R306 value 150k and part fields (LCSC C25755, MPN and manufacturer from the LCSC page or the
   par-14 availability data, DigiKey if par-14 has it), R307 value 20k (LCSC C25765, likewise),
   SW1 and SW2 footprint `Button_Switch_SMD:SW_SPST_B3U-1000P`. Check the 1-RX refs are the same
   (R306, R307 on `power`, SW1/SW2 on `fpga_config` today) and record any that differ.
4. [heavy] SW1/SW2 footprint check. Heavy because: a land-pattern comparison against the datasheet
   drawing decides whether the library footprint is used as is. Compare
   `Button_Switch_SMD:SW_SPST_B3U-1000P` (KiCad 10 library) with dk-b3u-1000p (the recommended PCB
   pad layout and the body outline; quote the page): pad size, pad centres, span, pin numbering,
   and that the switch pins map to the same nets as the EVP-AWBA2A pads today (pin numbers per
   symbol pin; if the numbering differs, say how the pins map so the nets stay the same). Compare
   the courtyard with the EVP-AWBA2A courtyard and the parts around SW1/SW2 on both boards (refs and
   clearances read from the PCB files, read only) so the user knows whether a part must move. If
   the library footprint does not match the datasheet, stop with `blocked` and give the
   differences.
5. Apply the rows to `kicad/` and `kicad-1rx/` by file edit with KiCad closed (the par-04 and
   par-12 method): values, part fields (`MPN`, `Manufacturer`, `LCSC`, `DigiKey`) and the
   footprint field. Keep each symbol's UUID so Update PCB keeps the placement. Update
   `parts/final_parts.csv` rows for R306/R307 and SW1/SW2 on both boards (part and footprint
   notes) and any `parts/decisions.csv` note that names the EVP-AWBA2A mismatch as open.
6. Checks: `./run checks/run_checks.sh` and `--project kicad-1rx` (no error type above the
   baseline); export both netlists after; `tests/test_par17_changes.py` asserts the netlist
   difference before to after on each board is exactly the csv rows (values, fields, the SW
   footprint) and no net changes, and that R306/R307 give 10.07 V within 1 % of 10 V with
   VFB 1.185 V.
7. Records: `docs/board-changes.md` rows (U21 divider, both boards; SW1/SW2 footprint, both
   boards; the evidence, the analysis named above, status `applied`). Hand-off in the Log and in
   `runs/par-17/notes.md`: what the user does in Update PCB on each board (SW1/SW2 footprint swap,
   any part to nudge from step 4), and that U21's resistors keep their footprints.
8. [heavy] Report and deck `analysis/19_schematic_changes` (goal rule "Reports"). Heavy because:
   it consolidates every applied schematic change on both boards from several directives' records
   into one review-ready document. Cover, per board and per change, what changed, why, the
   user's decision it came from, the evidence and covering analysis, the sheet image (before and
   after where it helps), status, and the user's layout action: par-04 (fields, summarised by
   count and by field), par-12 (2-RX), rx1-03 (1-RX), and par-17 (this directive, with the step 4
   footprint check and the strict BOM result). Sources: `parts/par03_changes.csv`,
   `parts/rx1_changes.csv`, `parts/par17_changes.csv`, `docs/board-changes.md` and those
   directives' Logs and notes. End with the Update PCB checklist for each board.
   (Added 2026-12-02 at the user's request.)

## Acceptance
- Both schematics carry R306 150k (C25755), R307 20k (C25765) and SW1/SW2 on
  `Button_Switch_SMD:SW_SPST_B3U-1000P`; the netlist differences equal `parts/par17_changes.csv`.
- `bom.py` has no `--defer` option, both strict BOM checks pass, and MANUAL.md, parts/README.md and
  par-04's Verify no longer name it.
- The SW1/SW2 footprint check quotes the datasheet page and lists any part the user must move.
- `reports/19_schematic_changes_ppt.pdf` covers every applied schematic change on both boards
  (par-04, par-12, rx1-03, par-17) with sheet images and sources, ending in each board's Update
  PCB checklist.

## Review
- Open `kicad/power.kicad_sch` and `kicad-1rx/power.kicad_sch`: R306 150k and R307 20k at U21,
  with the LCSC fields.
- Open `kicad/fpga_config.kicad_sch` and `kicad-1rx/fpga_config.kicad_sch`: SW1/SW2 footprint
  field `Button_Switch_SMD:SW_SPST_B3U-1000P`.
- Read the step 4 footprint check in the Log and `runs/par-17/notes.md` (pad match, courtyard,
  parts to nudge on F.Cu/B.Cu near SW1/SW2), then do Update PCB on each board.
- `parts/bom.py --check` without `--defer` passes on both boards.

## Out of scope
- Update PCB, placement and routing on either board (the user's).
- U12 on the 2-RX (moved by hand by the user with `kicad_ipc.py` after Update PCB).
- The 2-RX ADC change (par-16).
- Any other part or value change.

## Allowed commands
- `./run *`

## Log

### 2026-12-02
Commits:
- b8a76eb bom.py: remove --defer; --check fails on any placed part without an MPN
- 8496947 par-17 step 3: parts/par17_changes.csv (U21 divider 150k/20k, SW1/SW2 B3U-1000P footprint, both boards)
- 73a534a par-17 step 5: apply U21 divider 150k/20k (R306, R307) and the B3U-1000P footprint (SW1, SW2) to kicad/ and kicad-1rx/
- 5dc795e par-17 step 6: tests/test_par17_changes.py (netlist difference equals the csv rows on both boards; U21 divider 10.07 V)
- ba555a7 par-17 step 7: docs/board-changes.md rows for the U21 divider and the SW1/SW2 footprint, both boards
- 710d9e8 par-17 step 8: analysis/19_schematic_changes report and deck (every applied schematic change of par-04, par-12, rx1-03, par-17 on both boards; sheets before and after; netlist, divider, footprint and strict BOM checks; Update PCB checklist per board)
- c6cd0f5 par-17 review fixes: restore MANUAL.md bullet break; allow template in 19_schematic_changes deck test; applied_by column kept (read by parts/apply_fields.py, parts/final_parts.py, tests/test_rx1_*.py)
Notes:
- Step 1: par-04, par-12 and rx1-03 are all Status done. kicad_ipc.py status: closed (2-RX); status --project kicad-1rx: closed.
- Before-state netlists exported with kicad-cli sch export netlist (kicadsexpr): runs/par-17/before_2rx.net (kicad/fmcw3.kicad_sch) and runs/par-17/before_1rx.net (kicad-1rx/fmcw3_1rx.kicad_sch; the 1-RX root sheet is fmcw3_1rx, not fmcw3).
- Step 4 (SW1/SW2 footprint check). Result: the library footprint matches dk-b3u-1000p within the drawing's tolerances; use it as is. Update PCB alone is NOT enough: the footprint origin moves from pad 1 (EVP-AWBA2A) to the body centre (B3U), so each switch must be shifted +1.625 mm in x after the swap or its pad 1 lands on R14 / R112.
- Sources: datasheet dk-b3u-1000p (datasheets/files/digikey/b3u-1000p.pdf, sha256 271b3d35..., Omron Cat. No. A162-E1-07), page 2, "Top-actuated Models, Without Ground Terminal, without Boss, B3U-1000P(M)": PCB Pad (Top View), Terminal Arrangement (Top View), body outline. Library: Button_Switch_SMD:SW_SPST_B3U-1000P from the KiCad 10.0.5 library in the fmcw3-tools Docker image (version 20260206); the host's /usr/share/kicad/footprints (kicad-footprints 7.0.11) copy has the same pads, courtyard and fab outline, and only its 3D model path differs (.wrl under KICAD6_3DMODEL_DIR, .step under KICAD10_3DMODEL_DIR).
- Pad layout, datasheet p.2 vs library: outer span 4.2 +/-0.1 vs 4.3 (= -1.7-0.45 to 1.7+0.45); inner gap 2.6 +/-0.1 vs 2.5; pad length (Y) 1.7 +/-0.1 vs 1.7; pad width (X) derived (4.2-2.6)/2 = 0.8 vs 0.9; pad centres +/-(4.2+2.6)/4 = +/-1.70 vs +/-1.70 (pitch 3.40 both). Each pad is 0.05 mm wider per edge than the nominal drawing; both spans sit on the edge of the +/-0.1 tolerance, so match within tolerance. Pads SMD rect on F.Cu/F.Paste/F.Mask, no ground terminal, no boss hole (correct for the -1000P, not -1100P or -B).
- Body outline, datasheet p.2 vs library F.Fab: body 3 x 2.5 mm (4 mm over the terminals, terminal width 1.4) vs F.Fab rectangle 3.0 x 2.5 centred; plunger 1.5 dia vs F.Fab circle r 0.75; height 1.6 (not in footprint). Courtyard 4.8 x 3.3 (pads + 0.25 mm in x, body + 0.4 mm in y). Silk 3.3 x 2.8 with gaps at the pads.
- Pin numbering: datasheet Terminal Arrangement (top view) shows 2 on the left, 1 on the right, and notes "No terminal numbers are indicated on the Switches" (p.2 note); a 2-terminal SPST-NO switch is unpolarised, so the numbering is not an electrical constraint. Library pad 1 at x -1.7 (left), pad 2 at x +1.7 (right). EVP-AWBA2A as placed: pad 1 at local x 0 (left), pad 2 at local x 3.25 (right). Same left/right order, same numbers, no remap needed.
- Nets (before netlists, both boards identical; symbol fmcw3-rescue:SW_PUSH pins 1 and 2): SW1 pin 1 /fpga/RESET, pin 2 GND; SW2 pin 1 /fpga/PROG_B, pin 2 GND. Board pads match (SW1 pad 1 /fpga/RESET, pad 2 GND; SW2 pad 1 /fpga/PROG_B, pad 2 GND). Library pads are "1" and "2", so the nets stay the same with no pin change.
- Placed EVP-AWBA2A (both boards, F.Cu, rotation 0, identical positions): fmcw3:EVP-AWBA2A, origin at pad 1, pads 1 and 2 at local x 0 and 3.25 (each a 0.55 x 1.5 pad plus two 0.55 x 0.5 pads, copper 3.8 x 1.5 overall, centre pitch 3.25); NO courtyard and no 3D model; silk box 3.0 x 2.0. SW1 origin (154.375, 112.1), SW2 origin (147.500, 112.082). So the new courtyard (4.8 x 3.3) is 1.0 mm wider and 1.8 mm taller than the old copper extent (3.8 x 1.5), and the pad pitch grows 3.25 -> 3.40.
- Neighbours, read from kicad/fmcw3.kicad_pcb and kicad-1rx/fmcw3_1rx.kicad_pcb (read only; both boards give identical numbers). R14, R112, U42, U43, J2 have no courtyard (upstream footprints), so for them the gap is to a square box around their pads; U40 has a courtyard. No B.Cu part within 3 mm.
- Placement A, what Update PCB does (origin kept, so the B3U body centre lands on the old pad 1): SW1 courtyard (151.975,110.45)-(156.775,113.75), pad 1 x 152.225-153.125 overlaps R14 (0402 at (153.0, 112.05), pads /3V3D and /fpga/RESET) by 0.6 mm; SW2 pad 1 x 145.35-146.25 overlaps R112 (0402 at (146.1, 112.05), pads /3V3D and /fpga/PROG_B) by 0.6 mm. Pad 1 also touches /3V3D tracks and vias, which would short 3V3D to RESET / PROG_B. Not acceptable as is.
- Placement B, recommended: move each switch +1.625 mm in x after the swap so the B3U body centre sits on the old body centre (SW1 origin (156.000, 112.100), SW2 origin (149.125, 112.082)). Then no overlap: SW1 courtyard to R14 pads 0.30 mm (pad-to-pad copper about 0.5 mm), to U43 test pad (/fpga/SPI_MOSI) 0.55 mm, to U40 courtyard 1.16 mm, U42 2.75 mm; SW2 courtyard to R112 pads 0.33 mm, R14 1.18 mm, U40 courtyard 1.08 mm, U43 2.34 mm; SW1-SW2 courtyard gap 2.08 mm. Only same-net copper within 0.2 mm of the new pads (SW1 pad 1 /fpga/RESET track, pad 2 GND track and via; SW2 pad 1 /fpga/PROG_B track, pad 2 GND track and via), so the existing traces end under or next to the new pads and need at most a short tidy-up.
- Parts to move: none, if the user shifts SW1 and SW2 by +1.625 mm in x. R14 and R112 must move (or the switches must be shifted) if the swap is left at the Update PCB position. The user confirms with DRC after Update PCB (courtyard and clearance).
- Step 6: checks/run_checks.sh PASS on both boards (ERC errors 1 and DRC errors 4, baseline 1 and 4). After-state netlists exported to runs/par-17/after_2rx.net and after_1rx.net. tests/test_par17_changes.py (4 tests) passes: per board, the parts that differ from commit 8496947 are exactly R306, R307, SW1, SW2 with the csv values, fields and footprint, and no net changes; 150k/20k at VFB 1.185 V gives 10.07 V (0.7 % from 10 V), divider current about 59 uA.
- Step 7 hand-off, Update PCB on the 2-RX (kicad/fmcw3.kicad_pcb): SW1 and SW2 footprint swaps to Button_Switch_SMD:SW_SPST_B3U-1000P (tick the footprint update in Update PCB). After it, shift SW1 to origin (156.000, 112.100) and SW2 to (149.125, 112.082), i.e. +1.625 mm in x each, so pad 1 does not land on R14 / R112 and the 3V3D copper; no other part has to move. Tidy the short track ends under the new pads, then run DRC (courtyard and clearance).
- Step 7 hand-off, Update PCB on the 1-RX (kicad-1rx/fmcw3_1rx.kicad_pcb): the same swap and the same +1.625 mm x shift on SW1 and SW2 (positions and neighbours are identical to the 2-RX), then DRC.
- Step 7 hand-off, U21: R306 (150k) and R307 (20k) keep their footprints Footprints:SMD_0402, so Update PCB only refreshes values and fields; nothing to place or route for them on either board. C309 stays.
- Step 7 records: docs/board-changes.md has four new rows (U21 divider 2-RX and 1-RX; SW1/SW2 footprint 2-RX and 1-RX), status applied (73a534a). The covering analysis analysis/19_schematic_changes is built in step 8; the rows cite it and tests/test_par17_changes.py, and say that no simulation covers the CFF zero move.
- Step 2 decision, applied_by column of parts/final_parts.csv: kept. It is still read by parts/apply_fields.py (line 75), parts/final_parts.py and tests/test_rx1_*.py; rows changed by this directive carry par-17.
- Method: scratchpad script sw17.py parses both .kicad_pcb files and the library .kicad_mod (pad positions, courtyards, neighbour boxes, F.Cu tracks and vias near the new pads, both placements); netlist pins from runs/par-17/before_*.net.
Verify: Verify passed: ./run checks/run_checks.sh && ./run checks/run_checks.sh --project kicad-1rx && ./run parts/bom.py --offline --check && ./run parts/bom.py --project kicad-1rx --offline --check && ./run uv run pytest tests/test_bom.py tests/test_manual.py tests/test_par17_changes.py -q && ./run tools/build_report.py analysis/19_schematic_changes --check
Independent review: gaps fixed in second review: 1. MANUAL.md:266: When the '--defer' text was removed, the line break between two bullets went with it. The './run parts/check_digikey.py ...' bullet is now joined onto the end of the bom.py bullet, so the manual no longer lists the DigiKey tool as its own entry. The directive had to edit MANUAL.md, and the repo rules treat a wrong manual as a gap. (evidence: In commit b8a76eb, MANUAL.md line 266 now reads: 'schematic fields only; 'parts/decisions.csv' is no longer merged in (it records why).- './run parts/check_digikey.py [--boards N] [--spares N] [--limit K]': the DigiKey lookup alone.' Before the commit these were two separate lines, each starting with '- '.) 2. tests/test_final_parts.py:256 (test_other_decks_carry_no_template_key): The new deck analysis/19_schematic_changes/deck.yaml sets 'template:' (needed for the 13/14 style), but the test's list of decks allowed to use a template (13, 14, 15) was not extended. The test now has a second reason to fail. It already failed on 16_adc_2rx before par-17, so the full test suite was red before this directive and par-17 added another failure. Verify runs only some tests, so it does not catch this. (evidence: './run uv run pytest tests -q': 2 failed, 538 passed. One failure is test_other_decks_carry_no_template_key (it trips on 16_adc_2rx first). analysis/19_schematic_changes/deck.yaml line 2 is 'template: reports/templates/CPSL@Duke_Template.pptx' and 19_schematic_changes is not in the test's allow list. The other failure, test_par13_deck (rx1-05 status), was there before and is not caused by par-17.) 3. parts/final_parts.csv applied_by column (step 2, last sub-bullet): Step 2 says to keep the 'applied_by' column unless nothing reads it, and to say which. Keeping the column was correct: parts/apply_fields.py:75, parts/final_parts.py and tests/test_rx1_*.py all read it. But neither runs/par-17/notes.md, any commit message, nor the directive Log (which is empty) records that decision. (evidence: runs/par-17/notes.md covers steps 1, 4, 6 and 7 only. There is no mention of applied_by in the par-17 commits apart from rows edited to 'par-17'. 'git grep applied_by' shows the files that still read the column.)

Accepted by user: 2026-12-08
