# 18_impedance: runbook

The impedance of every RF trace segment, from the geometry in the board file and the JLCPCB 6-layer
stackups (rf-02). This runbook covers steps 1 to 5: the extractor, the formulas (`zcalc.py`), the stackups,
the per-segment impedance and loss (`impedance.py`) with the two openEMS runs of the SMA launch and the
LO via, and the report and deck (`figures.py`: annotated board images, the impedance tables, the
recommendation and the text for the fab).

## Rebuild everything

The report and deck, from the committed data files (about 30 seconds; the images are cached in `build/geom/`):

```
./run tools/build_report.py analysis/18_impedance
```

The data files themselves (each step below says what it reads; the openEMS runs take minutes):

```
./run uv run python analysis/18_impedance/extract.py
./run uv run python analysis/18_impedance/extract.py --project kicad-1rx
./run uv run python analysis/18_impedance/stackups.py
./run uv run python analysis/18_impedance/sim_geometry.py
./run --sim python3 analysis/18_impedance/sim_launch.py
./run --sim python3 analysis/18_impedance/sim_via.py
./run uv run python analysis/18_impedance/impedance.py
```

The extractor reads the board file (never writes it; KiCad need not be closed, nothing is opened) and writes
`data/extract_2rx.json` and `data/segments_2rx.csv` (`extract_1rx.json`, `segments_1rx.csv` for
`kicad-1rx`). About 10 seconds each, no simulator. The output has no timestamp, so a rerun on the same
board file gives the same bytes. `sim_geometry.py` (a few seconds) reads the geometry the simulations need.
The two openEMS runs write `data/sim_launch.json` (three cases, about 2 minutes) and `data/sim_via.json` (four
cases, about 10 minutes; both take `--variant` or `--case` to run one case, `--out` for another result file, and
`--work` for the scratch directory under `runs/`, which is untracked; openEMS changes the working directory, so
give absolute paths or let the script resolve them). `impedance.py` (about 10 seconds) needs the extract and, for
its launch and via lines, the two simulation files (without them it runs and leaves those lines out).
The report and deck build (`./run tools/build_report.py analysis/18_impedance`) runs `figures.py` first: it reads
those data files and the two board files (read only), draws the images, writes `deck.yaml` and the text blocks of
`writeup.md`, then builds `reports/18_impedance.pdf`, `.pptx` and `_ppt.pdf` (gitignored). The deck needs
`reports/templates/CPSL@Duke_Template.pptx` (not committed; keep a copy at that path).

## Simulations and models

Formulas (step 2, `zcalc.py`; no simulator). `./run uv run python analysis/18_impedance/zcalc.py` prints the
three comparison cases. The functions, in mm, Hz and S/m:

- `microstrip(w, h, er, t, freq, tand, sigma, rough)`: Hammerstad and Jensen (1980) quasi-static Z0 and
  eps_eff with strip thickness, Kirschning and Jansen dispersion, conductor and dielectric loss in dB/m. This is
  the model of KiCad 10.0.5's PCB calculator (`docs/references/files/kicad-10.0.5-microstrip-calcs.cpp`).
- `cpw(w, s, h, er, t, freq, tand, sigma, back_metal=True)`: grounded coplanar waveguide (track, gap `s` to
  same-layer ground on both sides, plane below), conformal mapping with thickness correction and dispersion, as
  KiCad's `coplanar.cpp` (`docs/references/files/kicad-10.0.5-coplanar.cpp`); `back_metal=False` is the
  textbook CPW without a plane.
- `microstrip_width`, `cpw_width`, `cpw_gap`: the width or gap for a target Z0, by bisection.
- `microstrip_hammerstad_1975`, `microstrip_wheeler_1977`: the published closed forms of the Wikipedia
  Microstrip article (`docs/references/files/wikipedia-microstrip-1356129625.wikitext`), used only as references.
- Solder mask is not modelled; JLC's calculator includes it, and step 3 reports the difference.

