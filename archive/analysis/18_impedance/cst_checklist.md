CST Studio Suite Learning Edition: cross-check of the SMA launch and the LO via (optional)
===========================================================================================

rf-02 step 4 runs the two structures in openEMS (`sim_launch.py`, `sim_via.py`, in `fmcw3-sim`), which is the
open, repeatable route. This checklist lets you repeat them in CST as a second opinion. Nothing waits for it
and nothing in the report depends on it. The geometry below is read from the board files
(`data/sim_geometry.json`, written by `sim_geometry.py`); the openEMS inputs are the same numbers.

What the cross-check can and cannot show: both solvers see the same idealised structure (zero-thickness metal,
no solder mask, lossless dielectric, no connector body). Agreement says the openEMS setup is not wrong; it says
nothing about the fab's etch, the mask or the connector. The TDR coupon on the JLC order and the SMA vendor's own
launch data are the checks against the real board.

Common set-up
-------------
1. Units mm, frequency 1 to 10 GHz, 91 points (the solver may sweep 0 to 12 GHz).
2. Materials (JLC06161H-3313, `stackups.yaml`; lossless, JLC publishes no loss tangent): prepreg 3313 0.0994 mm
   Er 4.1 (L1-L2 and L5-L6), core 0.55 mm Er 4.6 (L2-L3 and L4-L5), prepreg 2116 0.1088 mm Er 4.16 (L3-L4).
3. Metal: PEC sheets (zero thickness) at the layer interfaces. Copper thickness and solder mask are left out in
   the openEMS runs; add them only as a separate, labelled variant.
4. Ports: CST has no microstrip port, so use a waveguide port on each line, sized per CST's rule for microstrip
   (width about 5 times the strip, height about 6 times the substrate height, and the whole reference height
   for the 1.3 mm case), and de-embed to the same planes as openEMS (see "Compare" below). Normalise to the
   port's own line impedance (what openEMS reports), not to 50 ohm, or note the difference.
5. Open (add space) boundaries at least a quarter wavelength (about 8 mm in air) from the structure; PEC at
   the lowest plane in the launch case, as in the openEMS model.
6. Check the Learning Edition's mesh-cell limit before meshing; if the model exceeds it, coarsen the lines per
   wavelength (the launch case is 0.7 million cells in openEMS at 0.12 mm, the via case 1.1 million; CST's
   adaptive mesh needs far fewer).

Case 1: SMA launch (U15, P1 and P2 have the same footprint and voids, `launches_equal` in the geometry file)
------------------------------------------------------------------------------------------------------
Local frame: origin at the signal pad centre, x toward the board edge, y across (up as seen from the top), z up
from L5 (z = 0). Interface heights: L5 0, L4 0.550, L3 0.6588, L2 1.2088, L1 (F.Cu) 1.3082 mm.

| Item | Value |
|---|---|
| Input track | F.Cu, 0.17 mm wide, from x = -5.5 to the pad's left edge x = -2.03 |
| Signal pad | F.Cu, x -2.03 to +2.03, y -0.76 to +0.76 (4.06 x 1.52 mm, `fmcw3:CONSMA003.062` pad 1) |
| Ground pads | F.Cu, 4.06 x 1.52 mm, centres at y = +2.54 and y = -2.54 (x -2.03 to +2.03) |
| Ground vias | 12, drill 0.3 mm, at y = +-2.1, x = -1.8, -1.1, -0.4, 0.3, 1.0, 1.7; L1 to L5 |
| L2, L3, L4 | solid planes with one void: x from -2.225 to the board edge (+2.49; in the openEMS model carried to +8.5), y -1.3 to +1.3 |
| L5 | solid plane (the reference under the pad) |
| Board edge | x = +2.49 (the pad ends 0.46 mm before it) |

Ports: 1 on the 0.17 mm track at x = -5.5 (reference L2, 0.0994 mm below); 2 on the pad treated as a line
continued to x = +5.5 with the void carried with it (reference L5, 1.3082 mm below). The connector body and pin
are not modelled in openEMS; if you model them, do it as a separate variant and say so.

