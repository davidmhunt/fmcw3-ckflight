# brd-07: layout, RF lines, ERC/DRC triage and the datasheet layout screen
Status: done
Goal: analysis-breadth
Node: any
Deliverable: code
Accept: user
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers layout && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/layout/tests -q
Hardware: none

## Goal
`analysis/layout/`, built from an empty folder, screens the copper of `kicad/fmcw3.kicad_pcb` as it is
today. It holds when the nine evaluations below each have a
result in `coverage.yaml`, `layout.yaml` publishes impedance, effective permittivity and loss per RF
segment, via loss and the 12 V trace inductance, and finding R7 rests on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: nothing. Requirements: REQ-01, REQ-12, REQ-13. Creates: nothing.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| LAY-01 | Schematic against board file: parts with no valid geometry, reported as "no geometry yet" | netlist against `fmcw3.kicad_pcb` | calculation | - |
| LAY-02 | RF line impedance, loss and length per segment on JLC06161H-3313, mask openings included; the board file's own stackup reported as a mismatch | KiCad calculator's line formulas, calibrated to JLC's calculator with and without solder mask; both readings given | calculation | R7† |
| LAY-03 | SMA launches and RF vias | one EM run per structure, modelled and run in this domain; no 3D parameter study | simulation | - |
| LAY-04 | 12 V trace inductance from the bucks to U21 | geometry estimate | calculation | - |
| LAY-05 | ERC and DRC: a disposition per violation type; project rules against JLC limits | report join | datasheet | LY3 |
| LAY-06 | Decoupling per power pin: value and distance | board extraction against datasheet | calculation | LY1 |
| LAY-07 | Exposed-pad vias and land patterns | board extraction against datasheet | calculation | LY2 |
| LAY-08 | Buck switch nodes, distance to RF and IF, ground continuity under RF and IF | board extraction | calculation | - |
| LAY-09 | RX1/RX2 length match, TX-RX and RX-RX connector spacing | board extraction | calculation | - |

† A finding `PLAN.md` names as mandatory depth: it is screened here, stays flagged and cannot be closed in this step.
<!-- evaluations:end -->

## Steps
1. Shared inputs, as new files: `analysis/_shared/stackup.yaml` (JLC06161H-3313, the calculator's widths with
   and without solder mask from `docs/references/jlc-impedance-2026-12-15.md`, and the loss tangent as an
   assumption, since JLC publishes none) and `analysis/_shared/sim/rf/em.py` (openEMS set-up and result
   cache, also for `brd-04`).
2. LAY-01, `models/extract.py`: read the board file headless for tracks, vias, pads, filled zones and mask
   openings. Compare its parts and footprints with the netlist. A part that is missing, or sits on an
   outdated footprint, is listed as "no geometry yet", and every later evaluation that needs it says so.
3. [heavy] LAY-02, `models/lines.py`: impedance, effective permittivity and loss of every segment of every RF net,
   from its width, ground gap, reference layer and mask state. Heavy because: the line formulas and JLC's
   calculator differ by several ohms, and the correction between them has to hold across width, ground gap and
   mask. Report both readings with a tolerance band, JLC's deciding; name every segment whose mask state or
   reference plane is not certain. Report the board file's own stackup as a mismatch.
4. [heavy] LAY-03, `sim/sma_launch.py` and `sim/rf_via.py`: one openEMS run for each distinct SMA launch and RF via
   on the board, from the geometry of step 2, and one coarser mesh of each to show the result has settled.
   Heavy because: ports, mesh and boundaries decide the answer. State that the connector body is not modelled.
5. LAY-04 and LAY-09, `models/inductance.py` and `models/geometry.py`: 12 V trace inductance from the bucks to U21;
   length of RX1 against RX2 as phase; spacing of the TX and RX connectors.
6. LAY-05, `models/rules.py`: join a fresh ERC and DRC run with `dispositions.yaml`. Every violation type gets
   fix, exclude or accept with a reason, and every error is judged on its own, coupler Z1 included. Compare the
   project's design rules with `docs/references/jlc-capabilities-2026-12-15.md`, flag a rule whose limit that file
   calls unpublished or unconfirmed, and list the vias whose size JLC charges extra for.
7. LAY-06 and LAY-07, `models/decoupling.py` and `models/pads.py`: value and distance of the capacitors at every power
   pin; exposed-pad vias and land pattern of every part that has them; each against its datasheet page.
8. LAY-08, `models/placement.py`: size of each buck switch node, its distance to RF and IF copper, and breaks in the
   ground plane under RF and IF lines.
9. Publish `layout.yaml`. Rewrite R7 from the new results; it stays open with a `next_step:`. New findings take
   the `LY` prefix.
10. Cards with a board picture for every evaluation. Then run `./run uv run python tools/analyze.py layout`, and
    look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a result, a limit and the source of that limit. Exception (the user, 2026-12-16): LAY-01, LAY-04 and LAY-08 rows are information only with no limit; each row names the domain that judges it.
- Every RF segment in the board file has an impedance by both readings, and the segments add up to the routed length of each net.
- The line model reproduces JLC's captured widths, with and without mask, within a stated error.
- Every part in the netlist is screened, or listed as "no geometry yet" with the reason.
- Every ERC and DRC violation type in the current run has a disposition, and no row depends on an exact DRC count.
- The EM results come from models and runs in `analysis/layout/`, with the mesh check shown.
- The independent audit traces each number it samples to the board file, a datasheet page, JLC's published data or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/layout/audit.yaml`.

## Review
- Open `reports/cards/layout/` (the PDF): the RF impedance card with both readings, the uncovered segments, and the list of parts with no geometry yet.
- Read the fix, exclude and accept decisions for the ERC and DRC violations, coupler Z1 first, and say which you disagree with.