Stackups and the JLC cross-check (step 3, `stackups.yaml`, `stackups.py`; no simulator).
`./run uv run python analysis/18_impedance/stackups.py` prints the table and writes `data/jlc_crosscheck.csv`
and `.json`. `stackups.yaml` holds two stackups: `board_file` (the setup block of both board files, which has
KiCad's default materials, Er 4.5, loss tangent 0.02, but hand-entered imperial thicknesses, most likely upstream's
OSH Park stackup; not a fab quote) and `jlc06161h_3313` (JLC's
standard 6-layer 1.6 mm stackup, layers, Dk and solder mask from `docs/references/jlc-impedance-2026-12-02.md`,
captured 2026-12-02, with all eight calculator rows). No other JLC stackup is needed: the others are
special-order, and the outer-layer geometry (0.0994 mm, Er 4.1 to the plane below) is the same for the
non-impedance variant. JLC publishes no loss tangent; 0.02 is assumed and flagged `tand_assumed`.
Cross-check, JLC06161H-3313, L1 over L2, 5.8 GHz, copper 0.035 mm: for each JLC row, the width zcalc gives for
the same target, gap and stackup, against JLC's width.

| Row | JLC width (mm) | zcalc width (mm) | Difference (mm) |
|---|---|---|---|
| coplanar 50 ohm, gap 0.15 | 0.1349 | 0.1993 | +0.0644 |
| coplanar 50 ohm, gap 0.20 | 0.1420 | 0.2082 | +0.0662 |
| coplanar 50 ohm, gap 0.25 | 0.1494 | 0.2134 | +0.0640 |
| coplanar 50 ohm, gap 0.30 | 0.1494 | 0.2169 | +0.0675 |
| coplanar 50 ohm, gap 0.50 | 0.1494 | 0.2248 | +0.0754 |
| microstrip 45 ohm | 0.1857 | 0.2207 | +0.0350 |
| microstrip 50 ohm | 0.1509 | 0.1837 | +0.0328 |
| microstrip 55 ohm | 0.1201 | 0.1539 | +0.0338 |

