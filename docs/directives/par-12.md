# par-12: Apply the par-03 part changes to the 2-RX schematic (L5-L7, Y2 and R19 first)
Status: done
Goal: parts
Node: any
Deliverable: code
Accept: user
Verify: ./run checks/run_checks.sh && ./run checks/run_checks.sh --project kicad-1rx && ./run parts/bom.py --offline --check && ./run uv run pytest tests/test_par03_changes.py -q
Hardware: none

## Goal
`kicad/` carries the part changes the user chose in par-03 that are more than field edits, so the
user can update the 2-RX PCB. par-04 writes fields only. The changes known today, all chosen by the
user on 2026-11-23 for both boards:
- L5-L7: the Coilank APS0650M330A (33 uH, 7.7 x 6.6 mm, JLC C47327223) in place of the
  SRR6040A-330M (new footprint).
- Y2: the Epson TG2520SMN 40 MHz clipped-sine TCXO, X1G0054210307 (JLC C3007519), in place of the
  ECS-TXO-32CSMV-400. The ECS part is 3.2 x 2.5 mm but the footprint is the 2.5 x 2.0 mm ECS
  2520MV; the Epson part fits that footprint, so the footprint stays (value and fields change).
- R19 (Y2 output to U6 FIN): 0 ohm becomes a 10 nF 0402 DC-cut capacitor, as Epson asks
  (epson-tg2520smn-datasheet p.1: external DC-cut capacitor, 0.01 uF min) and as the upstream note
  on the `clock` sheet offers ("Place 10nF cap or 0 ohm resistor").
- U21: the TI TPS7A4901DGNR (JLC C16430), adjustable, in place of the fixed 10 V LP2985A-10DBVR
  (chosen 2026-11-23, both boards, "if possible"; the fallback in `docs/par-03-choices.md` goes
  back to the user if step 5 shows it cannot fit).
- U12: the Mini-Circuits YAT-3A+ 3 dB attenuator (JLC C5205332, MCLP 2 x 2 mm) in place of the
  PAT1220-C-3DB-T5, which went out of stock (chosen 2026-11-24, both boards).
- F1c (rx1-05, chosen 2026-12-01 for both boards, so the power trees stay the same): a TI
  TPS3808G09DBVR supervisor (SOT-23-6, JLC C24584) makes U23 (1V8) wait for 1V0. On the 2-RX,
  U23 EN is tied to its IN (/3V8) today: EN is split from IN and pulled up to /3V8 through a new
  10k 0402 (JLC Basic, as R996 on the 1-RX), and the supervisor's open-drain RESET joins the EN
  node; SENSE on /1V0, VDD on /3V8, MR and CT unconnected (20 ms delay). U25 still follows on the
  U23 PG. The 2-RX keeps U23 and U24 EN on 3V8 otherwise (the 3V0 enables are 1-RX only).
- F1d (rx1-05, chosen 2026-12-01 for both boards): a second TPS3808, TPS3808G18DBVR (SOT-23-6,
  JLC C129330), SENSE on /1V8, VDD on /3V8, open-drain RESET on the U25 EN node (with the U23 PG
  and its existing pull-up), MR and CT unconnected, so 3V3D waits for 1V8. Same fields and
  pinout as the rx1-05 rows of `parts/rx1_changes.csv`.
- R19's capacitor is the Samsung CL05B103KB5NNNC (10 nF 0402 X7R 50 V, LCSC C15195, DigiKey
  1276-1028-1-ND), already on the BOM (the user, 2026-12-01).
It holds when every netlist difference from the par-04 state is a row of `parts/par03_changes.csv`,
the new footprint matches the datasheet land pattern, and ERC has no error type above the baseline.
(Y2 and R19 amended 2026-11-23; U21 amended 2026-11-24; F1c, F1d and the R19 part amended
2026-12-01.)

## Steps
1. Preconditions. Stop with `blocked` if par-03 is not accepted, par-04 is neither done nor
   awaiting review (the user, 2026-12-01), or par-11 does not have `aps0650_ok == 1`. Run `./run --native tools/kicad_ipc.py status` and
   `status --project kicad-1rx`; if either does not print `closed`, stop and ask the user to close
   KiCad.