## Out of scope
- Changing widths, mask, footprints or placement, and the order to the fab: findings only.
- Coupler Z1 as an RF part (`brd-04`), supply ripple (`brd-06`), test access (`brd-12`).
- 3D parameter studies, and parts with no geometry: they are screened again after the Step 6 layout pass.

## Rules
- Start the EM runs as soon as step 4 is written and carry on with the other steps while they run. The domain build reads their cached results and must stay inside its 180 s budget.
- The board file is opened read-only. Nothing under `kicad/` or `checks/` is written, and `checks/run_checks.sh --record` is not run.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/layout/*`
- `./run uv run pytest *`
- `./run --sim python3 analysis/layout/*`
- `./run checks/run_checks.sh`
- `./run --native tools/kicad_ipc.py status`
- `git grep *`
- `cat analysis/*`
- `cat docs/*`
- `cat spec/*`
- `cat runs/*`
- `head analysis/*`
- `head docs/*`
- `head spec/*`
- `head runs/*`
- `ls *`

## Log

### 2026-12-16
Commits:
- d4897a7 brd-07 step 1: shared JLC06161H-3313 stackup and openEMS set-up/result cache
- b49e92b brd-07 step 2: LAY-01 board reader and netlist comparison (no geometry yet list)
- 56343ce brd-07 step 3: LAY-02 line model, both readings per RF piece, board-file stackup mismatch
- e7bf002 brd-07 step 4: LAY-03 openEMS runs of each SMA launch and RF via, with mesh checks
- e7daf61 brd-07 step 5: LAY-04 12 V inductance from the bucks to U21, LAY-09 RX1/RX2 phase and connector spacing
- fa90e15 brd-07 step 6: LAY-05 ERC and DRC dispositions per type and per error, project rules against JLC limits
- 976e672 brd-07 step 7: LAY-06 decoupling per power pin, LAY-07 exposed-pad vias and land patterns, each against a datasheet page
- c378311 brd-07 step 8: LAY-08 buck switch nodes, distance to RF and IF copper, ground-plane breaks under RF and IF lines
- 037c6a3 brd-07 step 9: publish layout.yaml (RF segments, EM transitions, 12 V inductance, RX match, switch nodes, plane breaks); rewrite R7 from the new results
- d923fb8 brd-07 step 10: layout survey rows, 17 cards with a board picture for every evaluation, findings LY1 to LY3
- e37764e brd-07: notes on the four LAY-08 rows that carry no limit (sw_to_rf, sw_to_if, ground_rf, ground_if)
Notes:
- step 3 (LAY-02, models/lines.py): 35 RF nets, 248 pieces; JLC reading decides, formula reading given; build under 3 s.
- Difference from the old rf-02 result: rf-02 read 0.17 mm as 47.1 ohm, with solder mask assumed over the track. The board has drawn F.Mask openings over most RF tracks (R7), and the new screen reads those openings: the 0.17 mm lines are bare and read 49.5 to 49.8 ohm (JLC reading). Only Net-(U1-RFINB) runs under mask or at an opening edge: 46.4 to 46.7 ohm.
- Difference in method: the old model added a width offset to the formula; the new one fits an impedance ratio (linear in width, one with mask, one without) to JLC's printed rows and a same-layer ground factor 1 - a exp(-(g - 0.20)/lam) per side (lam 0.055 mm from the 0.15 and 0.20 mm bare rows). It gives back every printed width within 0.0066 mm (microstrip) and 0.0051 mm (coplanar), at most 0.37 ohm.
- KiCad's grounded-coplanar formula reads 2.9 to 12.3 ohm above JLC at gaps 0.15 to 0.20 mm and rises above the microstrip value from a gap of about 0.12 mm; it does not tend to microstrip as the gap opens, so it cannot carry the JLC correction. Microstrip formula reads 0.9 to 5.6 ohm above JLC (the bigger number with mask, which the formula lacks).
- New, not in the old analysis: the balun-to-mixer legs (0.40 mm, 25 ohm target per leg from the balun's 50 ohm balanced port and the ADL5802's 50 ohm differential inputs) read 28.4 to 29.4 ohm, outside +-10 %, as uncoupled lines; the legs' coupling lowers the odd-mode value and is not modelled.
- Plane voids: under the SMA centre pads (U15, P1, P2) In1 is cut and the nearest fill is In4; at F1/F2 (RF vias on /LO) no plane fill lies under the pieces at all. These pieces read 123 to 135 ohm as lines and are handed to LAY-03's EM runs, not judged as lines.
- extract.py gained MaskOpening.geom (exact stroke, arc, polygon and pad shapes) so the mask test is not a bounding box; the bbox stays the fallback.
- Board-file stackup against JLC06161H-3313: L1-L2 0.1107 mm er 4.5 against 0.0994 mm er 4.1, outer copper 0.0432 against 0.035 mm, core 0.1016 against 0.55 mm; on its own stackup the formula reads 0.17 mm about 0.8 ohm higher (53.0 against 52.2 ohm, bare).
- step 4 (LAY-03, sim/common.py, sim/sma_launch.py, sim/rf_via.py): three distinct SMA launches (P1, P2, U15, all CONSMA003.062) and two distinct RF vias (F1, F2, RF_via footprint on /LO; no board vias on RF nets). Each run on two meshes, plus one plain-line port check per distinct port line on the answer's mesh. 15 stored results in analysis/layout/sim/em/ (about 10 h of openEMS wall time for the stored runs); the domain build only reads them (both readers under 7 s).
- The connector body, centre pin and ground legs are not modelled: port 2 on the pad, carried on past its outer end, stands in for the connector. Stated in the model notes and tested.
- Model: zero-thickness PEC copper, lossless dielectrics, no solder mask, board copper rasterised at 0.05 mm, PML_8 on all faces, two driven runs per structure (full 2x2 S-matrix, power waves), reference planes moved back to the window edges. Gaussian 2.5 to 8.5 GHz (fc 3 GHz: at fc 4.5 GHz the second driven run trapped static charge on the floating signal conductor and never decayed).
- Launch, decided on the `conn` view (port 1 at the feed line's impedance, port 2 at 50 ohm), meshes fine/coarse: P1 S11 -22.9 dB (coarse -23.7), P2 -25.0 (-26.9), U15 -23.7 (-25.3) at 5.8 GHz; settled (d|S11| 0.006 to 0.011, d|S21| <= 0.014 dB, tolerance 0.02 and 0.1 dB). U15's feed from coupler Z1 (pad about 0.9 mm before the launch pad) is not modelled; its carve cleared 554 cells and dropped one ground via.
- RF via, decided on the new `line` view (each port at its line's impedance from the plain-line check on the answer's mesh), meshes finer/fine: F1 S11 -16.6 dB (fine -15.8), S21 -0.10 dB; F2 S11 -14.7 dB (fine -14.5), S21 -0.15 dB; settled (d|S11| 0.015 and 0.006, d|S21| 0.018 and 0.006 dB). Power left (leakage) 0.08 and 0.11 %.
- Why the via has its own mesh pair and view: on fine/coarse F1 moved by 0.034 in |S11| (own view), over the 0.02 tolerance. A finer mesh (detail 0.035 mm, prepreg 6 cells, core 8, 4.7 M cells, 1.3 to 1.9 h a run) showed that the `own` view keeps moving because the impedance a port measures next to a strong reflection shifts with the mesh (F2: 54.2, 56.7, 55.6 ohm on coarse, fine, finer) while the plain lines agree to 0.1 % (57.86 fine, 57.82 finer). Against one fixed reference, F2's |S11| is 0.244 / 0.189 / 0.184 on coarse / fine / finer: coarse is unsettled (0.056), fine to finer settles (0.005). So the via answer is the finer mesh, checked against fine, in the `line` view.
- Also changed for the via in this step: each inner plane's antipad is now cut as the exact circle of its fill (radius from the fill polygons: In1 0.4355, In2 0.5255, In3 0.4755, In4 0.4355 mm), not the raster staircase, with the footprint's ground return pads drawn back over it, and the 1.2 x 1.2 mm around the via meshed at half the window's cell. An earlier fine run with the raster antipads read F1 S11 -16.7 dB (own).
- Port checks (plain line between two ports set up as in the runs): every line S11 below -42 dB (via lines below -52 dB on the finer mesh), |S21| 0.000 dB, except the 1.52 mm launch pad line: +0.095 dB and -2.2 % power balance (zero-thickness wide strip, 70.9 ohm in EM against 67.4 ohm from the formula). That amplitude error bounds the launch's power balance (about -2.0 %) and its S21/S12 asymmetry (0.15 dB): the test allows 0.1 dB plus twice each port's plain-line |S21| error.
- EM line impedances at zero thickness: 0.17 mm over In1 or In4 57.8 ohm (Hjerstad-Jensen 57.5), 0.23 mm over In1 48.3 ohm. These sit above LAY-02's JLC readings (about 50 ohm for 0.17 mm) because the model has no copper thickness and no mask; the `own`/`line` views take that out of the transition answer, the `50` view keeps it.
- Difference from the old rf-02 EM results (not used, noted for the record): old launch S11 -25.9 dB own-normalised with S21 +0.01 dB; old F1 -20.9 dB (coarse -18.9), old F2 -46.6 dB. The new model differs in: two driven runs and power waves instead of one run with voltage ratios; the launch judged with port 2 at 50 ohm; port extensions cleaned of same-layer ground and floating copper, with a whole reference plane; ports 3.5 mm beyond the window; planes from the board's own fills (rasterised) with exact antipads; PML on all faces instead of MUR/PML. The old F2 -46.6 dB is not reproduced by any mesh here (-14.5 to -14.7 dB).
- Limits for the evaluation (later step): CONSMA003.062-G lists VSWR <= 1.2:1 to 6 GHz (about -20.8 dB return loss; datasheet sheet 2, Table I); the fitted CONSMA003.062 (no -G) lists none. No published limit exists for the RF via; one is a user decision.
- step 5 (LAY-04, models/inductance.py): /power/12V is mostly a B.Cu pour (about 600 mm2, 15 k cells at 0.2 mm) with three small F.Cu fills, 40 tracks and the net's vias, not a trace. Method: the net as a network of inductances (strip L = l Z0air/c; pour = mu0 h per square, 0.125 nH on the JLC stack, h 0.0994 mm to In4/In1; via partial self-inductance 0.2 l (ln(4l/d)+1) about 1.3 nH each), effective inductance between pins by conjugate gradient (resistance analogy). No mutual inductance, no fringing on the pour edge; both said in assumptions.
- LAY-04 result (cell 0.2 mm, JLC stack): IN(FB11)-U17 0.46 nH, U17-U18 0.62, U18-U19 0.61, U19-U21 0.98, U17-U21 1.38, U18-U21 1.16, IN-U21 1.42 nH; shortest copper path 14.7 to 60 mm, so 0.024 to 0.058 nH/mm. Mesh 0.4 mm within 4.4 % (worst, IN-U17), others under 2 %. Board-file stackup (0.1107 mm) raises each by about 5 to 8 % (run on the 0.4 mm mesh, against the 0.4 mm JLC run). The pour lies over GND fill on In4 for 97.7 % of the samples (22 mm2 without); the F.Cu fills over In1 for 62 % (16 mm2 without), those cells read low.
- Difference from the old analysis: the old 12 V ladder used one assumed 0.7 nH/mm (swept 0.10 to 0.90). The board reading is 0.024 to 0.058 nH/mm, 12 to 30 times under the old value and 2 to 4 times under its lowest sweep point, because the 12 V copper is a wide pour 0.1 mm above a ground plane. The vias and the pour's squares carry most of each value; the strips (5 nH of edge sum before paralleling) matter little; each pin pair crosses at least one layer change. The reason for the sweep (SNS-02 tune-line spur) therefore sits at its low end. The brd-06 owner reads the number from the hand-over; it is not decided here.
- U21 is on the SOT-23-5 footprint of the earlier LP2985A (pads 1 and 3 on /power/12V), not the HVSSOP-8 of the TPS7A4901 in the netlist: "no geometry yet". The 12 V path ends at those two pads; redo after the layout pass. LMR51420 VIN is pin 3 (ti-lmr51420-datasheet p3, Table 6-1), pin 5 (EN) is tied to 12 V too and not used as a terminal.
- Cost: inductance.analyse() about 20 s (nominal mesh 13 s, coarse 4 s, board stackup on coarse 4 s). Inside the 180 s budget with lines (3 s) and the EM readers (7 s).
- step 5 (LAY-09, models/geometry.py): chains walked from the netlist, copper from lines.analyse() (owner of length and phase): RX1 P1 to U29.19/.20 (the mixer's RF2 pair, as the netlist reads; the balun U27 on /RF1 feeds the RF2 inputs and U28 feeds RF1: crossed against the names, and it is a netlist fact, not a fault), RX2 P2 to U29.22/.23. Each chain: LNA, series C, TRF37A73, series C, balun, series C, mixer.
- LAY-09 result: RX1 27.159 mm, 319.74 deg; RX2 27.153 mm, 319.87 deg; RX1 - RX2 +0.005 mm, -0.13 deg, -0.06 ps at 5.8 GHz (11.8 deg/mm), 0.04 deg of angle-of-arrival at boresight for half-wavelength antennas (assumption). Legs inside one balun pair differ by 0.055 mm / 0.75 deg (RX1) and 0.025 mm / 0.41 deg (RX2). The in-part delays (same parts on both chains), the SMA launch pad copper and the mixer's own channel difference are not counted. No limit on phase match in spec/limits.yaml or spec/targets.yaml: the user sets it.
- Spacing: P1-P2 pitch 13.33 mm (0.258 wavelength in air at 5.8 GHz), U15-P2 13.40 mm (0.259), U15-P1 26.73 mm; copper gaps 6.73, 6.80, 20.13 mm; gap between 6.35 mm bodies (CONSMA003.062 drawing sheet 1, a reading of which dimension is the body) 6.98, 7.05, 20.38 mm. No limit exists; the user decides against the cable plan and the isolation target (the TX-RX isolation is the antennas', per spec/limits.yaml).
- step 7 (LAY-06, models/decoupling.py): 103 power pins of 29 parts (U30 by every non-ground supply pad); caps counted are C parts on the pin's net with the other pin on GND, nominal value, sum within 6 mm; distance is pad centre to pad centre, not the routed length. Verdicts: 33 meets, 6 differs, 56 no_limit, 8 no_geometry (U21 on the SOT-23-5 footprint, U23 pin 6 net differs, U50/U51 not on the board). The datasheets give a value for few parts (LTC2292 0.1 uF at VDD and OVDD, TLV172 0.1 uF, LP5907, FT2232H VREGOUT 3.3 uF, TCXO 0.01-0.1 uF) and a distance for none at a power pin ("as close as possible"); the 1.5 mm limit on LTC2292 p19 is for the REFH-REFL capacitor, not VDD, and is not screened here. U30: DS181 sends the power distribution to UG483, not held, so no limit.
- LAY-06 differs: U29 VPOS has 100n/100p caps, no 10 pF part (ADL5802 p28 evaluation board 0.01 uF in parallel with 10 pF); U17-U19 VIN has 10 uF but no 0.1 uF within 6 mm (LMR51420 p19). SKY65404 U11/U16 VCC: no cap on the pin net; the bypass sits behind the series 0.6 nH L2/L4 (C49/C58, about 2 mm): counted as "behind a series part".
- step 7 (LAY-07, models/pads.py): 13 parts with an exposed pad measured against 67 datasheet rows (40 meets, 23 differs, 4 flag, 11 no_limit; a recommended land pattern is a drawing, `differs` is for the user to judge). flag: U1 ADF4158 EP-to-pad clearance 0.20 mm (sheet p33 asks 0.25) and thermal via drill 0.254 (sheet 0.30 to 0.33); U14 QPA9501 9 vias (sheet p7 draws 25 on a 0.508 grid, EP 2.50 against 2.70); U40 W25Q128JV 4 vias under the exposed pad (sheet p70: avoid vias under the pad), its EP copper 2.4 x 4.1 against the package pad 3.4 x 4.3. HMC431LP4 (land pattern in an application note not held) and ADL5802 have no PCB land rule.
- Reader change in extract.py: Pad gets `function` (pinfunction), `ptype` (pintype) and `form` (the pad shape word). Pad.shape still holds the `at` list (it reads token 4, the shape word is token 3); lines.py uses `shape` only through the circle test in _pad_bbox, so it was left alone; pads.py uses `form`.
- step 9 (publish): analysis/layout/publish.py writes analysis/_shared/handover/layout.yaml (10 quantities: rf_line_segments, rf_stackup_mismatch, rf_transitions, rf_via_loss, v12_trace_inductance, rx_phase_match, buck_switch_nodes, ground_plane_breaks, no_geometry_parts, datasheet_screens); no placeholder, consumes nothing, about 26 s, `--check` recomputes and compares. Not named survey.py on purpose: tools/analyze.py treats a domain with survey.py as populated and would demand sim/survey.json before step 10's cards and coverage exist.
- R7 rewritten from LAY-02 and LAY-03 alone; stays open, severity B, next_step set. Difference from the old R7 (for the audit): old text counted 88 mask strokes and 25 shared endpoints and read 0.17 mm as 50 to 52 ohm uncoated; the new text reads mask state per sample from the openings' exact shapes (82.3 of 115.7 mm bare, 0.9 mm covered, 1.4 mm uncertain, 31.1 mm pad copper) and gives 49.5 to 49.9 ohm bare by JLC's reading, 46.4 to 46.7 where covered or at an edge. Also new: the board-file stackup mismatch, the balun legs outside the band, the EM results.
- No new LY finding added. Candidates found by steps 3 to 8: LY (balun-to-mixer legs 28.4 to 29.4 ohm against 25), U1 ADF4158 EP clearance 0.20 mm and via drill 0.254 mm (sheet p33), U14 QPA9501 9 thermal vias against 25 drawn, U40 W25Q128JV vias under the exposed pad (sheet p70), U29 VPOS lacks the 10 pF of the evaluation board, U17-U19 VIN lacks 0.1 uF within 6 mm. Reason: tools/evaluations.py findings_problems requires every non-closed finding to be owned by one evaluation in spec/evaluations.yaml, which only the user edits; a new open LY row would fail that check. Needs the user to name the owning evaluation (LAY-02 for the legs, LAY-06 and LAY-07 for the rest) before the rows are written.
- step 10: 71 coverage rows (Gap 21, Marginal 1, Information 24, Meets 25), 17 cards, 18 pictures; all pages of layout_cards.pdf (43) and layout_cards_ppt.pdf (68) viewed.
- The board file names two RF nets Net-(C300-Pad1) and Net-(R11-Pad1) (U12 is on another footprint on the board); the schematic netlist calls the same copper Net-(U12-RF-OUT) and Net-(U12-RF-IN). The coverage rows select the netlist names.
- Findings LY1, LY2, LY3 added (severity C, open) for the decoupling, exposed-pad and JLC via items.
- The coverage status of rf_lo and the balun legs excludes pieces in a plane void (LAY-03 judges them); R7 evidence unchanged.
Verify: Verify passed: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers layout && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/layout/tests -q
Independent review: not recorded
Blocked: Two decisions for you. 1. Run the independent 'verifier' audit of the layout domain, which writes analysis/layout/audit.yaml. I can't launch one from this session. Recommendation: run it, then fold any fixes it finds into brd-07 before marking the directive done. 2. Accept that LAY-01, LAY-04, LAY-08 and LAY-09 have no limit, or supply sourced limits. Recommendation: accept the rows as information-only. This needs your explicit sign-off on Acceptance bullet 1, as the user did for PWR-10. If you do want limits, the candidates are an RX1-RX2 phase-match target from the angle-of-arrival requirement, a switch-node-to-RF clearance, and a ground-break length of 0 mm unexplained. Each would need a source you name.

### 2026-12-16
Unblocked: was blocked: Two decisions for you. 1. Run the independent 'verifier' audit of the layout domain, which writes analysis/layout/audit.yaml. I can't launch one from this session. Recommendation: run it, then fold any fixes it finds into brd-07 before marking the directive done. 2. Accept that LAY-01, LAY-04, LAY-08 and LAY-09 have no limit, or supply sourced limits. Recommendation: accept the rows as information-only. This needs your explicit sign-off on Acceptance bullet 1, as the user did for PWR-10. If you do want limits, the candidates are an RX1-RX2 phase-match target from the angle-of-arrival requirement, a switch-node-to-RF clearance, and a ground-break length of 0 mm unexplained. Each would need a source you name.

### 2026-12-16
Commits:
- 054a76b brd-07: unblock
- aae6cde brd-07: audit gaps fixed and the audit record written
- a8412b0 brd-07: RX array pitch and phase match limits (REQ-12, REQ-13), information-only notes, LY1 to LY3 owned
- 73a4f52 brd-07: openEMS figures in cardkit (type: em) and on the five LAY-03 cards
- 1db84a1 brd-07: blocked
- e37764e brd-07: notes on the four LAY-08 rows that carry no limit (sw_to_rf, sw_to_if, ground_rf, ground_if)
- d923fb8 brd-07 step 10: layout survey rows, 17 cards with a board picture for every evaluation, findings LY1 to LY3
- 037c6a3 brd-07 step 9: publish layout.yaml (RF segments, EM transitions, 12 V inductance, RX match, switch nodes, plane breaks); rewrite R7 from the new results
- c378311 brd-07 step 8: LAY-08 buck switch nodes, distance to RF and IF copper, ground-plane breaks under RF and IF lines
- 976e672 brd-07 step 7: LAY-06 decoupling per power pin, LAY-07 exposed-pad vias and land patterns, each against a datasheet page
- fa90e15 brd-07 step 6: LAY-05 ERC and DRC dispositions per type and per error, project rules against JLC limits
- e7daf61 brd-07 step 5: LAY-04 12 V inductance from the bucks to U21, LAY-09 RX1/RX2 phase and connector spacing
- e7bf002 brd-07 step 4: LAY-03 openEMS runs of each SMA launch and RF via, with mesh checks
- 56343ce brd-07 step 3: LAY-02 line model, both readings per RF piece, board-file stackup mismatch
- b49e92b brd-07 step 2: LAY-01 board reader and netlist comparison (no geometry yet list)
- d4897a7 brd-07 step 1: shared JLC06161H-3313 stackup and openEMS set-up/result cache
Notes:
- step 3 (LAY-02, models/lines.py): 35 RF nets, 248 pieces; JLC reading decides, formula reading given; build under 3 s.
- Difference from the old rf-02 result: rf-02 read 0.17 mm as 47.1 ohm, with solder mask assumed over the track. The board has drawn F.Mask openings over most RF tracks (R7), and the new screen reads those openings: the 0.17 mm lines are bare and read 49.5 to 49.8 ohm (JLC reading). Only Net-(U1-RFINB) runs under mask or at an opening edge: 46.4 to 46.7 ohm.
- Difference in method: the old model added a width offset to the formula; the new one fits an impedance ratio (linear in width, one with mask, one without) to JLC's printed rows and a same-layer ground factor 1 - a exp(-(g - 0.20)/lam) per side (lam 0.055 mm from the 0.15 and 0.20 mm bare rows). It gives back every printed width within 0.0066 mm (microstrip) and 0.0051 mm (coplanar), at most 0.37 ohm.
- KiCad's grounded-coplanar formula reads 2.9 to 12.3 ohm above JLC at gaps 0.15 to 0.20 mm and rises above the microstrip value from a gap of about 0.12 mm; it does not tend to microstrip as the gap opens, so it cannot carry the JLC correction. Microstrip formula reads 0.9 to 5.6 ohm above JLC (the bigger number with mask, which the formula lacks).
- New, not in the old analysis: the balun-to-mixer legs (0.40 mm, 25 ohm target per leg from the balun's 50 ohm balanced port and the ADL5802's 50 ohm differential inputs) read 28.4 to 29.4 ohm, outside +-10 %, as uncoupled lines; the legs' coupling lowers the odd-mode value and is not modelled.
- Plane voids: under the SMA centre pads (U15, P1, P2) In1 is cut and the nearest fill is In4; at F1/F2 (RF vias on /LO) no plane fill lies under the pieces at all. These pieces read 123 to 135 ohm as lines and are handed to LAY-03's EM runs, not judged as lines.
- extract.py gained MaskOpening.geom (exact stroke, arc, polygon and pad shapes) so the mask test is not a bounding box; the bbox stays the fallback.
- Board-file stackup against JLC06161H-3313: L1-L2 0.1107 mm er 4.5 against 0.0994 mm er 4.1, outer copper 0.0432 against 0.035 mm, core 0.1016 against 0.55 mm; on its own stackup the formula reads 0.17 mm about 0.8 ohm higher (53.0 against 52.2 ohm, bare).
- step 4 (LAY-03, sim/common.py, sim/sma_launch.py, sim/rf_via.py): three distinct SMA launches (P1, P2, U15, all CONSMA003.062) and two distinct RF vias (F1, F2, RF_via footprint on /LO; no board vias on RF nets). Each run on two meshes, plus one plain-line port check per distinct port line on the answer's mesh. 15 stored results in analysis/layout/sim/em/ (about 10 h of openEMS wall time for the stored runs); the domain build only reads them (both readers under 7 s).
- The connector body, centre pin and ground legs are not modelled: port 2 on the pad, carried on past its outer end, stands in for the connector. Stated in the model notes and tested.
- Model: zero-thickness PEC copper, lossless dielectrics, no solder mask, board copper rasterised at 0.05 mm, PML_8 on all faces, two driven runs per structure (full 2x2 S-matrix, power waves), reference planes moved back to the window edges. Gaussian 2.5 to 8.5 GHz (fc 3 GHz: at fc 4.5 GHz the second driven run trapped static charge on the floating signal conductor and never decayed).
- Launch, decided on the `conn` view (port 1 at the feed line's impedance, port 2 at 50 ohm), meshes fine/coarse: P1 S11 -22.9 dB (coarse -23.7), P2 -25.0 (-26.9), U15 -23.7 (-25.3) at 5.8 GHz; settled (d|S11| 0.006 to 0.011, d|S21| <= 0.014 dB, tolerance 0.02 and 0.1 dB). U15's feed from coupler Z1 (pad about 0.9 mm before the launch pad) is not modelled; its carve cleared 554 cells and dropped one ground via.
- RF via, decided on the new `line` view (each port at its line's impedance from the plain-line check on the answer's mesh), meshes finer/fine: F1 S11 -16.6 dB (fine -15.8), S21 -0.10 dB; F2 S11 -14.7 dB (fine -14.5), S21 -0.15 dB; settled (d|S11| 0.015 and 0.006, d|S21| 0.018 and 0.006 dB). Power left (leakage) 0.08 and 0.11 %.
- Why the via has its own mesh pair and view: on fine/coarse F1 moved by 0.034 in |S11| (own view), over the 0.02 tolerance. A finer mesh (detail 0.035 mm, prepreg 6 cells, core 8, 4.7 M cells, 1.3 to 1.9 h a run) showed that the `own` view keeps moving because the impedance a port measures next to a strong reflection shifts with the mesh (F2: 54.2, 56.7, 55.6 ohm on coarse, fine, finer) while the plain lines agree to 0.1 % (57.86 fine, 57.82 finer). Against one fixed reference, F2's |S11| is 0.244 / 0.189 / 0.184 on coarse / fine / finer: coarse is unsettled (0.056), fine to finer settles (0.005). So the via answer is the finer mesh, checked against fine, in the `line` view.
- Also changed for the via in this step: each inner plane's antipad is now cut as the exact circle of its fill (radius from the fill polygons: In1 0.4355, In2 0.5255, In3 0.4755, In4 0.4355 mm), not the raster staircase, with the footprint's ground return pads drawn back over it, and the 1.2 x 1.2 mm around the via meshed at half the window's cell. An earlier fine run with the raster antipads read F1 S11 -16.7 dB (own).
- Port checks (plain line between two ports set up as in the runs): every line S11 below -42 dB (via lines below -52 dB on the finer mesh), |S21| 0.000 dB, except the 1.52 mm launch pad line: +0.095 dB and -2.2 % power balance (zero-thickness wide strip, 70.9 ohm in EM against 67.4 ohm from the formula). That amplitude error bounds the launch's power balance (about -2.0 %) and its S21/S12 asymmetry (0.15 dB): the test allows 0.1 dB plus twice each port's plain-line |S21| error.
- EM line impedances at zero thickness: 0.17 mm over In1 or In4 57.8 ohm (Hjerstad-Jensen 57.5), 0.23 mm over In1 48.3 ohm. These sit above LAY-02's JLC readings (about 50 ohm for 0.17 mm) because the model has no copper thickness and no mask; the `own`/`line` views take that out of the transition answer, the `50` view keeps it.
- Difference from the old rf-02 EM results (not used, noted for the record): old launch S11 -25.9 dB own-normalised with S21 +0.01 dB; old F1 -20.9 dB (coarse -18.9), old F2 -46.6 dB. The new model differs in: two driven runs and power waves instead of one run with voltage ratios; the launch judged with port 2 at 50 ohm; port extensions cleaned of same-layer ground and floating copper, with a whole reference plane; ports 3.5 mm beyond the window; planes from the board's own fills (rasterised) with exact antipads; PML on all faces instead of MUR/PML. The old F2 -46.6 dB is not reproduced by any mesh here (-14.5 to -14.7 dB).
- Limits for the evaluation (later step): CONSMA003.062-G lists VSWR <= 1.2:1 to 6 GHz (about -20.8 dB return loss; datasheet sheet 2, Table I); the fitted CONSMA003.062 (no -G) lists none. No published limit exists for the RF via; one is a user decision.
- step 5 (LAY-04, models/inductance.py): /power/12V is mostly a B.Cu pour (about 600 mm2, 15 k cells at 0.2 mm) with three small F.Cu fills, 40 tracks and the net's vias, not a trace. Method: the net as a network of inductances (strip L = l Z0air/c; pour = mu0 h per square, 0.125 nH on the JLC stack, h 0.0994 mm to In4/In1; via partial self-inductance 0.2 l (ln(4l/d)+1) about 1.3 nH each), effective inductance between pins by conjugate gradient (resistance analogy). No mutual inductance, no fringing on the pour edge; both said in assumptions.
- LAY-04 result (cell 0.2 mm, JLC stack): IN(FB11)-U17 0.46 nH, U17-U18 0.62, U18-U19 0.61, U19-U21 0.98, U17-U21 1.38, U18-U21 1.16, IN-U21 1.42 nH; shortest copper path 14.7 to 60 mm, so 0.024 to 0.058 nH/mm. Mesh 0.4 mm within 4.4 % (worst, IN-U17), others under 2 %. Board-file stackup (0.1107 mm) raises each by about 5 to 8 % (run on the 0.4 mm mesh, against the 0.4 mm JLC run). The pour lies over GND fill on In4 for 97.7 % of the samples (22 mm2 without); the F.Cu fills over In1 for 62 % (16 mm2 without), those cells read low.
- Difference from the old analysis: the old 12 V ladder used one assumed 0.7 nH/mm (swept 0.10 to 0.90). The board reading is 0.024 to 0.058 nH/mm, 12 to 30 times under the old value and 2 to 4 times under its lowest sweep point, because the 12 V copper is a wide pour 0.1 mm above a ground plane. The vias and the pour's squares carry most of each value; the strips (5 nH of edge sum before paralleling) matter little; each pin pair crosses at least one layer change. The reason for the sweep (SNS-02 tune-line spur) therefore sits at its low end. The brd-06 owner reads the number from the hand-over; it is not decided here.
- U21 is on the SOT-23-5 footprint of the earlier LP2985A (pads 1 and 3 on /power/12V), not the HVSSOP-8 of the TPS7A4901 in the netlist: "no geometry yet". The 12 V path ends at those two pads; redo after the layout pass. LMR51420 VIN is pin 3 (ti-lmr51420-datasheet p3, Table 6-1), pin 5 (EN) is tied to 12 V too and not used as a terminal.
- Cost: inductance.analyse() about 20 s (nominal mesh 13 s, coarse 4 s, board stackup on coarse 4 s). Inside the 180 s budget with lines (3 s) and the EM readers (7 s).
- step 5 (LAY-09, models/geometry.py): chains walked from the netlist, copper from lines.analyse() (owner of length and phase): RX1 P1 to U29.19/.20 (the mixer's RF2 pair, as the netlist reads; the balun U27 on /RF1 feeds the RF2 inputs and U28 feeds RF1: crossed against the names, and it is a netlist fact, not a fault), RX2 P2 to U29.22/.23. Each chain: LNA, series C, TRF37A73, series C, balun, series C, mixer.
- LAY-09 result: RX1 27.159 mm, 319.74 deg; RX2 27.153 mm, 319.87 deg; RX1 - RX2 +0.005 mm, -0.13 deg, -0.06 ps at 5.8 GHz (11.8 deg/mm), 0.04 deg of angle-of-arrival at boresight for half-wavelength antennas (assumption). Legs inside one balun pair differ by 0.055 mm / 0.75 deg (RX1) and 0.025 mm / 0.41 deg (RX2). The in-part delays (same parts on both chains), the SMA launch pad copper and the mixer's own channel difference are not counted. No limit on phase match in spec/limits.yaml or spec/targets.yaml: the user sets it.
- Spacing: P1-P2 pitch 13.33 mm (0.258 wavelength in air at 5.8 GHz), U15-P2 13.40 mm (0.259), U15-P1 26.73 mm; copper gaps 6.73, 6.80, 20.13 mm; gap between 6.35 mm bodies (CONSMA003.062 drawing sheet 1, a reading of which dimension is the body) 6.98, 7.05, 20.38 mm. No limit exists; the user decides against the cable plan and the isolation target (the TX-RX isolation is the antennas', per spec/limits.yaml).
- step 7 (LAY-06, models/decoupling.py): 103 power pins of 29 parts (U30 by every non-ground supply pad); caps counted are C parts on the pin's net with the other pin on GND, nominal value, sum within 6 mm; distance is pad centre to pad centre, not the routed length. Verdicts: 33 meets, 6 differs, 56 no_limit, 8 no_geometry (U21 on the SOT-23-5 footprint, U23 pin 6 net differs, U50/U51 not on the board). The datasheets give a value for few parts (LTC2292 0.1 uF at VDD and OVDD, TLV172 0.1 uF, LP5907, FT2232H VREGOUT 3.3 uF, TCXO 0.01-0.1 uF) and a distance for none at a power pin ("as close as possible"); the 1.5 mm limit on LTC2292 p19 is for the REFH-REFL capacitor, not VDD, and is not screened here. U30: DS181 sends the power distribution to UG483, not held, so no limit.
- LAY-06 differs: U29 VPOS has 100n/100p caps, no 10 pF part (ADL5802 p28 evaluation board 0.01 uF in parallel with 10 pF); U17-U19 VIN has 10 uF but no 0.1 uF within 6 mm (LMR51420 p19). SKY65404 U11/U16 VCC: no cap on the pin net; the bypass sits behind the series 0.6 nH L2/L4 (C49/C58, about 2 mm): counted as "behind a series part".
- step 7 (LAY-07, models/pads.py): 13 parts with an exposed pad measured against 67 datasheet rows (40 meets, 23 differs, 4 flag, 11 no_limit; a recommended land pattern is a drawing, `differs` is for the user to judge). flag: U1 ADF4158 EP-to-pad clearance 0.20 mm (sheet p33 asks 0.25) and thermal via drill 0.254 (sheet 0.30 to 0.33); U14 QPA9501 9 vias (sheet p7 draws 25 on a 0.508 grid, EP 2.50 against 2.70); U40 W25Q128JV 4 vias under the exposed pad (sheet p70: avoid vias under the pad), its EP copper 2.4 x 4.1 against the package pad 3.4 x 4.3. HMC431LP4 (land pattern in an application note not held) and ADL5802 have no PCB land rule.
- Reader change in extract.py: Pad gets `function` (pinfunction), `ptype` (pintype) and `form` (the pad shape word). Pad.shape still holds the `at` list (it reads token 4, the shape word is token 3); lines.py uses `shape` only through the circle test in _pad_bbox, so it was left alone; pads.py uses `form`.
- step 9 (publish): analysis/layout/publish.py writes analysis/_shared/handover/layout.yaml (10 quantities: rf_line_segments, rf_stackup_mismatch, rf_transitions, rf_via_loss, v12_trace_inductance, rx_phase_match, buck_switch_nodes, ground_plane_breaks, no_geometry_parts, datasheet_screens); no placeholder, consumes nothing, about 26 s, `--check` recomputes and compares. Not named survey.py on purpose: tools/analyze.py treats a domain with survey.py as populated and would demand sim/survey.json before step 10's cards and coverage exist.
- R7 rewritten from LAY-02 and LAY-03 alone; stays open, severity B, next_step set. Difference from the old R7 (for the audit): old text counted 88 mask strokes and 25 shared endpoints and read 0.17 mm as 50 to 52 ohm uncoated; the new text reads mask state per sample from the openings' exact shapes (82.3 of 115.7 mm bare, 0.9 mm covered, 1.4 mm uncertain, 31.1 mm pad copper) and gives 49.5 to 49.9 ohm bare by JLC's reading, 46.4 to 46.7 where covered or at an edge. Also new: the board-file stackup mismatch, the balun legs outside the band, the EM results.
- No new LY finding added. Candidates found by steps 3 to 8: LY (balun-to-mixer legs 28.4 to 29.4 ohm against 25), U1 ADF4158 EP clearance 0.20 mm and via drill 0.254 mm (sheet p33), U14 QPA9501 9 thermal vias against 25 drawn, U40 W25Q128JV vias under the exposed pad (sheet p70), U29 VPOS lacks the 10 pF of the evaluation board, U17-U19 VIN lacks 0.1 uF within 6 mm. Reason: tools/evaluations.py findings_problems requires every non-closed finding to be owned by one evaluation in spec/evaluations.yaml, which only the user edits; a new open LY row would fail that check. Needs the user to name the owning evaluation (LAY-02 for the legs, LAY-06 and LAY-07 for the rest) before the rows are written.
- step 10: 71 coverage rows (Gap 21, Marginal 1, Information 24, Meets 25), 17 cards, 18 pictures; all pages of layout_cards.pdf (43) and layout_cards_ppt.pdf (68) viewed.
- The board file names two RF nets Net-(C300-Pad1) and Net-(R11-Pad1) (U12 is on another footprint on the board); the schematic netlist calls the same copper Net-(U12-RF-OUT) and Net-(U12-RF-IN). The coverage rows select the netlist names.
- Findings LY1, LY2, LY3 added (severity C, open) for the decoupling, exposed-pad and JLC via items.
- The coverage status of rf_lo and the balun legs excludes pieces in a plane void (LAY-03 judges them); R7 evidence unchanged.
- For brd-11: the RX pitch is now a user requirement (REQ-12, lambda/4 at 5.8 GHz +-5 %, 12.28 to 13.57 mm; the board has 13.33 mm). Check antenna fit at that pitch (5.8 GHz antennas are often 12 to 16 mm wide) and SMA plug and wrench clearance (hex about 8 mm across flats, about 5 mm between plugs at a 13.33 mm pitch).
Verify: PASS: analyze.py --check --breadth-only --strict-numbers layout and pytest (160 passed); full tests/ 858 passed, 22 skipped, 2026-12-16
Independent review: Independent verifier audit (docs/analysis-rubric.md): LAY-01..LAY-09 traced to the board file, netlist, datasheets and stored openEMS results; two must-fix gaps (stale LAY-09 limit note in the handover, spec files missing from freshness) and two minor gaps (R19 board-only part counted, mesh label) fixed in aae6cde; recorded in analysis/layout/audit.yaml. User decisions 2026-12-16: LAY-01/04/08 information only; REQ-12 RX pitch lambda/4 +-5 % and REQ-13 RX phase match <= 2 deg added; openEMS structure and response figures added to cardkit (type em).

Accepted by user: 2026-12-16