Every row exceeds 0.01 mm. The microstrip offset is near-constant at the copper thickness (0.035 mm), the
coplanar offset about twice that; this is the signature of an etched trapezoid track (JLC reports the top width)
plus the solder mask JLC models and zcalc does not. The mask alone does not explain it (matching by permittivity
alone would need Er 5.3 against the prepreg's 4.1), and JLC's model is not published, so the split cannot be
shown. The 0.30 and 0.50 mm gap rows are the uncoupled rows of JLC's calculator (see the capture). Consequence:
JLC's calculator is the reference for fab-facing widths (JLC builds and tests to it). Read against JLC's rows,
today's 0.17 mm track is about 47.3 ohm (interpolated, `jlc_microstrip_z`; step 3 printed 47.7 here by mistake);
zcalc reads it as 52.2 ohm. Step 4 states both and reports the segments by JLC's reading for the fab; zcalc carries
the losses.

Check against KiCad's calculator: `./run --native sh analysis/18_impedance/kicad_ref/build.sh` (needs g++, which the Docker image lacks, so `--native`) compiles KiCad's own
`microstrip.cpp` and `coplanar.cpp` (unmodified copies, small stub headers in `kicad_ref/`) and prints Z0,
eps_eff and the two losses for the three cases (`KICAD_CASES` in `zcalc.py`: 0.17 mm microstrip on the JLC 3313
prepreg, 0.40 mm on the board-file stackup, 0.15 mm / 0.20 mm gap grounded CPW on 3313) plus two more. These
numbers are in `tests/test_zcalc.py` and `zcalc.py` agrees to 1e-5. The calculator GUI itself was not driven
(no display for the agent). To read it by hand: KiCad, Tools, PCB Calculator, TransLine tab, Microstrip (or
Coplanar waveguide with ground plane), enter the same inputs (Er 4.1, tan d 0.02, copper conductivity 5.8e7 S/m (resistivity 1.72e-8 ohm m), height 0.0994 mm,
thickness 0.035 mm, frequency 5.8 GHz), press Analyze; the Z0 should read 52.17 ohm for the first case (the
impedance barely depends on the conductivity; the conductor loss does).

Measurement (step 1): `extract.py` measures the layout, it does not simulate. What it measures, per segment of
every RF net (the nets of the rf-01 chain files from the VCO to the mixer inputs: TX, LO, PLL feed, receive
paths 1 and 2, balun to mixer):

- layer, width, length, start and end (arcs are cut into a polyline and flagged);
- the gap from the track edge to same-layer GND copper on each side (left and right of the direction of
  travel on the board image, y down): perpendicular rays every 0.1 mm to the edges of the filled GND zones,
  GND pads, GND tracks and GND via annuli on that layer, range 3 mm; minimum, median and the share of the
  length with ground in range;
- the reference plane: the nearest copper layer toward the board centre (F.Cu to In1.Cu, B.Cu to In4.Cu), the
  dielectric thickness and Dk between them from the board stackup, the share of the track strip lying on GND
  copper of that layer (unbroken when 99.9 percent or more and no other-net track crosses it) and the
  uncovered intervals along the segment;
- how much of the segment lies inside pads of its own net (a track drawn over an edge-launch pad is the pad);
- stitching: GND vias within 2.5 mm beside each straight run (collinear touching segments joined): count,
  nearest lateral distance and largest spacing along the run, per side;
- the vias and through-hole pads on the net (F1 and F2 on `/LO` are footprints named Via) with their four
  nearest GND vias.

The board file and the schematic are not in step (U12 is still the old three-pad footprint, the 1-RX baluns
the Johanson footprints). The extractor finds each schematic net on the board by the pads of its pins in the
chain file (majority vote) and prints the board net name and a note where it differs.

Impedance and loss per segment (step 4, `impedance.py`; no simulator). One row per segment, split where the adjacent
plane is void under it (`data/impedance_2rx.csv`, `data/impedance_1rx.csv`, columns as in the file header). The
reading, in the order the code applies it:

1. Model per side of the track by the measured median gap to same-layer ground: grounded coplanar waveguide below
   0.25 mm, microstrip otherwise or with no ground in range (JLC's calculator gives 0.1494 mm at 0.25, 0.30 and
   0.50 mm gap and 0.1509 mm as microstrip, so above 0.25 mm the two are one model). The segment's impedance is the
   mean of its two sides.
2. `z_jlc_ohm`, the reading the fab-facing numbers use: zcalc on the track width plus the offset that makes zcalc
   reproduce JLC's calculator rows (0.034 mm microstrip, 0.064 mm coplanar, the step 3 cross-check), JLC06161H-3313,
   5.8 GHz. It reproduces JLC's 50 ohm rows to 0.5 ohm (test). At other impedances the offset is an extrapolation:
   JLC has no 25 ohm row, so the legs of the balanced pairs (`z_jlc_ohm` 28.9 ohm at 0.40 mm) carry that
   uncertainty, which the TDR coupon on the order resolves. `z_zcalc_ohm` is zcalc alone, `z_board_file_ohm` the
   board file's KiCad-default stackup, `z_jlc_min_gap_ohm` reads the nearest ground instead of the median.
3. Where the adjacent plane (In1 under F.Cu, In4 under B.Cu) is not ground copper under the strip the segment is
   cut there. Void pieces are read over the first further plane that is ground there (`reference` says which, the
   height to it is in `impedance_summary.json`), or are `via region` (within 0.9 mm of the LO layer-change via:
   no plane around the barrel; not judged by a formula, the via simulation judges it), or `no plane`. A track drawn
   over an SMA signal pad (U15, P1, P2) is cut at the pad's edge; the part on the pad is `pad (SMA launch)`, read
   as a microstrip of the pad's width (1.52 mm) over L5, because L2, L3 and L4 are void under it (measured by
   `sim_geometry.py`, `voids`).