2. `parts/par03_changes.csv`: one row per ref for every par-03 choice the user accepted that changes
   a symbol, value or footprint (read the accept note in the par-03 Log). Columns as
   `parts/rx1_changes.csv`. Today that is:
   - L5, L6, L7: footprint and fields;
   - Y2: value, `Datasheet` (the Epson sheet), `Description` (clipped-sine TCXO) and part fields;
     footprint unchanged;
   - R19: the resistor symbol becomes a capacitor (`Device:C`), value 10n, X7R, 0402 footprint
     unchanged, the CL05B103KB5NNNC (LCSC C15195, DigiKey 1276-1028-1-ND; `LCSC`, `MPN`). Keep the symbol's UUID so Update PCB
     keeps the footprint where it is. The reference becomes the next free C number; record the
     new reference in the row and in `docs/board-changes.md`.
   - U21: symbol for the TPS7A4901 (pins per ti-tps7a49-datasheet p.4: 1 OUT, 2 FB, 3 NC, 4 GND,
     5 EN, 6 NR/SS, 7 DNC, 8 IN, 9 PowerPAD), footprint
     `Package_SO:HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias` (checked against p.34 and
     p.37). Nets: IN and EN on /power/12V, OUT on /10V, GND and the pad on GND, NR/SS on C95 (10 nF,
     now CNR/SS), pin 7 a no-connect flag, pin 3 to GND. New parts, next free references, 0402,
     JLC Basic where one exists: R1 OUT to FB and R2 FB to GND, 1 % E96, R2 <= 237 k (p.5), divider
     current >= 5 uA (p.14), nominal output within 1 % of 10 V with VFB 1.185 V (p.6), for example
     165 k and 22.1 k (10.03 V); CFF 10 nF X7R from OUT to FB (p.14-15). Keep the existing input and
     output capacitors.
   - U12: a 7-pin symbol for the YAT-3A+ (minicircuits-yat-3a-datasheet p.2: 2 RF-IN on
     `Net-(R11-Pad1)`, 5 RF-OUT on `Net-(C300-Pad1)`, 1, 3, 4, 6 and the centre pad on GND) and a
     project footprint `MC1630` in `kicad/` and `kicad-1rx/` (same file) from minicircuits-mc1630-case
     sheet 1: pads 0.30 x 0.80 mm at 0.65 mm pitch in two rows 2.70 mm overall (row centres
     1.90 mm apart), centre pad 1.25 x 0.65 mm with the 45 degree pin-1 chamfer, body 2.00 x 2.00 mm,
     courtyard 0.25 mm. Orient it so RF-IN faces R11 and RF-OUT faces C300, as the PAT1220 pads do.
     Ground vias in and around the centre pad as minicircuits-yat-3a-datasheet p.3 shows (0.2 mm,
     in-pad vias filled and capped); placing them is the user's.
   - F1c: the supervisor (symbol with the SOT-23-6 pinout of ti-tps3808-datasheet p.4: 1 RESET,
     2 GND, 3 MR, 4 CT, 5 SENSE, 6 VDD; footprint `Package_TO_SOT_SMD:SOT-23-6`), the next free U
     reference, nets as in the Goal, MR and CT with no-connect flags; the new 10k pull-up from
     /3V8 to the U23 EN node; U23 EN off /3V8 onto that node. Same part, fields and pinout as the
     rx1-05 rows of `parts/rx1_changes.csv` (rx1-05 adds `ti-tps3808-datasheet` to the manifest).
   - F1d: the second supervisor (TPS3808G18DBVR, same symbol pinout and footprint as F1c), the
     next free U reference, SENSE /1V8, VDD /3V8, RESET on the U25 EN node, MR and CT with
     no-connect flags.
   Add any others the accept note names.
3. Package scan, report only: for every placed part on both boards, compare the package size in
   the JLC database row of its LCSC number (or the datasheet when there is no JLC row) with its
   footprint's body size, and list each mismatch in the Log and in the step 8 summary. Y2 was such
   a mismatch that the rx1-02 stock list did not catch. Fix nothing here; a new mismatch goes back
   to the user as a choice.
4. Footprint `APS0650` in the project footprint library of `kicad/` and of `kicad-1rx/` (the same
   file content in both), from the land pattern in coilank-aps1040m330a-datasheet p.1 (the APS
   series sheet; APS0650 row: F 8.4, G 3.5, H 3.6 mm, body A 6.6, B 7.7 max, C 5.0 max). Pads
   along Y with pad 1 at -Y, as the current `fmcw3:SRR6040A`, so Update PCB keeps the
   orientation. Courtyard 0.25 mm around the larger of body and pads; silk and fab outlines on
   the body.
