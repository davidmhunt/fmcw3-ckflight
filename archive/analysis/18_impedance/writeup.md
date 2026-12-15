---
title: "Transmission-line impedance of the FMCW radar boards, from the layout and JLC's 6-layer stackup (rf-02)"
---

# 1. Answer first

This report reads every RF trace segment of both boards from the board files (`kicad/fmcw3.kicad_pcb`, the 2-RX board, and `kicad-1rx/fmcw3_1rx.kicad_pcb`, the 1-RX board), computes its impedance at {{fact:freq_ghz}} GHz on JLCPCB's 6-layer stackup JLC06161H-3313, and flags what is outside 50 ohm plus or minus {{fact:tol_pct}} percent (25 ohm per leg on the balanced pairs). Nothing under `kicad/` or `kicad-1rx/` was changed. Every finding says which board it applies to; where the two boards read the same it says so.

{{fact:answer_md}}

**What you do next:** decide the six items of section 11 (the first two are the width questions), and open the board images of section 7 in the KiCad GUI to compare two flagged segments with the board (section 13 gives the commands that select each flagged net). The recommended widths for the layouts that are still to be drawn (U12, the 1-RX TDK pairs) are in section 9.

# 2. What was analysed

Both boards, top view, with every RF net coloured by its reading. The image of each side was made with `kicad-cli pcb export svg` (one copper layer with its silkscreen and the board edge), turned into a bitmap with LibreOffice and Ghostscript, and the segments drawn on top from the board file. The nets are those of the rf-01 chain files (`analysis/33_rf_chain/chain.yaml`, `chain_1rx.yaml`): the TX chain from the VCO, the LO path, the PLL feed, both receive paths and the balun-to-mixer pairs.

{{fact:board_figs_md}}

The 2-RX board has {{fact:nets_2rx}} RF nets with {{fact:segments_2rx}} track segments ({{fact:rows_2rx}} rows after the segments are split where the plane under them is void). The 1-RX board has {{fact:nets_1rx}} nets listed; {{fact:not_fitted_1rx}} of them belong to receive chain 2 and are **not fitted** on the 1-RX board (`parts/rx1_changes.csv`), so they are computed and never flagged. The board files are not in step with the schematics at two places: U12 is still the old three-pad footprint (the YAT-3A+ with MC1630 pads is a pending layout change) and the 1-RX board still carries the Johanson baluns where the TDK HHM1907B1 will go. Those segments are reported as they are today and labelled "changes in layout", with the target width for the layout.

# 3. JLC stackup and calculator