4. Loss and `lambda_fraction`: zcalc conductor plus dielectric loss at 5.8 GHz for the track as drawn on JLC's
   stackup (loss tangent 0.02, assumed: JLC publishes none) and the segment length over the guided wavelength.
   The loss on the board-file stackup is in `loss_board_file_db` (it comes out the same within a percent: the
   thinner hand-entered dielectric and the higher Dk of KiCad's default material cancel). `negligible` is a flagged piece shorter than
   0.01 wavelength (a stub of hundredths of a millimetre at a pad end): listed, not hidden.
5. Target 50 ohm, or 25 ohm per leg on the balanced nets (`Net-(U26-OUTP)` and the like, the mixer's LO and RF
   pins): the baluns' balanced port is 50 ohm nominal (Johanson 5400BL15B0050001E, TDK HHM1907B1 p.3), 25 ohm per
   leg. A flag is a reading outside the target plus or minus 10 percent, or a reference plane that is not the
   adjacent one. Rows on nets that are not fitted (1-RX, receive chain 2) are computed and never flagged.
6. `layout_label` marks the segments the pending layouts change, reported as they are today: the U12 MC1630 nets on
   both boards, the 1-RX balun pairs at U26 and U27 (the output legs and the 50 ohm input track into pad 1). par-15's
   A2 flexible placement moves C1004 and C225 only (par-15 log), neither on an RF net, so no row carries it. The
   board files still have the old U12 footprint and the Johanson baluns on 1-RX.

`data/pad_necks_<2rx|1rx>.csv`: for every pad a track meets, the pad's width across the track against the track,
the impedance of the pad as a microstrip section of that width, the excess shunt capacitance over the line it
replaces (`l (sqrt(eps_pad) / Z_pad - sqrt(eps_trk) / Z_trk) / c`) and the reflection that capacitance alone gives
at 5.8 GHz (`|S11| = w C Z0 / 2`). An estimate of one pad, not a simulation of the part, and it does not include
the component's own land capacitance.

`data/impedance_summary.json`: per net the length, impedance range and length-weighted mean, loss, the flagged
rows and why; per board the flagged list; the pad necks; `checks` for the LO layer change, the balun-to-mixer legs,
the 50 ohm input track into pad 1, U12 (track, necks, stitching against lambda/20) and the SMA launch with the
simulation summaries; `recommendation` with the widths and gaps the layouts should use and the Mini-Circuits test
board's geometry read on the JLC stackup (0.28 mm track, 0.20 mm gap on RO4350B 0.1676 mm reads 35.8 ohm here, not
50: do not copy it, use 0.142 mm at 0.20 mm gap or 0.15 mm with 0.25 mm gap or more).

