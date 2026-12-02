# par-17: Strict BOM check (no --defer), U21 divider 150k/20k and the SW1/SW2 B3U-1000P footprint, both boards
Status: approved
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
