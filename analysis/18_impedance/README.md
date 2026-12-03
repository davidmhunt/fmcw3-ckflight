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
- `./run uv run pytest tests/test_impedance.py -q`: a synthetic board with hand-worked answers (gaps 0.4 and
  0.5 mm, a plane void 4.0 to 4.5 mm, via spacings 2, 4 and 4 mm), the run joiner, an arc length, then both
  real boards: every RF net of the chain is listed, the segments of seven nets against an independent regex
  read of the file, the LO layer change over In4.Cu with F1 and F2, the SMA launch track on its pad over a void
  in In1.Cu, the U12 nets found under their board names, receive chain 2 not fitted on the 1-RX board, and
  deterministic output.

## Known gaps

- Steps 1 and 2 measure and provide formulas; nothing is judged yet. No stackups, per-segment impedance, loss or
  tolerance flag (steps 3 and 4).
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