Variants run in openEMS: `as_built` (void on L2 to L4) and `no_void` (all inner planes solid, port 2 over L2).

Case 2: LO layer change (F1 and F2 on /LO, B.Cu to F.Cu)
---------------------------------------------------------
Local frame: origin at the via centre, y up as seen from the top, z up from B.Cu (z = 0). Interface heights:
B.Cu 0, L5 0.0994, L4 0.6494, L3 0.7582, L2 1.3082, F.Cu 1.4076 mm.

| Item | F1 | F2 |
|---|---|---|
| Via | drill 0.26 mm, pad 0.55 mm both outer layers, whole board | same |
| Antipad radius L2, L3, L4, L5 | 0.45, 0.55, 0.50, 0.45 mm (square of that half-side in openEMS) | same |
| B.Cu track | 0.17 mm, leaves the via toward +y | 0.17 mm, toward -y |
| F.Cu track | 0.23 mm (to the U26 pad 1), toward +y | 0.17 mm (to the U3 pad), toward +y |
| Return pads of the footprint | two, drill 0.26 mm, at x = +-0.75, y = 0 | same |
| Nearest other ground vias (x, y) | see `lo_vias.F1.nearest_gnd_vias` in `data/sim_geometry.json` | `lo_vias.F2` |

Ports: 1 on the B.Cu track (reference L5, 0.0994 mm), 2 on the F.Cu track (reference L2, 0.0994 mm), each 3.9 mm
from the via on a straight continuation of the track. Variant `F1_no_return_pads` leaves out the two return
pads.

Compare
-------
- Plot S11 and S21 in dB over 1 to 10 GHz and read them at 5.8 GHz and the worst over 5.5 to 6.1 GHz (the VCO
  range plus margin). Reference planes: openEMS measures 1.1 mm (launch) and 0.9 mm (via) in from each port
  plane on the line, then S-parameters against each port's own line impedance, and scales S21 by
  sqrt(Z1 / Z2). Use the same planes or de-embed to the pad edge and the via centre.
- Accept agreement of S11 within about 3 dB where it is below -20 dB (both solvers are noisy there) and within
  1 dB where it is above -15 dB, and the pad-line impedance within 3 ohm; tell me if it is outside that and I
  will look at the openEMS mesh first.
- The openEMS values to compare with are in the next section.

openEMS reference values (from `data/sim_launch.json` and `data/sim_via.json`, summarised in the report)
---------------------------------------------------------------------------------------------------------
At 5.8 GHz; S-parameters against each port's own line impedance; "step only" is the reflection of the plain
impedance step between the two port lines.

| Case | S11 (dB) | S21 (dB) | Port 1 line (ohm) | Port 2 line (ohm) | Step only (dB) |
|---|---|---|---|---|---|
| Launch, as built (void on L2 to L4) | -25.9 | 0.0 | 52.4 | 56.5 | -28.5 |
| Launch, no void (inner planes solid) | -3.5 | -2.6 | 52.3 | 10.5 | -3.5 |
| F1, 0.17 mm B.Cu to 0.23 mm F.Cu, return pads | -20.9 | -0.05 | 54.5 | 44.8 | -20.3 |
| F2, 0.17 mm both layers | -46.5 | -0.006 | 54.4 | 53.6 | -42.7 |
| F1 without the footprint's return pads | -18.5 | -0.10 | 54.5 | 44.8 | -20.2 |

The launch values come from a 0.12 mm mesh (a 0.18 mm mesh gives -25.8 dB, 56.3 ohm). For the launch the zcalc
formula for a zero-thickness 0.17 mm line gives 55.1 ohm and for the 1.52 mm pad over L2 10.6 ohm; the pad over L5
reads 65.8 ohm as a plain microstrip against 56.5 ohm in the simulation (the ground pads beside it lower it).
Differences of a few ohm in the narrow lines between solvers are the strip's two-cell width in the openEMS mesh;
compare S11 minus the step-only value for the via cases.