**How the JLC values were generated.** On {{fact:captured}} the JLC impedance calculator (https://jlcpcb.com/pcb-impedance-calculator, no login) was opened in a normal browser session and set to the inputs below. One row at a time (type, target impedance, signal layer L1, bottom reference L2, gap) was entered, Calculate pressed and the width read from the tab for JLC06161H-3313 (Standard), the stackup the calculator marks as recommended (lowest cost, quickest turn). The other tabs (3313A to F, 7628, 2116 and 1080 variants) are special-order stackups and were not used. The capture is in `docs/references/jlc-impedance-2026-12-02.md`, copied into `stackups.yaml`. Re-capture it if JLC changes its stackups before the order.

**Inputs.** Rigid, 6 layers, 1.6 mm, outer copper 1 oz, inner copper 0.5 oz, unit mm; signal layer L1, top reference none, bottom reference L2; the results are for the tab JLC06161H-3313 (finished thickness 1.54 mm plus or minus 10 percent).

**The recommended stackup, JLC06161H-3313, as the calculator printed it:**

{{fact:layers_md}}

**How it was checked against JLC's published 6-layer stackup.** The stackup the calculator printed was compared, layer by layer, with the table on https://jlcpcb.com/impedance (6-layer, 1.6 mm, outer 1 oz, inner 0.5 oz, "JLC06161H-3313 Stackup") read the same day. They are identical: copper 0.035 mm, prepreg 3313 0.0994 mm, L2 and L3 core 0.55 mm with 0.0152 mm copper, centre prepreg 2116 0.1088 mm, L4 and L5 core 0.55 mm, prepreg 3313 0.0994 mm, copper 0.035 mm. JLC's "no requirement" (non-impedance) 6-layer stackup on the same page differs only in the centre prepreg (2116 0.1164 mm), so the L1 to L2 and L6 to L5 geometry, which sets the RF impedance of the outer layers, is the same either way.

**The Dk source.** The dielectric constants (prepreg 3313 4.1, 2116 4.16, 7628 4.4, 1080 3.91; core 4.6) and the solder-mask parameters (Er {{fact:mask_er}}, 1.2 mil above the substrate, 0.6 mil above the trace, 1.2 mil between traces) come from the same JLC page, because the calculator does not print them. JLC publishes no loss tangent; 0.02 (KiCad's default) is assumed so the losses can be compared like for like, and it scales the dielectric loss only.

**The board file's own stackup is not JLC's.** The setup block of both board files carries KiCad's default materials (FR4, Er 4.5, loss tangent 0.02, mask 0.01 mm) but hand-entered thicknesses in imperial fab units (copper 0.0432 / 0.0175 mm, prepreg 0.1107 mm to the first inner layer, core 0.1016 mm), most likely upstream's OSH Park stackup; KiCad's own default is 0.035 mm copper with an even dielectric split. No fab has quoted it. It is kept as a second reading (`z_board_file_ohm`):

{{fact:layers_board_md}}

**The cross-check against JLC's calculator.** `zcalc.py` (microstrip after Hammerstad and Jensen with Kirschning and Jansen dispersion, grounded coplanar waveguide by conformal mapping) was run for the same target, gap and stackup as each of the {{fact:cross_rows}} calculator rows, and its width compared with JLC's:

{{fact:crosscheck_md}}

Every row exceeds the 0.01 mm limit: zcalc's widths are larger by {{fact:cross_ms}} mm for the microstrip rows and {{fact:cross_cp}} mm for the coplanar rows. The microstrip offset is close to the copper thickness (0.035 mm), the coplanar offset about twice that: the signature of an etched trapezoid track (JLC reports the top width) and of the solder mask JLC models and zcalc does not. The mask alone does not explain it (matching by permittivity alone would need Er 5.3 against the prepreg's 4.1), and JLC's model is not published, so the split cannot be shown. **JLC's calculator is therefore the reference for the fab-facing widths**, since JLC builds and tests to it, and the tables of this report read zcalc plus that offset (`z_jlc_ohm`; it reproduces JLC's 50 ohm rows to 0.5 ohm). zcalc alone and the board-file stackup are in the data files.

**What this does not show.** JLC's calculator model is not published, so the cross-check compares an independent formula with it and proves neither; the offset is calibrated at 50 ohm, so below 45 ohm (the 25 ohm legs, the 0.23 mm necks) it is an extrapolation. The calculator's own screen was not re-driven for the report. The controlled-impedance order itself (JLC's TDR coupon) is the final check.

# 4. The formulas and their tests

The impedance is computed by `zcalc.py` and checked against reference values that are named here (tests in `tests/test_zcalc.py`; the KiCad numbers come from compiling KiCad 10.0.5's own `microstrip.cpp` and `coplanar.cpp`, unmodified copies in `docs/references/files/`, against small stub headers; the calculator window itself was not driven):

{{fact:formulas_md}}

The three KiCad cases the directive names are 0.17 mm microstrip on the JLC 3313 prepreg, 0.40 mm microstrip on the board-file stackup, and 0.15 mm track with 0.20 mm gap on grounded coplanar waveguide on 3313 (`KICAD_CASES` in `zcalc.py`); the two other KiCad rows (a thin microstrip at 1 GHz, and Mini-Circuits' RO4350B coplanar board) are extra checks. The grounded-CPW model assumes magnetic walls at the gap edges: for gaps well above the dielectric height it gives about 20 percent more than a microstrip would, so it is used below 0.25 mm gap and the microstrip formula above (JLC's own rows agree: 0.1494 mm at 0.25, 0.30 and 0.50 mm gap).

# 5. Impedance of every RF net

How a segment is read (`impedance.py`): the model is chosen per side of the track by the measured median gap to same-layer ground (coplanar below 0.25 mm, microstrip otherwise); where the plane under the track (In1.Cu under F.Cu, In4.Cu under B.Cu) is void the segment is cut there and the piece read over the next plane that is ground, or marked as the layer-change via region (judged by the openEMS run instead of a formula); a track drawn over an SMA pad is cut at the pad's edge. The loss and the length in guided wavelengths are for the track as drawn. A piece is flagged when it reads outside the target plus or minus {{fact:tol_pct}} percent, or its reference plane is not the adjacent one; a flagged piece under 0.01 wavelength is a stub (a few hundredths of a millimetre at a pad end) and is listed, not hidden.

{{fact:nets_md}}

Every segment of every net, with its layer, width, length, gaps, reference plane, reading, deviation and length in wavelengths, is listed with the net's board image in section 12.

# 6. Outside 50 ohm plus or minus {{fact:tol_pct}} percent

**2-RX board:** {{fact:out_pieces_2rx}} pieces on {{fact:out_nets_2rx}} nets, and {{fact:stubs_2rx}} stubs under 0.01 wavelength. The length is the sum of the flagged pieces of the net, in millimetres and in guided wavelengths at 5.8 GHz.

{{fact:flagged_2rx_md}}

**1-RX board:** {{fact:out_pieces_1rx}} pieces on {{fact:out_nets_1rx}} nets (the same segments; receive chain 2 is not fitted and is left out here).

{{fact:flagged_1rx_md}}

What the flags are. The 0.40 mm balun-to-mixer legs read {{fact:z040}} ohm against 25 ohm per leg ({{fact:dev040}} percent): each leg is read alone, the coupling between the two legs is not computed, and 0.49 mm gives 25 ohm. The 0.23 mm necks onto pads read about 40 ohm against 50. The three SMA launch pads read {{fact:launch_zformula}} ohm as a formula, which section 8 replaces with the openEMS value. Plain 0.17 mm tracks read {{fact:z017}} ohm and are not flagged.

# 7. Boards and readings by path

Numbers in the images are the nets of the legend on the right; the colours are those of section 2. {{fact:group_note}} Receive chain 2 is not fitted on the 1-RX board.

{{fact:group_figs_md}}

# 8. SMA launch and the LO layer change (openEMS)

For the launch and the via the open and repeatable route was used: openEMS in `fmcw3-sim` (`sim_launch.py`, `sim_via.py`), with the geometry read from both boards by `sim_geometry.py`. The runs model the board side only (zero-thickness metal, lossless dielectric, no solder mask, no connector body); they bound the board-side mismatch and do not predict the connector. A CST Learning Edition cross-check is prepared (`cst_checklist.md`) and optional: nothing waits for it.

{{fact:sims_md}}

The launch pad (4.06 mm by 1.52 mm) has the planes L2 to L4 voided under it, so L5 is its reference; as a formula it reads {{fact:launch_zformula}} ohm, in openEMS {{fact:launch_zpad}} ohm with S11 {{fact:launch_s11}} dB at 5.8 GHz. Without the void the pad would be {{fact:launch_novoid_z}} ohm and S11 {{fact:launch_novoid_s11}} dB: the void is what makes it work and must stay. U15, P1 and P2 have the same footprint and voids, and the 1-RX board's are the same as the 2-RX board's. The LO layer change at via F1 (a 0.17 mm B.Cu track to a 0.23 mm F.Cu track, through-hole via with two return pads 0.75 mm to each side) has S11 {{fact:f1_s11}} dB against {{fact:f1_step}} dB for the width step alone; F2 (0.17 mm both sides) has {{fact:f2_s11}} dB; without the footprint's return pads F1 would be {{fact:f1_nopads_s11}} dB. The via is nearly transparent at 5.8 GHz.

# 9. U12, the balun pairs, and the recommendation for the layouts

**U12 (Mini-Circuits YAT-3A+, MC1630 pads 0.30 mm wide), both boards.**

{{fact:u12_md}}

**Baluns.** The mixer inputs are internally matched and AC-coupled (adi-adl5802-datasheet pin table), so no DC feed is needed. The 2-RX Johanson pair (0.4 mm legs, 25 ohm per leg) and the 1-RX TDK pair are compared with each balun's 50 ohm nominal balanced impedance:

{{fact:balun_md}}

**Recommendation: stackup and width changes.** The stackup is JLC06161H-3313, JLC's standard 6-layer board. No width change is needed on the routed boards; the widths to use where a layout is redrawn are:

{{fact:rec_md}}

# 10. Text to give the fab for controlled impedance

{{fact:fab_md}}

# 11. Open decisions and your next actions

{{fact:decisions_md}}

Your next actions: decide 1 to 6. The CST cross-check is optional. Nothing here is a schematic or layout change; the layout changes are yours (par-15, the U12 and TDK layouts).

# 12. Every RF net: board image and every segment

One section per net, in the order of the groups of section 7: the image of the net on the 2-RX board and the table of all its rows on that board; where the 1-RX board reads differently its rows follow.

{{fact:net_sections_md}}

# 13. Follow along in KiCad

When the project is open in KiCad (`./run --native tools/kicad_ipc.py status` prints `ipc`; with the Schematic Editor closed), `tools/kicad_ipc.py show` selects a net in the PCB Editor so you can compare it with the image. The nets that have a flagged piece, one command per net (also in `build/ipc_show.txt`):

{{fact:follow_md}}

Probe, to check a row: the width and layer in the KiCad properties panel; the gap against the zone clearance (0.26 mm on the 2-RX board's `/RF1`).

# 14. How to reproduce and known gaps

Rebuild this report and deck: `./run tools/build_report.py analysis/18_impedance`. The model behind the numbers (extractor, formulas, stackups, per-segment impedance, the two openEMS runs) and every step with its command are in `analysis/18_impedance/README.md`; the tests are `./run uv run pytest tests/test_impedance.py tests/test_impedance_report.py -q`. Inputs: the two board files, the rf-01 chain files, `docs/references/jlc-impedance-2026-12-02.md`, KiCad's calculator source, the datasheets named in the tables.

Known gaps: JLC's calculator model is unpublished, so the cross-check compares and does not prove, and its screen was not re-driven; the JLC reading is calibrated at 50 ohm and extrapolates below 45 ohm. Coplanar readings carry the model's own error (zcalc reads Mini-Circuits' 50 ohm test board as 57 ohm, about 15 percent high). Each leg of a balanced pair is read alone; the odd-mode impedance is not computed. The openEMS runs are board-side only, one mesh pair, and the via runs end at 80000 time steps without reaching the energy stopping criterion (the power balance is under 1 percent). CST was not run. The board files have not been updated from the schematics (U12 and the 1-RX baluns), so those segments are reported as they are today and must be read again after the layouts.