5. Fit check, headless, on both boards:
   - place the new L5-L7 footprint at each current position and rotation and report the clearance
     to the board edge and to every neighbouring courtyard, and the pad overlap with the current
     copper and zones;
   - Y2: compare the Epson recommended land pattern (epson-tg2520smn-datasheet p.14: pads
     0.8 x 1.0 mm) and its terminal positions with the existing ECS 2520MV pads, and report whether
     every terminal lands fully on its pad.
   - U21: place the HVSSOP-8 footprint at U21's position in both orientations (leads along X and
     along Y) and report the courtyard clearance to every neighbour (C85, C88, C89, C95, C98,
     C102, U7, U24 today), the top-side room for R1, R2 and CFF, and which neighbour would have to
     move and by how much. TI wants every capacitor on the regulator's side, close, with no vias
     (ti-tps7a49-datasheet p.19). If it cannot fit without moving more than neighbouring passives,
     stop with `blocked` and put the fallback in `docs/par-03-choices.md` to the user.
   - U12: place the MC1630 footprint at U12 and report the clearance to R11, C300 and the other
     neighbours, and how far R11 or C300 must move (about 0.2 mm expected).
   - F1c: a room and route search for the supervisor and the 10k on the 2-RX board, as rx1-05
     step 3 does on the 1-RX (`fix_space.py`, `route_space.py`, courtyards; bottom-side spot near
     U23 and a top-side search up to 30 mm, pads and courtyards at least 0.3 mm inside
     Edge.Cuts), with route length, vias and layers; the same for F1d near U25.
   Report any overlap or shortfall; do not move parts (placement is the user's). If a part does
   not fit, apply it anyway and report which neighbours must move and by how much; stop with
   `blocked` only for a major placement, layout or routing problem (an IC, connector or RF part
   must move, or an RF, clock or ADC route must be redone) (the user, 2026-12-01). The U21
   fallback above applies only in that case.
6. Apply in `kicad/` only: the rows of step 2, with fields `MPN`, `Manufacturer`, `LCSC` and
   `DigiKey` (DigiKey: say if none). `kicad-1rx/` gets the same changes in rx1-03.
7. `tests/test_par03_changes.py`: export the netlist headless and check that every difference from
   the par-04 netlist is a row of `parts/par03_changes.csv`, every row is present, R19's
   replacement is a capacitor on the same two nets (`Net-(Y2-OUT)`, `Net-(U6-FIN)`), and the
   APS0650 footprint's pads match the datasheet numbers of step 4, U21's pins sit on the nets of
   step 2 (pin 7 on no net), and the R1/R2 values give 10 V within 1 % at VFB 1.185 V, and U12's
   RF pins sit on the two old PAT1220 signal nets with every other pad on GND and the MC1630 pads
   match the drawing numbers, and the supervisor's pins sit on /1V0 (SENSE), /3V8 (VDD), GND and
   the U23 EN node (RESET) with MR and CT on no net, U23 EN no longer on /3V8 directly and the
   10k between /3V8 and the EN node, and the F1d supervisor's pins on /1V8 (SENSE), /3V8 (VDD),
   GND and the U25 EN node (RESET) with MR and CT on no net.
8. ERC on `kicad/`; explain or fix any new error type. Add or update the `docs/board-changes.md`
   rows for every row of step 2 (status `applied (<commit>)`, the evidence, the par-11 load result
   for L5-L7, the fit check, and that the Y2 and R19 change has no simulation: the 10 nF
   capacitor is about 0.4 ohm at 40 MHz and its high-pass corner with the 10 kohm load is about
   1.6 kHz).
9. Ask the user to open `kicad/` and run Update PCB from Schematic, then check the step 5 fit and
   reconnect the L5-L7 pads (the zones refill). Placement and routing are theirs.

## Review
- Open `kicad/` sheet `power`: L5-L7 footprint and fields; U21 (TPS7A4901), its divider, CFF,
  C95 on NR/SS and the no-connect on pin 7; the F1c supervisor on 1V0 and the 10k pull-up on the
  U23 EN node; the F1d supervisor on 1V8 with its RESET on the U25 EN node.
- Open `kicad/` sheet `tx`: U12 (YAT-3A+) and its pins; open the footprint `MC1630` and compare it
  with the MC1630 drawing.
- Open `kicad/` sheet `clock`: Y2 value and fields, and R19's replacement capacitor between Y2 OUT
  and U6 FIN.
- Open the footprint `APS0650` in the footprint editor and compare its pads with the datasheet p.1.
- Read the step 3 package scan, the step 5 fit check and the netlist-test result in the Log.

## Out of scope
- Writing `kicad-1rx/` schematics (rx1-03); only the shared footprint file is written there.
- Placement and routing (the user).
- Changes the user did not accept in par-03, including fixes for new package mismatches.

## Rules
- Write `kicad/` and `kicad-1rx/` files only right after `status` (with and without
  `--project kicad-1rx`) prints `closed`.
- Only the changes in `parts/par03_changes.csv`; no other symbol, value, footprint, wire or
  position change.

## Allowed commands
- `./run *`

## Log

### 2026-12-02
Commits:
- 5a3acaa plan: U21 to the TPS7A4901DGNR on both boards (par-12, rx1-03); TPS7A49 datasheet
- 6ad3e02 plan: U12 to the Mini-Circuits YAT-3A+ on both boards (par-12, rx1-03, rf-02, lay-02)
- a97de04 plan: CON2 to the CUI PJ-102AH (5 A, 2.0 mm pin); par-12 checks its footprint fit
- 9b1f84d plan: CON2 PJ-102AH fits the existing BarrelJack footprint (fields only); CUI datasheet
- 7f1b25b par-12 step 2: parts/par03_changes.csv (15 rows: L5-L7, Y2, R19 to C308, U21 with R306/R307/C309 and C95, U12, F1c U50 with R308 and U23 EN, F1d U51); board-changes row for Y2 and R19
- 90484fc par-12 step 4: footprint APS0650 (pads 3.5 x 2.4 at y +-3.0 from Coilank F 8.4, G 3.5, H 3.6; body 6.6 x 7.7; courtyard 0.25) in kicad/ and kicad-1rx/
- ab42a86 par-12 step 6: apply par03_changes.csv to the kicad/ schematic (L5-L7, Y2, R19 to C308, U21 with R306/R307/C309, U12 YAT-3A+, F1c U50 with R308, F1d U51), MC1630 footprint, symbols in fmcw3.lib, MPN/Manufacturer/LCSC fields; 2rx rows in final_parts.csv; tests follow
- 56171d5 par-12 step 7: tests/test_par03_changes.py checks the headless netlist against the par-04 state (every difference is a row of par03_changes.csv, R19 to C308, U21 pins and divider, U12 pins, APS0650 and MC1630 pads, U50/U51 supervisors)
- 2fbb248 par-12 step 8: ERC on kicad/ passes (errors 1, baseline 1); board-changes rows for L5-L7, Y2 and R19, U21, U12, U50, U51 applied with the fit check and the no-simulation note for Y2 and R19
Notes:
- Step 1 preconditions (2026-12-02): par-03 Status done; par-04 Status awaiting review; par-11 aps0650_ok == 1 (results/par-11.json).
- kicad_ipc.py status: closed; status --project kicad-1rx: closed. Clear to write.
- Step 3 package scan (2026-12-02), report only, nothing under kicad/ or kicad-1rx/ changed. Method: every placed (non-DNP) symbol of kicad/fmcw3.kicad_sch and kicad-1rx/fmcw3_1rx.kicad_sch (363 refs each) joined to its PCB footprint; LCSC number looked up in parts/cache/jlcpcb/current-parts-fts5.db (Package column); footprint size from the footprint name, pad extents and Fab/Silk graphics in the .kicad_pcb; datasheets in datasheets/files where the JLC row has no size or there is no LCSC number.
- Scan result, 2-RX: 57 LCSC groups with a JLC row. Every passive (0402, 0603, 0805, 1206, 1210, LED 0603, ferrites, L12-L15, L1-L4) has the same imperial size as its footprint. Every IC package agrees with the JLC package: U1 LFCSP-24 4x4, U7 SC-70-5, U8 QFN-64 9x9, U9/U13 WSON-8 2x2, U10 QFN-24 4x4, U11/U16 QFN-6 1.5x1.5, U14 QFN-20 4x4, U17-U19 SOT-23-6, U20/U39 SOT-23-5, U22-U24 DFN-8 4x4, U25 DFN-6 3x3, U29 LFCSP-24 4x4, U30 FTBGA-256 (balls 1.0 mm grid, 16x16), U32 SOT-23-6, U33 LQFP-64 10x10, U40 WSON-8 5x6, U45 SSOP-16 150 mil; Y1 ABM10 SMD2520 (2.5x2.0) matches; U3 PAT1220 (2x1.2) matches. J2 footprint is named P2.5mm but its pads are on a 2.54 mm grid, so it matches C68234 (2.54 mm): name only, not a mismatch.
- Scan result, 1-RX: same footprints and the same values per group as the 2-RX (kicad-1rx is not rewritten until rx1-03, so many of its symbols still have no LCSC field; each such group uses the same value and footprint as a 2-RX group that matches). U6 on the 1-RX is PL133-37TC-R (C626278, SOT-23-6) and matches. No 1-RX-only footprint exists that is not on the 2-RX.
- MISMATCH 1 (known, already chosen): Y2 ECS-TXO-32CSMV-400 (no LCSC; datasheet ecs-txo-32csmv: 3.2 x 2.5 mm) on footprint Oscillator_SMD_ECS_2520MV (2.5 x 2.0 mm, Fab 2.0 x 2.5). Both boards. Resolved by the chosen Epson TG2520SMN (2.5 x 2.0), so the footprint stays; step 5 checks the land pattern.
- MISMATCH 2 (new): SW1, SW2 = Omron B3U-1000P (C231329, JLC package SMD 3x2.5 mm; datasheet b3u-1000p: body 3.0 x 2.5, PCB pad top view 4.2 mm outer, 2.6 mm gap, 1.7 mm pad width, about 0.8 mm long) on footprint fmcw3:EVP-AWBA2A (the Panasonic EVP-AWBA2A land pattern: pads 0.55 mm long at x = 0 and 3.25 mm, so 3.8 mm outer and 2.7 mm gap; pad height 1.5 mm; silk 3.0 x 2.0 mm). Body width agrees (3.0); land pattern differs from the B3U one by 0.4 mm outer span, 0.1 mm gap, 0.2 mm pad height, 0.25 mm pad length, and the silk is 0.5 mm short of the 2.5 mm depth. Both boards. Placed parts today are the upstream choice; the switch is a user choice (keep, or footprint to the B3U pattern).
- Mismatch 3 (superseded by a chosen change, listed for completeness): L5-L7 SRR6040A-330M (no LCSC, datasheet srr6040a-330m: 6.7 x 6.7 x 4.0 mm) on fmcw3:SRR6040A (pad extents 7.2 x 7.3); consistent with the 6.7 mm body, only the "6040" in the name suggests 6.0 mm. Replaced by the APS0650 in step 4 and 6.
- Not compared pad by pad (JLC row gives no size, upstream manufacturer land patterns): CON1 DM3BT-DSF-PEJS (C597972, JLC "SMD"), CON2 PJ-102AH (C3096093, "Plugin"), J1 USB4105-GF-A (C3020560, "SMD"), P1/P2/U15 CONSMA003.062 (no LCSC), U26-U28 5400BL15B050E (no LCSC; datasheet 2.0 x 1.25 mm body, pads 0.35 x 1.0 at 0.65 mm pitch match the footprint), Z1 coupler and RF vias/solder pads/mounting holes (printed or mechanical, no part). No size contradiction found for these; a pad-by-pad check against each manufacturer drawing was not part of this scan.
- Parts that change under par-12 (checked in steps 4-5, not here): U21 SOT-23-5 to HVSSOP-8, U12 PAT1220 to MC1630, R19 to a 0402 capacitor on the same 0402 footprint.
- Step 5 fit check (2026-12-02), headless and read only: nothing under kicad/ or kicad-1rx/ changed (status closed on both before and after). Scripts untracked in runs/par-12: geom.py (helpers), fit_check.py (L, U21), fit_y2.py, fit_u12.py, fit_sup.py (F1c, F1d; uses analysis/15_rx1_powerup/chosen_space.py of rx1-05 on the 2-RX file), mc1630_tmp.pretty/MC1630.kicad_mod (throw-away MC1630 land pattern from minicircuits-mc1630-case sheet 1: the MC1630 footprint is not in the project library yet, so it was built here for the check). kicad/ and kicad-1rx/ give identical results for L5-L7, Y2, U12 and U21 (same placement, same copper at those parts; md5 of the outputs equal). Neighbour courtyards below: most passives (Footprints:SMD_0402 etc.) draw no courtyard, so the pad envelope is used; U14, U24, U23 etc. have drawn courtyards.
- L5-L7 (APS0650 at each current position and rotation 0, pads along Y; courtyard 7.10 x 8.90 against the old 7.30 x 7.20): no overlap with any neighbour courtyard, nothing has to move. Courtyard gap to the nearest neighbours: L5 C60 1.007, U17 1.151, C76 and C78 1.208; L6 C77 and C80 0.136 (their pad envelopes, 0.986 before), C61 1.000, U18 1.170, U23 1.270; L7 C79 0.478, C82 0.528, C62 0.954, C83 1.118, U19 1.124, D7 1.418. Pad to pad, L6 pad 2 (3V8) to C77 pad 2 (GND) is 0.386 mm: the closest other-net copper under any new L pad is 0.386 mm, so no pad overlaps other-net copper (checked with 0.2 mm). Board edge: courtyard 1.29 (L5), 1.36 (L6, L7) mm from Edge.Cuts at the top edge (old courtyard about 2.1 mm), pads 1.54 / 1.61 / 1.61 mm; bottom side far. Pads against zones: pad 1 (SW net) and pad 2 (1V0, 3V8, 5V6) each sit 100 % on the pour of their own net and no other-net pour; no GND pour touches them. Tracks that end on the old pads: SW pad: L5 4 tracks end off the new pad, L6 and L7 none (SW is a pour only); rail pad: 1 track still touches the new pad and 2 (L5, L6) or 3 (L7) end off it. So the user reconnects those track ends at Update PCB (step 9).
- Y2 (Epson TG2520SMN land pattern p.14: pads 0.8 x 1.0 mm at 2.1 x 1.4 mm pitch, pin 1 bottom left, counter clockwise; ECS 2520MV footprint on the board: pads 0.8 x 0.9 mm at 1.45 x 1.85 mm pitch, pin 1 top left in its frame, rotated 90 on the board, so the Epson drawing is rotated 90 degrees onto it with every pin 1-4 on the same corner; nets 1 GND, 2 GND, 3 OUT, 4 VDD as before). The ECS pads are not the Epson recommended pattern: pitch 1.45 x 1.85 against 1.4 x 2.1 (rotated), pads 0.8 x 0.9 against 1.0 x 0.8; centre offsets 0.025 and 0.125 mm per pad. Terminals (bottom view, nominal: 0.55 wide, 0.75 high, 1.5 mm between inner edges, 0.5 mm between rows; the sheet gives these as reference values, body 2.5 x 2.0 +-0.2): on every pin the terminal has 0.125, 0.075 and 0.275 mm of pad to spare on three sides but overhangs the pad by 0.075 mm on the fourth (the edge facing the gap between the pad pair: 0.65 mm gap between the ECS pads against 0.5 mm between the terminals). So no terminal is fully inside its pad: each is 0.075 mm over the inner edge, with the rest of its nominal 0.55 x 0.75 mm area on the pad. Epson asks for no pattern between the pads: the area between the pads (0.95 x 0.65 mm) has no track, via or pad, only the GND pour fill (95 %) on the top layer.
- U12 (MC1630 from minicircuits-mc1630-case sheet 1, pads 0.30 x 0.80 at 0.65 pitch, rows 2.70 mm overall, centre 1.25 x 0.65, courtyard 3.20 x 2.50 after the 0.25 margin, rotated 270 so RF-IN pin 2 is west toward R11 and RF-OUT pin 5 east toward C300): the PAT1220 origin is not its centre: pads span x 174.21-176.51 (centre 175.36), the origin is at 176.11, 0.75 mm east. With the MC1630 origin at the U12 origin (176.110, 74.200), its pads (x 174.76-177.46) land on C300 (C300 courtyard overlap 0.91 mm, pad 1 of C300 under pad 5: gap -0.44 mm); Update PCB would do exactly this unless the footprint's origin or the part is offset. With the body centre on the old pad centre in x (175.36) and on the signal line (y 74.200, R11 74.165, C300 74.190): R11 courtyard overlap 0.185 mm (R11 must move west 0.185), C300 courtyard overlap 0.160 mm (east 0.160); pad to pad: R11 pad 1 to RF-IN pad 0.065 mm and C300 pad 1 to RF-OUT pad 0.090 mm, so for 0.10 mm pad gaps R11 moves west by 0.04 and C300 east by 0.01, for clear courtyards about 0.34 mm in total split between the two (the directive's about 0.2 mm). GND pads of the MC1630 are 0.13-0.23 mm from R11 pad 1 and C300 pad 1. Other neighbours: R301 0.72, D5 0.83 mm, U14 (drawn courtyard) 0.64 mm at the origin placement, farther when centred; board edge 5.5 mm. The old GND vias at (173.90, 73.40) and (176.82, 73.40) beside the PAT1220 GND pad lie under the origin-centred pads but not under the line-centred pads (checked: none within 0.3 mm of pad 2 or 5). Note for step 6 and the footprint author: MC1630 origin at the body centre needs the part moved 0.75 mm west of the U12 origin, or the footprint origin offset 0.75 mm (the user's choice).
- U21 (HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias, courtyard 6.24 x 3.50 mm with leads along Y, i.e. rows split in X; the part is 3 x 3 mm, the pads run 1.45 mm out; old SOT-23-5 courtyard 2.50 x 3.75): at U21's origin (159.860, 74.322). Leads along Y (rot 0, or rot 180 for the mirror: bbox the same): overlaps only C98 by 2.020 mm (C98 must move east 2.02, into free space: nothing within x 162.9-164.5, y 73.8-76.4) and C89 by 0.260 mm (west 0.26); C102 gap 0.389, C95 0.590, U24 0.591 (an IC, no move). Shift of U21 alone cannot clear it within 3 mm. Leads along X (rot 90 or 270, courtyard 3.50 x 6.24): C102 0.981 (north), C98 0.650 (east) and U24 (IC) 0.779 mm north, so an IC would have to move: not usable. Recommended orientation if the user keeps the part: leads along Y, pin 1 side west or east (rot 0: OUT and FB west, IN and EN east; rot 180: IN, EN and C89 west, OUT, FB and C98 east, the natural one for the 12V input cap C89 and the 10V output cap C98). Free room around the new courtyard on the other sides: C95 0.59 below, C102 0.39 above. Today's copper under the new pads (old SOT-23-5 stubs): 12V tracks and vias (the 12V stubs of the old pads) across the OUT, FB and exposed pads, PA_EN via (160.18, 75.35) and DET_OUT via (160.88, 75.08) at the exposed pad (0.15 and 0.06 mm overlap), C98 pad 2 under pad 6 and 7 (0.26-0.40 mm); C89 pad 1 0.015 mm over pad 3 or 7. Those 12V and 10V stubs are the old part's connections to be redone; PA_EN and DET_OUT are not RF, clock or ADC routes but short slow signal vias that must move a few tenths of mm; board edge 5.8 mm.
- U21 top-side room for R1 (OUT-FB), R2 (FB-GND) and CFF (OUT-FB), 0402, today's copper and courtyards, no part moved (first free spot nearest FB pin 2, top side only, spots in order R1, R2, CFF, each blocking the next): leads along Y rot 0: R1 (155.4, 75.1), R2 (155.6, 76.9), CFF (154.2, 75.7), 2.5, 3.6, 3.9 mm from FB, all west, routes without vias to OUT (6.7 and 7.4 mm, 0 vias) and to FB (3.1, 3.9, 4.2 mm, 0 vias) only if the old 12V/10V/BYPASS stubs are dropped; with the stubs kept the router finds no route into pin 2. Rot 180: R1 (163.6, 74.5) 1.6 mm from FB, 1.4 mm to OUT and 1.0 mm to FB, 0 vias; CFF (163.5, 70.5) 4.4 mm, 0 vias; R2 (161.8, 78.1) 3.5 mm, FB 4.5 mm with 2 vias, GND 0 mm. These spots assume C98 and C89 where they are today (R1 and CFF east of C98 are where C98 must go), so with the neighbours moved the three 0402 need a second search. TI p.19 wants every capacitor close with no vias: met for R1 and CFF on rot 180 (1.0 and 4.2 mm), R2's FB route needs 2 vias unless the 12V stubs go.
- U21 verdict: not blocked. The leads-along-Y placement needs only passives to move (C98 2.02 mm east, C89 0.26 mm west) plus the old stub copper redone and two slow-signal vias nudged; no IC, connector or RF part moves and no RF, clock or ADC route is redone. The fallback in docs/par-03-choices.md stays unused. Honest size: C98 moving 2 mm is more than the 1 mm expected in par-03.
- F1c and F1d, 2-RX (fit_sup.py: rx1-05's chosen_space.py search, 0.1 mm grid for the 10k, board-fixed 0.05 mm grid for the supervisors, pads and courtyards at least 0.3 mm inside Edge.Cuts, route 0.15 mm trace and clearance, 2 mm per via; U23 pin 6 is on /3V8 and the EN pad of U25 on Net-(U23-PG) as on the 1-RX): the results are the same as rx1-05 on the 1-RX. 10k pull-up /3V8 to the U23 EN node (U23 pin 6): top side (120.80, 77.30) rot 0, 1.7 mm from pin 6; EN 2.2 mm and 3V8 0.5 mm routes, 0 vias, L1. U50 (SOT-23-6, TPS3808G09): bottom within 12 mm of U23 pin 6: (115.15, 83.10) rot 90, 7.7 mm away; RESET to U23.6 7.8 mm, 2 vias (L1, L4, L6); SENSE to /1V0 1.4 mm, 1 via; VDD to /3V8 0.6 mm, 1 via; GND on L6 0 mm. Top within 30 mm: only (98.00, 69.00) rot 0, 25.5 mm away, route RESET 31.1 mm 2 vias, SENSE 12.8 mm 0 vias, VDD 25.1 mm 1 via, GND 0 mm (L1, L4). U51 (TPS3808G18) near U25 pin 5 (EN node): bottom (114.60, 85.00) rot 0, 5.5 mm away, RESET to the EN node 5.7 mm 1 via, SENSE to /1V8 6.5 mm 0 vias (L6), VDD /3V8 1.4 mm 1 via, GND 0 mm; top within 30 mm: the same far spot (98.00, 69.00), 28.4 mm away, RESET 31.9 mm 2 vias, SENSE 29.8 mm 1 via, VDD 25.1 mm 1 via. Both supervisors cannot take the far top spot at once (pair search at today's edge, both orders: the second finds nothing), so at most one is top and the other bottom. Neither bottom spot touches an RF, clock or ADC route; no overlap or shortfall at these spots; nothing moves. Not blocked.
- Step 6 (2026-12-02): kicad_ipc status closed on kicad/ and kicad-1rx/ before each write. Applied to kicad/ only (helper scripts untracked: runs/par-12/apply_par03.py, apply_par03_l.py, fp_rows.py): power sheet (L5-L7 value, footprint fmcw3:APS0650, fields; U21 to fmcw3:TPS7A4901 with the same UUID and position, R306 15k, R307 2k, C309 10n, C95 on NR/SS, pin 3 to GND, pin 7 no-connect; U23 EN split from IN, R308 10k pull-up, U50 TPS3808G09DBVR, U51 TPS3808G18DBVR with MR and CT no-connect flags, SENSE and VDD by labels 1V0, 1V8, 3V8), clock sheet (Y2 value, Datasheet, Description, fields; R19 became C308 Device:C 10n with the same UUID, the two wires extended 1.27 mm to its longer pins), tx sheet (U12 to fmcw3:YAT-3A+, footprint fmcw3:MC1630, mirror dropped, RF-IN pin 2 on the R11 side and RF-OUT pin 5 on the C300 side, pins 1, 3, 4, 6, 7 on GND stacked at one point), kicad/libs/fmcw3.lib (TPS7A4901, TPS3808, YAT-3A+), MC1630 footprint in kicad/fmcw3.pretty and kicad-1rx/fmcw3.pretty (same file; 7th pad has the 0.30 mm 45 degree chamfer at the pin 1 corner, read from the case drawing).
- Step 6 netlist check (kicad-cli export, HEAD against the working tree): the only differences are the rows of par03_changes.csv. Net names that follow from the new pins: Net-(R11-Pad1) is now Net-(U12-RF-IN), Net-(C300-Pad1) is Net-(U12-RF-OUT), Net-(U21-BYPASS) is Net-(U21-NR{slash}SS), the divider node is Net-(U21-FB), the U23 EN node is Net-(U23-EN); Net-(Y2-OUT) and Net-(U6-FIN) are unchanged. ERC: error and warning types equal to the baseline apart from new lib_symbol_mismatch warnings for the new symbols (same kind as the LP2985 and PAT1220 ones they replace) and 2 more endpoint_off_grid (the U23 EN pin is off the 1.27 mm grid).
- DigiKey PN: none for L5-L7, Y2, U12, U21, U50, U51, R306, R307, R308 (JLC stocks them; no DigiKey line recorded); C308 and C309 carry 1276-1028-1-ND.
- Step 6 side effects outside the schematic, needed to keep the suite green: tests/test_bom.py (production comparison leaves out the par-12 refs; the real-schematic defer test now expects nothing to defer), parts/final_parts.csv (7 new 2rx rows: C308, R306, R307, C309, R308, U50, U51), analysis/13_parts_final decisions.yaml (refs), figures.yaml (sch_Y2 refs only Y2 because C308 is 2-RX only), deck.yaml (regenerated by the deck test: figure pairs where the boards now differ). After the user's Update PCB removes R19 from the PCB, the par-13 board_Y2 figure (refs Y2, R19) must change to C308.
- Step 5 summary: no blocking problem. Moves the user has to make: C98 east 2.02 mm and C89 west 0.26 mm for U21 (leads along Y); R11 west and C300 east about 0.34 mm in total for U12 (0.04 and 0.01 mm for 0.10 mm pad gaps) and U12 centred 0.75 mm west of its origin; nothing for L5-L7 (L6 is 0.136 mm from C77 and C80 courtyards on pad envelopes); Y2's terminals sit 0.075 mm over the inner pad edge on every pin (lands on the pad, not fully inside).
Verify: not run
Independent review: not recorded
Blocked: step 9: Please open 'kicad/fmcw3.kicad_pcb' in KiCad 10 and do the following. (1) Run Tools > Update PCB from Schematic. This brings in L5-L7 with the APS0650 footprint, Y2 and R19 (now a capacitor), U21 (TPS7A4901) with its R1, R2 and CFF, U12 (MC1630) and the two TPS3808 supervisors with the new 10k. (2) Check the step 5 fit that is in the par-12 Log. Look at L5-L7 against the board edge and neighbouring courtyards, U21 and its input and output capacitors, U12 against R11 and C300, and the F1c and F1d placement near U23 and U25. (3) Reconnect the L5-L7 pads and refill the zones. (4) Place and route the new parts yourself, then save. After that, tell me if the par-12 Accept (the user review) passes. My recommendation is to do this now, since step 8 left the schematic at a clean baseline. If the U21 or MC1630 fit needs a major move (an IC, connector or RF part), tell me. That case goes back as a blocked choice with the par-03 fallback.

### 2026-12-02
Unblocked: was blocked: step 9: Please open 'kicad/fmcw3.kicad_pcb' in KiCad 10 and do the following. (1) Run Tools > Update PCB from Schematic. This brings in L5-L7 with the APS0650 footprint, Y2 and R19 (now a capacitor), U21 (TPS7A4901) with its R1, R2 and CFF, U12 (MC1630) and the two TPS3808 supervisors with the new 10k. (2) Check the step 5 fit that is in the par-12 Log. Look at L5-L7 against the board edge and neighbouring courtyards, U21 and its input and output capacitors, U12 against R11 and C300, and the F1c and F1d placement near U23 and U25. (3) Reconnect the L5-L7 pads and refill the zones. (4) Place and route the new parts yourself, then save. After that, tell me if the par-12 Accept (the user review) passes. My recommendation is to do this now, since step 8 left the schematic at a clean baseline. If the U21 or MC1630 fit needs a major move (an IC, connector or RF part), tell me. That case goes back as a blocked choice with the par-03 fallback.

### 2026-12-02
Commits:
- 5a3acaa plan: U21 to the TPS7A4901DGNR on both boards (par-12, rx1-03); TPS7A49 datasheet
- 6ad3e02 plan: U12 to the Mini-Circuits YAT-3A+ on both boards (par-12, rx1-03, rf-02, lay-02)
- a97de04 plan: CON2 to the CUI PJ-102AH (5 A, 2.0 mm pin); par-12 checks its footprint fit
- 9b1f84d plan: CON2 PJ-102AH fits the existing BarrelJack footprint (fields only); CUI datasheet
- 7f1b25b par-12 step 2: parts/par03_changes.csv (15 rows: L5-L7, Y2, R19 to C308, U21 with R306/R307/C309 and C95, U12, F1c U50 with R308 and U23 EN, F1d U51); board-changes row for Y2 and R19
- 90484fc par-12 step 4: footprint APS0650 (pads 3.5 x 2.4 at y +-3.0 from Coilank F 8.4, G 3.5, H 3.6; body 6.6 x 7.7; courtyard 0.25) in kicad/ and kicad-1rx/
- ab42a86 par-12 step 6: apply par03_changes.csv to the kicad/ schematic (L5-L7, Y2, R19 to C308, U21 with R306/R307/C309, U12 YAT-3A+, F1c U50 with R308, F1d U51), MC1630 footprint, symbols in fmcw3.lib, MPN/Manufacturer/LCSC fields; 2rx rows in final_parts.csv; tests follow
- 56171d5 par-12 step 7: tests/test_par03_changes.py checks the headless netlist against the par-04 state (every difference is a row of par03_changes.csv, R19 to C308, U21 pins and divider, U12 pins, APS0650 and MC1630 pads, U50/U51 supervisors)
- 2fbb248 par-12 step 8: ERC on kicad/ passes (errors 1, baseline 1); board-changes rows for L5-L7, Y2 and R19, U21, U12, U50, U51 applied with the fit check and the no-simulation note for Y2 and R19
- ebf6bef par-12 review fix: MC1630 footprint rotated 90 degrees so RF-IN faces R11 and RF-OUT faces C300 at U12's board rotation (step 2); test checks the orientation; board-changes U12 row names the 0.75 mm move
Notes:
- Review fix (2026-12-02): the MC1630 footprint (kicad/ and kicad-1rx/, byte-identical) is rotated 90 degrees so the rows run along X: RF-IN pin 2 at local (+0.95, 0), RF-OUT pin 5 at (-0.95, 0), as the PAT1220 pads. At U12's board rotation 180 (origin 176.11, 74.2) pin 2 faces R11 (x 173.17) and pin 5 faces C300 (x 177.45). Origin stays at the body centre. Commit: see git log, subject "par-12 review fix: MC1630 footprint rotated 90 degrees ...".
- Step 9 hand-off for the user (placement and routing are yours):
- In kicad/ run Update PCB from Schematic.
- Move U12 0.75 mm west (otherwise RF-OUT lands on C300 pad 1), then nudge R11 about 0.04 mm west and C300 about 0.01 mm east for 0.10 mm pad gaps (about 0.34 mm in total for clear courtyards).
- Move C98 2.02 mm east and C89 0.26 mm west for U21 (leads along Y, rotation 180 recommended).
- Reconnect the L5-L7 track ends and refill the zones.
- Place U50 and U51: one can go top at (98.0, 69.0), or both bottom at (115.15, 83.10) and (114.60, 85.00).
- After Update PCB removes R19, the par-13 board_Y2 figure refs need R19 changed to C308.
Verify: Verify passed: run_checks kicad/ PASS (ERC 1/1, DRC 4/4); run_checks --project kicad-1rx PASS; bom.py --offline --check exit 0 (no placed part without MPN, nothing deferred); test_par03_changes 10 passed; full suite 479 passed, 10 skipped
Independent review: Independent review (friday:verifier): own netlist exports at 5ee958d and HEAD differ only by par03_changes.csv rows; no other schematic edit; kicad-1rx only the two shared footprints; R19->C308 same UUID and nets; U21 pins, divider R306 15k/R307 2k (10.07 V, JLC Basic), CFF; U12, U50, U51 pins; APS0650 and MC1630 dimensions; fields; board-changes rows. One gap (MC1630 rotated 90 degrees from step 2, RF pads would face N/S) fixed in ebf6bef and re-reviewed: rigid rotation, pin 2 faces R11 and pin 5 C300 at rotation 180, test added. Step 9 (Update PCB, placement and routing) is the user's: carried in the notes and Review.

Accepted by user: 2026-12-02 2026-12-02: accepted; U12 moved by hand via kicad_ipc after Update PCB, footprint unchanged; U21 150k/20k (C25755/C25765) and SW1/SW2 B3U-1000P follow in par-17
