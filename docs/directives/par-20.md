# par-20: 2-RX ADC back to the LTC2292IUP#PBF: par-16's schematic change undone, its work kept as the fallback record
Status: proposed
Goal: parts
Node: any
Deliverable: code
Accept: user
Verify: ./run checks/run_checks.sh && ./run parts/bom.py --offline --check && ./run uv run pytest tests/test_par20_revert.py tests/test_bom.py tests/test_par03_changes.py tests/test_par17_changes.py tests/test_par15_adc.py -q && ./run tools/build_report.py analysis/19_schematic_changes --check
Hardware: none

## Goal
`kicad/` (2-RX) carries the LTC2292IUP#PBF at U8 again, with everything par-16 changed for the
AD9238 back as it was: the LP5907-3.0 at U39, R15 33 ohm, R21, the LTC2292 straps and reference
capacitors, one multiplexed bus on the upstream FPGA balls, and no D8-D12, RN1-RN6, R309-R315 or
C310-C313. The user decided it on 2026-12-03: parts can be bought through JLC global sourcing, the
LTC2292 is in DigiKey stock (334 on 2026-12-03), and the board, layout and firmware were designed
around it. It holds when the netlist of `kicad/` equals the netlist of the tree before par-16's
schematic commit (4e30259), par-17's changes are still in it, ERC has no error type above the
baseline, the BOM check passes, and the AD9238 work (par-15, par-16) is kept and marked as the
fallback, not the current design.

## Steps
1. Preconditions. Run `./run --native tools/kicad_ipc.py status`; if it does not print `closed`,
   stop and ask the user to close KiCad. Stop with `blocked` if any commit after 4e30259 touched
   `kicad/adc.kicad_sch`, `kicad/clock.kicad_sch` or `kicad/fpga.kicad_sch` (then a plain restore
   would lose it), or if `kicad/fmcw3.kicad_pcb` already carries an AD9238 footprint (no Update
   PCB was run after par-16; check, do not assume).
2. Restore the three sheets par-16 changed to their content before it:
   `git checkout 4e30259^ -- kicad/adc.kicad_sch kicad/clock.kicad_sch kicad/fpga.kicad_sch`.
   par-17 changed only `power` and `fpga_config`, so its changes stay. The AD9238 symbol stays in
   `kicad/libs/fmcw3.lib`, unused (choice `library`: the library is kept as is). Export the netlist
   and confirm U8 is the LTC2292 with the fields par-04 wrote (MPN LTC2292IUP#PBF, LCSC C679870,
   DigiKey 505-LTC2292IUP#PBF-ND) and U39 the LP5907MFX-3.0/NOPB.
3. `tests/test_par20_revert.py`: the netlist of `kicad/` today equals the netlist of the tree at
   `4e30259^` (every ref, value, footprint, field and net); the par-17 rows of
   `parts/par17_changes.csv` still hold on `kicad/`; no ref that `parts/adc2rx_changes.csv` added
   is placed. Then run the whole suite (`./run uv run pytest tests -q`) and deal with every test
   the restore changes: `tests/pre_par16.py` and the tests that used it read `kicad/` directly
   again; the par-16 tests that need the AD9238 in `kicad/` (`test_par16_adc.py`,
   `test_par16_report.py`, `test_par16_firmware_doc.py` and any other that reads the schematic)
   are removed or pointed at the committed tree 4e30259, each with one line of reason in the Log;
   tests that expected the AD9238 elsewhere (`test_level_plan.py`, `test_rx1_netlist.py`,
   `test_rx1_rx2_dnp.py` if they do) go back to the LTC2292. Failures that exist before step 2 are
   listed in the Log and left alone.
4. Records.
   - `parts/final_parts.csv`: the 2-RX rows par-16 changed or added (U8, U39, R15, the clamps,
     arrays, dividers and capacitors) back to their state before it; U8 route `jlc-sourcing`.
   - `parts/adc2rx_changes.csv` stays unchanged, as the change list of the fallback.
   - `docs/board-changes.md`: the par-16 rows (U8 AD9238, straps, R15/R315, D8-D12, RN1-RN6,
     R311-R314, the reference capacitors, the removed straps, U39) get the status
     `reverted (par-20; the user, 2026-12-03)`; the row "U8, U39, 2-RX back to the LTC2292" moves
     from `chosen` to `applied` with the commit.
   - `docs/firmware-adc-change.md`: a first paragraph saying it describes the AD9238 fallback,
     not the board as designed, and that review finding I2 (channel order, omissions) was not
     corrected in it.
   - `analysis/20_adc_2rx_apply`: its README says it is the AD9238 fallback record and names the
     commit that holds the schematic it describes (4e30259); it leaves the set
     `tools/build_all.py` builds; its last built report is copied to `reports/archive/`.
     `analysis/16_adc_2rx` (par-15's study) stays in the set if it still builds from `kicad/`;
     if not, the same treatment. `MANUAL.md` follows.
   - `analysis/17_rf_chain`: any ADC value taken from the AD9238 goes back to the LTC2292 with its
     datasheet page, and the report still builds.
5. ERC and BOM: `./run checks/run_checks.sh`, `./run parts/bom.py --offline --check`, and
   `parts/out/bom.csv` regenerated. If par-16 re-recorded `checks/baseline.json`, re-record it
   (`./run --native checks/run_checks.sh --record`) and name every type whose count changed in
   the Log. The availability check itself is par-21's.
6. Report: `analysis/19_schematic_changes` (the report of every applied schematic change) rebuilt
   with the revert: a summary line, the `adc` sheet image as it is now, the table of what went
   back, what is kept as the fallback and where; its runbook updated.

## Review
- Open `kicad/adc.kicad_sch`: U8 is the LTC2292 (QFN-64), U39 the LP5907-3.0; no D8-D12, RN1-RN6,
  R311-R314 or C310-C313; C217, C218, C19, C20, C220 and C22 at their upstream values.
- Open `kicad/clock.kicad_sch`: R15 is 33 ohm and R21 is back; no R315.
- Open `kicad/fpga.kicad_sch`: one ADC bus (D0-D11, OFA, OFB) on the upstream balls; the balls
  par-16 used for the second bus are unconnected again.
- Open `reports/19_schematic_changes_ppt.pdf`: the revert slide.
- Nothing to do on the board: no Update PCB was run for par-16.

## Out of scope
- The 1-RX board (rx1-07).
- The availability check, the parts reports and the purchase list (par-21).
- Any layout work, and any firmware change.

## Rules
- The restore is by `git checkout` of whole files with KiCad closed; no hand edit of a sheet.
- The AD9238 work is not deleted: par-15 and par-16 stay on record as the fallback if the
  LTC2292 cannot be bought.

## Allowed commands
- `./run *`
- `git checkout 4e30259^ -- kicad/adc.kicad_sch kicad/clock.kicad_sch kicad/fpga.kicad_sch`
- `git show *`
- `git diff *`
- `git log *`

## Log
