# 18_impedance: runbook

The impedance of every RF trace segment, from the geometry in the board file and the JLCPCB 6-layer
stackups (rf-02). This runbook covers steps 1 and 2, the extractor and the formulas (`zcalc.py`); the
stackups, per-segment impedance, report and deck are added by the later steps of the directive.

## Rebuild everything

```
./run uv run python analysis/18_impedance/extract.py
./run uv run python analysis/18_impedance/extract.py --project kicad-1rx
```

Each reads the board file (never writes it; KiCad need not be closed, nothing is opened) and writes
`data/extract_2rx.json` and `data/segments_2rx.csv` (`extract_1rx.json`, `segments_1rx.csv` for
`kicad-1rx`). About 10 seconds each, no simulator. The output has no timestamp, so a rerun on the same
board file gives the same bytes. The report and deck build (`./run tools/build_report.py analysis/18_impedance`)
arrives with step 5.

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
and `.json`. `stackups.yaml` holds two stackups: `board_file` (the setup block of both board files, which is
KiCad's default 6-layer stackup, Er 4.5, loss tangent 0.02, not a fab stackup) and `jlc06161h_3313` (JLC's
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
today's 0.17 mm track is about 47.7 ohm (interpolated, `jlc_microstrip_z`); zcalc reads it as 52.2 ohm. Step 4
states both and reports the segments by JLC's reading for the fab; zcalc carries the losses.

Check against KiCad's calculator: `./run sh analysis/18_impedance/kicad_ref/build.sh` compiles KiCad's own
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

Nothing to open in a GUI. To follow a net on the board: `./run --native tools/kicad_ipc.py show` selects it when
the project is open in KiCad (see `docs/kicad-ipc.md`). Probe, to check a row: the width and layer against the
track in the KiCad properties panel; the gap against the zone clearance (0.26 mm on the 2-RX board's `/RF1`).

## Inputs and sources

- `kicad/fmcw3.kicad_pcb` and `kicad-1rx/fmcw3_1rx.kicad_pcb`: segments, arcs, vias, pads, filled zones, the
  stackup of the setup block. The stackup in the file reads as KiCad's default 6-layer one (0.1107 mm prepreg to
  the first inner layer, Dk 4.5); JLC's stackup comes with step 3.
- `analysis/17_rf_chain/chain.yaml` and `chain_1rx.yaml`: which nets are RF and which stage and path each belongs to.
  The 1-RX board lists the nets of receive chain 2 as not fitted (`parts/rx1_changes.csv`).
- `docs/references/files/kicad-10.0.5-microstrip-calcs.cpp`, `kicad-10.0.5-coplanar.cpp`: KiCad's calculator
  source, the model `zcalc.py` follows and the reference for its tests. Hammerstad and Jensen (1980), Kirschning
  and Jansen (1982), Ghione and Naldi (1984) are the papers behind them (cited by KiCad's source; not
  downloaded here).
- `docs/references/jlc-impedance-2026-12-02.md`: JLC's 6-layer stackup and calculator rows (captured 2026-12-02);
  `stackups.yaml` copies them. Re-capture if JLC changes its stackups before the order.
- `tools/project.py`: the project directory to its files.
- `sexpr.py` (here): a dependency-free reader of the KiCad file format.

## Outputs

- `data/extract_2rx.json`, `data/extract_1rx.json`: per net its board net, status, paths, per-layer length,
  segments (with gap, reference, on-pad share), runs (stitching vias), vias and pads.
- `data/segments_2rx.csv`, `data/segments_1rx.csv`: one row per segment, the headline columns.
- Later steps add the formulas, the stackups, the report and deck sources and the built report.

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
  deterministic output.

## Known gaps

- Steps 1 to 3 measure, provide formulas and stackups; nothing is judged yet. No per-segment impedance, loss or
  tolerance flag (step 4). The JLC calculator's own model is unpublished; the cross-check compares, it does not
  prove either side, and JLC's TDR coupon on the order is the final check. The calculator GUI was not re-run.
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