openEMS of the SMA launch and the LO via (step 4, `sim_launch.py`, `sim_via.py` in `fmcw3-sim`; the geometry is
read from the board files by `sim_geometry.py` into `data/sim_geometry.json`). Both use JLC06161H-3313's
dielectrics with zero-thickness PEC, lossless dielectric, no solder mask, microstrip ports (S-parameters against
each port's own line impedance, S21 scaled by sqrt(Z1 / Z2)); `sim_common.py` holds the shared parts and repeats
the stackup (the image's Python has no yaml; a test compares it with `stackups.yaml`).

- Launch (`sim_launch.py`): the 0.17 mm track onto the 4.06 x 1.52 mm signal pad of `fmcw3:CONSMA003.062` over the
  voids on L2, L3 and L4 (L5, 1.31 mm below, is the reference), with the two ground pads and their 12 vias. The
  connector body and pin are not modelled: port 2 is a microstrip port on the pad treated as a line continued past
  its end, so S11 is the board-side step only. Cases `as_built`, `no_void` (inner planes solid) and `as_built_coarse`
  (0.18 mm mesh, the sensitivity check). Results at 5.8 GHz: the pad is a 56.5 ohm line (the 0.17 mm track
  52.4 ohm in the same model), S11 = -25.9 dB, S21 = 0.0 dB (the missing power is under 0.5 percent, the
  numerical error); without the void the pad would be a 10.5 ohm line and S11 -3.5 dB; the 0.18 mm mesh gives the
  same to 0.02 dB. The formula reads the same pad as 65.5 ohm (microstrip of the pad width over L5, no ground pads
  beside it), 9 ohm above the simulation, which is why the launch rows carry the simulated value in `z_sim_ohm`.
  U15, P1 and P2 have the same footprint and voids (within 0.1 mm, `launches_equal`); the 1-RX board's are the
  same as the 2-RX board's. The BAT Wireless BWSMA-KE-P001 that rx1-071/072 offer as a swap has a different pad
  pattern that is not in the board file: rerun `sim_launch.py` with its land pattern (datasheet p.4 and p.6) if
  that option is taken.
- LO via (`sim_via.py`): F1 and F2 on `/LO`, each a drill 0.26 mm, pad 0.55 mm through-hole of the `Via` footprint
  through the whole board, the measured antipads on L2 to L5, the footprint's two return pads 0.75 mm to each side
  and the ground vias within 2.2 mm, with a microstrip port on each of the B.Cu and F.Cu tracks. Cases `F1`, `F2`,
  `F1_no_return_pads` (the footprint's two return pads left out) and `F1_coarse` (0.18 mm mesh). `summary` also
  holds `s11_step_only_db`, the reflection of the plain impedance step between the two tracks (F1 joins a 0.17 mm
  B.Cu track to a 0.23 mm F.Cu one), so that what the via adds is the difference. Results at 5.8 GHz, 1 to 10 GHz
  nearly flat: F1 S11 -20.9 dB against -20.3 dB for the step alone, S21 -0.05 dB; F2 (0.17 mm on both layers) S11
  -46.5 dB, S21 -0.006 dB; F1 without the return pads S11 -18.5 dB (1.8 dB worse than the step alone), S21 -0.10 dB;
  the 0.18 mm mesh gives the same via contribution to 0.1 dB (its 0.23 mm port impedance moves from 44.8 to 43.0 ohm,
  which moves the absolute S11 by 2 dB, so judge the via by the difference to the step). Power left (leakage into the
  plane cavities plus numerical error) is 0.2 percent (F1), 0.1 (F2), 0.9 (no return pads). At this idealisation the
  through-hole via, 1.5 mm long with antipads of 0.45 to 0.55 mm radius, is a short low-impedance section that is
  nearly transparent at 5.8 GHz; the footprint's return pads 0.75 mm to each side are what keeps it so. The
  energy in these runs does not reach the -40 dB stopping criterion (the cause was not isolated; the launch runs do
  reach it) and each ends at 80000 timesteps; the power balance above is the check that the S-parameters are complete.

Open in a GUI. The image has no openEMS viewer, so no GUI mode of `./run` opens these runs. The geometry the
runs use is written as CSXCAD XML to `sim/launch_as_built.xml`, `sim/launch_no_void.xml` and
`sim/via_<case>.xml`; AppCSXCAD (part of openEMS, install on the host) opens them: `AppCSXCAD
analysis/18_impedance/sim/launch_as_built.xml`; probe the metal sheets at L1 and L5, the void in L2 to L4, and the
two ports. The S-parameter curves are in the JSON files (`curves`: frequency, S11, S21, power left, per case).
The same structures for CST's Learning Edition, with a checklist and the openEMS values to compare against, are in
`cst_checklist.md` (optional; nothing waits for it).

Annotated board images (step 5, `board_images.py`, `figures.py`; no simulator). The background of every image is the
board as KiCad draws it: `kicad-cli pcb export svg --mode-single --page-size-mode 2 --black-and-white` with the
layers `F.Cu,F.SilkS,Edge.Cuts` (or the `B.` pair), so the page is the board area. The tool image has no SVG
rasteriser, so LibreOffice turns the SVG into a PDF and Ghostscript into a grey PNG (800 dpi); the pixel to
millimetre mapping is the board-edge bounding box read from the board file, checked against the SVG's own size
(the build stops if they differ by more than 0.4 mm), and a test finds the U15 pad and the F1 drill in the right
pixels. On top, matplotlib draws every segment of the extract at its true width (at least 1.6 pt) in the colour of its
reading: green inside 50 ohm plus or minus 10 percent (25 ohm per leg on balanced nets), red outside, amber a stub
under 0.01 wavelength, blue the via region, grey not fitted; a number marks each net, the legend gives the reading, the
refdes of the pads are labelled. A track on the other layer is a thin dashed ghost so the LO can be followed through
F1 and F2. One image per path (TX and PLL feed, LO, receive path 1, receive path 2; the 1-RX board gets its own image of
a path only where its segments differ, today none), both whole boards, and one per net for the report (35 nets).
`build/geom/` caches the backgrounds against the board file's modification time; delete it to redraw them.

The deck's tables and the report's text blocks come from `report_data.py` (the tables, the facts, the answer, the fab
text, the decisions), `deck_gen.py` (the slide list) and `writeup_gen.py` (the markdown blocks `writeup.md` names with
`{{fact:KEY}}`); no number in them is typed by hand: each is read from the CSV and JSON of `data/`, `stackups.yaml`
or, for the formula checks, `tests/test_zcalc.py`. Edit those, never `deck.yaml`.

To follow a net on the board in KiCad: `./run --native tools/kicad_ipc.py show --pcb --nets 'Net-(U11-RF_IN)'` selects it when the
project is open (`./run --native tools/kicad_ipc.py status` prints `ipc`; see `docs/kicad-ipc.md`). Every flagged net has
its command in `build/ipc_show.txt` and in the report's section "Follow along in KiCad". Probe, to check a row: the width
and layer against the track in the KiCad properties panel; the gap against the zone clearance (0.26 mm on the 2-RX
board's `/RF1`). Nothing else opens in a GUI.

## Inputs and sources

- `kicad/fmcw3.kicad_pcb` and `kicad-1rx/fmcw3_1rx.kicad_pcb`: segments, arcs, vias, pads, filled zones, the
  stackup of the setup block. The stackup in the file has KiCad's default materials (Dk 4.5) with hand-entered
  imperial thicknesses (0.1107 mm prepreg to the first inner layer), not KiCad's default thicknesses; JLC's stackup comes with step 3.
- `analysis/33_rf_chain/chain.yaml` and `chain_1rx.yaml`: which nets are RF and which stage and path each belongs to.
  The 1-RX board lists the nets of receive chain 2 as not fitted (`parts/rx1_changes.csv`).
- `docs/references/files/kicad-10.0.5-microstrip-calcs.cpp`, `kicad-10.0.5-coplanar.cpp`: KiCad's calculator
  source, the model `zcalc.py` follows and the reference for its tests. Hammerstad and Jensen (1980), Kirschning
  and Jansen (1982), Ghione and Naldi (1984) are the papers behind them (cited by KiCad's source; not
  downloaded here).
- `docs/references/jlc-impedance-2026-12-02.md`: JLC's 6-layer stackup and calculator rows (captured 2026-12-02);
  `stackups.yaml` copies them. Re-capture if JLC changes its stackups before the order.
- `tools/project.py`: the project directory to its files.
- Step 5: the data files above, `kicad-cli pcb export svg` on both board files, LibreOffice and Ghostscript (all in the
  `fmcw3-tools` image), `reports/templates/CPSL@Duke_Template.pptx` for the deck, and the reference values of
  `tests/test_zcalc.py` for the formula table.
- `sexpr.py` (here): a dependency-free reader of the KiCad file format.
- `datasheets/files/tdk/hhm1907b1.pdf` p.2 (land pattern: pads 0.30 x 0.35 mm, pitch 0.80 x 0.55 mm) and p.3
  (balanced and unbalanced port 50 ohm nominal); `datasheets/files/johanson/5400bl15b0050001e.pdf` (50 ohm
  balanced, 25 ohm per leg); `datasheets/files/minicircuits/yat-3a.pdf` p.2 (VSWR typ 1.11 to 5 GHz, 1.20 to
  15 GHz, max 1.25 and 1.7) and p.3 (the PL-586 layout: RO4350B 0.0066 in, CPW 0.011 in track, 0.008 in gap, 1/2 oz).
  The RO4350B Dk of 3.66 used to read that board is an assumption (not in the datasheet).
- `parts/rx1_changes.csv` (rx1-067/068 the TDK baluns, rx1-071/072 the SMA option, rx1-077 U12, rx1-022 and
  rx1-037 receive chain 2 not fitted) and `docs/directives/par-15.md` (A2 flexible placement moves C1004 and C225).

## Outputs

- `data/extract_2rx.json`, `data/extract_1rx.json`: per net its board net, status, paths, per-layer length,
  segments (with gap, reference, on-pad share), runs (stitching vias), vias and pads.
- `data/segments_2rx.csv`, `data/segments_1rx.csv`: one row per segment, the headline columns.
- `data/jlc_crosscheck.csv`, `data/jlc_crosscheck.json`: step 3, zcalc against JLC's calculator rows.
- `data/sim_geometry.json`: the SMA launch (U15, P1, P2) and LO via (F1, F2) geometry both boards, for the sims and
  the CST checklist, with the checks that 1-RX equals 2-RX and P1, P2 equal U15.
- `data/sim_launch.json`, `data/sim_via.json`: per openEMS case the setup, a summary (S11, S21 and power left at
  5.8 GHz and worst over 5.5 to 6.1 GHz, the two line impedances) and the curves; `sim/*.xml`: the CSXCAD geometry.
- `data/impedance_2rx.csv`, `data/impedance_1rx.csv`, `data/pad_necks_2rx.csv`, `data/pad_necks_1rx.csv`,
  `data/impedance_summary.json`: step 4, described above.
- `cst_checklist.md`: geometry, set-up and acceptance for a CST Learning Edition cross-check (optional).
- `writeup.md` (the report source), `deck.yaml` (written by `figures.py` through `deck_gen.py`), and the built
  `reports/18_impedance.pdf`, `reports/18_impedance.pptx`, `reports/18_impedance_ppt.pdf` (not committed). The deck
  has 19 slides and the "JLC stackup and calculator" section; the report has the same section and a section per net
  with its image and every segment.
- `build/` (generated, gitignored): `board_2rx.png`, `board_1rx.png`, `group_<tx|lo|rx1|rx2>.png`, `net_<net>.png`,
  the deck's tables (`nets_2rx.csv`, `flagged_2rx.csv`, `sims.csv`, `u12.csv`, `baluns.csv`, `recommendation.csv`,
  `fab_text.csv`, `decisions.csv`, `crosscheck.csv`), `facts.json`, `figures.json`, `ipc_show.txt`, `build/geom/`.

## Tests

- `./run uv run pytest tests/test_zcalc.py -q`: three microstrip and two grounded-CPW cases against KiCad's own
  source (1e-5), a grid of microstrips against Hammerstad 1975 and Wheeler 1977 (1.5 percent), the wide-strip,
  air-line and textbook elliptic CPW hand values, width and gap synthesis round trips, the FR4 50 ohm rule of
  thumb.
- `./run uv run pytest tests/test_stackups.py -q`: the board-file entry equals the setup block of both board
  files, the JLC layers and all eight calculator rows equal the capture, the cross-check lists every row with
  its difference (all above 0.01 mm, explained), the 50 ohm microstrip hand values, the interpolation.
- `./run uv run pytest tests/test_impedance.py -q`: a synthetic board with hand-worked answers (gaps 0.4 and
  0.5 mm, a plane void 4.0 to 4.5 mm, via spacings 2, 4 and 4 mm), the run joiner, an arc length, then both
  real boards: every RF net of the chain is listed, the segments of seven nets against an independent regex
  read of the file, the LO layer change over In4.Cu with F1 and F2, the SMA launch track on its pad over a void
  in In1.Cu, the U12 nets found under their board names, receive chain 2 not fitted on the 1-RX board, and
  deterministic output. Step 4 adds: the JLC reading reproduces JLC's own 50 ohm rows, today's 0.17, 0.15 and
  0.40 mm readings, the height to each plane, the two-sided mean and model choice, the balanced-net targets, pad
  extents on rotated pads, the stitching test against lambda/20, the cut at an SMA pad, and on both real boards:
  every segment covered by its pieces, the plain 0.17 mm tracks at 47 ohm and in tolerance, the 0.40 mm legs at
  29 ohm flagged against 25, the three SMA launch pads read as pads over L5 and flagged, the via regions
  not judged by formula, the 0.23 mm neck into U26, loss and wavelength against zcalc, the layout labels per board
  (and no A2 label), the not-fitted rows never flagged, the U12 pad necks, the committed tables equal to a fresh
  run, the summary's recommendation and checks, the stackup in `sim_common.py` equal to `stackups.yaml`, the
  openEMS results (S11, impedances, mesh sensitivity, energy balance, the void's effect) and, when the `fmcw3-sim`
  image is present, the `as_built` launch run reproduced.
- `./run uv run pytest tests/test_impedance_report.py -q`: step 5. Every net of both boards is in exactly one image
  group; every segment row of the 2-RX board is in the report's net sections; the flagged table accounts for every
  flagged piece of the CSV (count, length, length in wavelengths) on both boards; the headline numbers (0.17 mm at 47.1
  ohm, the legs at 28.9, the launch S11 of -25.9 dB, the 0.15 mm reading, the JLC and leg widths) equal values recomputed
  from the CSV and simulation files; the JLC cross-check lists all eight rows with differences above 0.01 mm; the
  formula table names KiCad 10.0.5 (five cases at 1e-5), Hammerstad 1975 and Wheeler 1977 (under 1.5 percent), the
  textbook CPW and the hand value; the fab text carries the stackup, widths, the TDR coupon and L1 and L6; every
  placeholder of `writeup.md` resolves, the report is ASCII and has the "JLC stackup and calculator" section with its
  points; every flagged net has its `kicad_ipc.py show` command; the deck draws on the template without a text
  overflow, has at most 20 slides, and equals what `deck_gen.py` writes; the background image is registered to the
  board (the U15 pad is copper, the F1 drill is white).

## Known gaps

- The JLC calculator's own model is unpublished; the cross-check compares, it does not prove either side, and
  JLC's TDR coupon on the order is the final check. The calculator GUI was not re-run. The JLC reading is
  calibrated at 50 ohm; below 45 ohm (the 25 ohm legs, the 0.23 mm necks) it extrapolates the same width offset.
- Coplanar impedances carry the model's own error: zcalc reads Mini-Circuits' 50 ohm test board geometry (0.28 / 0.20
  mm on RO4350B 0.1676 mm, Dk 3.66 assumed) as 57 ohm, about 15 percent high, as the magnetic-wall model does for
  gaps near the dielectric height. The JLC offset removes this at the calibrated 50 ohm rows only.
- Each leg of a balanced pair is read alone; the coupling between the two legs (odd-mode impedance) is not computed,
  zcalc has no coupled-line model. The legs at 0.4 mm read 28.9 ohm single; the pair's odd-mode value is lower and
  has not been shown to be 25 ohm.
- The openEMS runs model the board side only: zero-thickness metal, no solder mask, lossless dielectric, no connector
  body or pin, straight continuations of the tracks (the board's turn away), square antipads. Port 2 of the launch
  is a microstrip port on a pad line that is continued past the real pad end. They bound the board-side mismatch,
  they do not predict the connector. The via runs treat L3 and L4 as solid ground planes outside the antipads; the
  board's In2 carries power islands. The sims were run once with one mesh each (launch: two meshes, same to 0.02 dB).
  CST was not run (optional, the checklist is ready).
- The via ports are 3.9 mm from the via on straight lines; the board's B.Cu track bends after 0.375 mm. Energy in the
  via runs does not decay to the -40 dB stopping criterion (cause not isolated); S-parameters come from the 80000
  steps run and the power-balance column (under 1 percent) shows how complete that is. A track that stops short of
  the PML in these runs reflects and spoils S11 (the first trials did); the scripts run the tracks through it.
- The via result is the board-side structure at one mesh pair; the F1 absolute S11 moves by 2 dB between the 0.12 mm
  and 0.18 mm meshes because the 0.23 mm port line is two cells wide, the via's contribution does not.
- The grounded-CPW model assumes magnetic walls at the gap edges: for gaps well above the dielectric height it
  gives about 20 percent more than microstrip would (87 against 73 ohm at w/h = 1). Use it for gaps of the order
  of h; wider than that the microstrip formula applies. KiCad's calculator behaves the same.
- The GUI of KiCad's calculator was not driven; its source was compiled instead (see above).
- Gaps are perpendicular-ray distances to the nearest ground copper on the layer; where a pour edge is not
  parallel to the track the minimum and the median differ and both are reported. Through-hole GND pads are
  not counted as stitching vias, and no GND copper on inner layers is searched for (the reference is the
  adjacent plane only).
- The board file has not been updated from the schematic: U12 (YAT-3A+, par-04) and the 1-RX baluns are still
  the old footprints, so their segments are reported as they are today, to be re-read after the layouts.
- The board images are a bitmap of KiCad's SVG made through LibreOffice and Ghostscript (no SVG library in the image);
  zones are drawn filled as the board file stores them, the clearance moats are the white outlines. A segment is
  coloured by its worst piece, so a segment split at a plane void shows one colour. The images were checked by eye and
  by one pixel test, not against a second renderer.
- `tools/kicad_ipc.py show` was not run for this step: KiCad was closed when the report was built (`status` printed
  `closed`), so the commands in `build/ipc_show.txt` are generated but were not driven live. Run them with the project
  open to follow each flagged net; the Review step compares two flagged segments with the board.
- The report's per-net sections show the 2-RX rows; on the 1-RX board a net's rows follow only where they differ
  (today none besides the not-fitted receive chain 2, which is listed as not fitted).
