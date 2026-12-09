# 33_rf_chain: runbook

The RF level plan of the radar: the chain from the VCO to the ADC traced from the netlist, per-stage
gain, noise figure and limits, the running power at every node and the margins (rf-01). This runbook
is complete for steps 1 to 5 (the chain files, the stage table, the level model, the passive checks, the report and deck).

This folder is the former `17_rf_chain`, moved here by ana-03 (the 2-RX rework with worst cases). Done so far
(ana-03 step 1): the stage table `stages.csv` has a minimum and a maximum beside the typical gain, noise figure,
output 1 dB point and VCO level, the requirements' ambient (`t_amb_*`), each part's rated range with its datasheet
page, ana-01's local temperature clamped at the rating (`t_corner_max_c`, `t_status`: "above rating" is a thermal
finding of ana-01, not an electrical corner) and the vendor S-parameter gain where a file is on record
(`vendor_gain_db`; the QPA9501 file reads 30.94 dB at 5.8 GHz against the datasheet's 32 dB typical). The 2-RX
splitter arms and IF amplifier resistors with their tolerance codes are read from the netlist when it is built, the
TX and LO corners of `level_plan.py` are read from those minimum and maximum columns, and the chain file follows
the netlist (U8 is the LTC2292). The 1-RX rows and the 17-era report and deck remain until step 7 retires them;
`tests/test_rf_chain.py` checks the step. Known gap: the ADC rows still carry the AD9238's full scale and SNR (ana-04's).

Done (ana-03 step 2, finding R5): `splitter.py` bounds the 3 x 16.9 ohm splitter for the unterminated ADF4158 input. The
datasheet publishes no RFIN impedance (p11 Figure 17 is the bias network; finding R10), so the PLL arm ends in any passive
load. The reflection of that load returns through the star and moves the TX arm (not the PLL's own level, which is a
generator level): -6.05 dB typical, -12.0 to -2.5 dB for the PLL load alone, -14.7 to +0.2 dB with the TX arm (YAT-3A+
VSWR 1.7, QPA9501 S11), the VCO (6 dB return loss) and the resistors added, each at its worst phase. `build_stages.py` writes
that bound into the minimum and maximum of rows `split_tx` and `split_pll`; `level_plan.py` carries it as the corners
`bound_low` and `bound_high` (TX, LO and RFIN scenarios `*_bound_*` of `levels.csv`, judged at the worst case) and
evaluates the register's option, a 51 ohm shunt termination, as `pll.termination_option`. What-if, one run, nothing
written: `./run uv run python analysis/33_rf_chain/splitter.py --set gamma_load=0.5 --set R12=18`; the options are the
refdes of the arms (`R9`, `R11`, `R12`), `term_ohm`, `gamma_load`, `gamma_vco`, `gamma_tx`. Tests: `tests/test_rf_chain.py`
(an independent nodal circuit solve, the closed form of an ideal star, the termination divider, the levels by hand).

Done (ana-03 step 3, finding R6): the printed coupler Z1 is computed, not taken from its footprint name. Three
files, run in this order:

```
./run --native uv run python analysis/33_rf_chain/coupler_geometry.py        # the board file to data/coupler_geometry.json
./run --sim-batch python3 analysis/33_rf_chain/coupler_sim.py [--case NAME] [--force]   # openEMS, to data/coupler_sim.json
./run --native uv run python analysis/33_rf_chain/coupler.py [--show [CASE]] [--check] [--set NAME=VALUE]   # coupler.json
```

The openEMS run (`coupler_sim.py`, in the `fmcw3-sim` image, with the stackup constants of
`analysis/18_impedance/sim_common.py`) models the footprint `Directional_Coupler_15dB_0.169mm_v2` as placed on the board:
two zero-thickness PEC polygons on L1 (the 0.169 mm through line, pads 1 to 2, and the U-shaped coupled strip, pads 3 and 4,
0.14 mm from it over 8.17 mm), 0.0994 mm of prepreg 3313 (Er 4.1) and the solid L2 plane under it (the board has 100 %
ground copper there) as the domain floor. Four microstrip ports of the board's own 0.17 mm track width, port 1 excited:
port 2 the through line, port 3 the pad on the input end (the coupled port to the LO pad U3), port 4 the isolated pad (R17).
Ports 1 and 2 run along x, 3 and 4 along y, 1.6 to 1.8 mm long on 2 mm feed lines; S-parameters are against each port's own
line impedance. The mesh is 0.12 mm (0.18 and 0.09 mm are the mesh-sensitivity runs; third-rule lines beside every strip
edge, lines on every vertex, 0.025 mm in the substrate, a graded grid above it, the same z grid in every case); PML on the
two x ends, Mur on the y ends and the top; every run ended at the -40 dB energy criterion. Four jobs at most in parallel,
one thread each; a case is cached by the hash of its geometry, mask, frequencies and mesh in `runs/ana-03/coupler_cache/`
(a rerun with the same inputs takes seconds; `--force` ignores it). Cases: `bare` (no mask: what the board file draws,
because it carries 0.85 mm wide F.Mask openings over all of the coupler, finding R7), `mask_thin` and `mask_thick` (Er 3.8,
0.0152 and 0.0305 mm: JLC's mask over the trace and over the substrate, `analysis/18_impedance/stackups.yaml`) and the mesh cases.
Not modelled: the ground pour on L1 (nearest copper 0.16 mm from the coupler copper, at the foot of the port-3 leg), the board edge
and SMA launch past port 2, copper thickness, loss in the field solve (the line loss is added by `coupler.py` from analysis
18's dB/mm), the 49.9 ohm termination (port 4 is a 50 ohm port).

Result (at 5.8 GHz; 5.6 and 5.9 GHz in `coupler.json`): coupling 20.9 dB for the bare coupler (0.5 dB of mesh spread,
19.8 to 20.9 dB over the mask states; 0.2 dB across 5.6 to 5.9 GHz), against the 15 dB of the footprint name and the
reviewer's closed form of about 19 dB; directivity about 5 dB bare (4.5 to 5.9 dB over the three meshes; 9 to 13 dB with the
mask closed); through loss 0.06 dB in the field solve and 0.29 dB with the line loss of the 8 mm line (analysis 18's
0.027 dB/mm), against the 0.5 dB assumed for the PA-to-SMA stage; the coupled power reaches the pad U3 22.0 dB below the PA
output (coupling with its line loss, 0.80 dB of track on `Net-(U3-Pad2)` and `/LO` and 0.05 dB of the two layer-change vias of
analysis 18): 7 dB below the 15 dB the level plan assumed for the coupled port. The simulated coupling follows the quarter-wave
law k sin(theta) of a backward coupler with its quarter wave near 4.9 GHz (the closed form for the strip gives 5.2 GHz), so
the 5.8 GHz value is on the falling side of the response. Range of validity: 5.0 to 6.5 GHz on JLC06161H-3313 with analysis
18's dielectric constants. Anchor: none measured (a VNA on the first board settles it); the level plan carries the values as
the minimum and maximum of the stage `coupler_cpl` at the next step. The run is recorded with
`friday result write ana-03 --metric ... --file ...` (metrics and hashes); Verify checks the record and does not rerun it.
`tests/test_rf_chain.py` checks it (power conservation, the quarter-wave law against Hammerstad's closed form, the ideal
through loss, the line loss against a closed form of dielectric and skin-effect loss, the /LO route by a second route).

What if (nothing written): `./run --native uv run python analysis/33_rf_chain/coupler.py --set case=mask_thick` (the drop
if the mask openings are closed), `--set loss_per_mm=0.04` (a lossier track), `--set via_loss=0.1` (each via 0.1 dB);
`--show mask_thin` prints one case. To change the geometry or the mask, edit `coupler_sim.py`'s `CASES` and rerun the
sim line above (only the new case runs).

Done (ana-03 step 4, finding R8): `rx_path.py` takes the receive path to the mixer output. Datasheet readings (ADL5802
Fig. 54, 55, 57, 60, 61 and TRF37A73 Fig. 1, 2, 4, 8 at 5.8 GHz, each with its page) are in `rxdata.py`, the one source of those
constants. Per chain and case (`typ`; `tol_low`/`tol_high`: sheet min and max, supply at the pin, ambient 0 to 70 C; `temp_low`/
`temp_high`: the part's local temperature clamped at its rating) it gives the front-end gain and noise figure, the mixer's core gain,
noise figure and 1 dB point, and the noise figure to the mixer output with both sidebands of the front-end noise
(F = 2 F_fe + (F_ssb - 2) / G_fe; about 2.8 dB over the single count, 4.6 dB typical). It also gives the mixer output DC point
through R51 to R54 (3.45 V at 45 mA per leg against the 4.75 V the sheet asks for; power in the pull-ups against their rating),
the Thevenin source the IF network sees (71.7 ohm differential, 2.2 dB more voltage than level_plan's scaling), the ADC clip
level against the mixer's 1 dB point, and U9 and U13 on their 3.0 V rail (gain -0.18 dB, NF -0.08 dB, OP1dB -0.3 dB at the lowest
pin voltage, extrapolated below 3.0 V). The mixer's VSET is unknown (R49 sets it; finding R11), so its figures are bounds over
the sheet's plotted span of 2 to 5 V. `build_stages.py` carries the mixer and TRF37A73 noise figure and gain bounds into
`stages.csv`; step 1 had said the TRF37A73 noise figure over temperature is unpublished (it is: p7 Fig. 8) and had read the 25 C
Fig. 54 curve as the highest mixer gain (corrected). Run `./run --native uv run python analysis/33_rf_chain/rx_path.py [--show]
[--check] [--verbose] [--set NAME=VALUE]` (R51..R54, R49, `ambient`, `vset`, `leg_ma`, `r_out`, `f_beat_khz`); the `handover` block
of `rx_path.json` is what ana-04 and ana-06 read. Tests: `tests/test_rf_chain.py` (a direct noise count, Ohm's law, the Thevenin
source by hand, the cross-check of the sheet's voltage conversion gain).

Done (ana-03 step 5, finding R4, new R14 and R15): `overload.py` sets the TX leakage against every receive stage. Constants (the
LNA's +1 dBm absolute maximum, the ESD ratings, the HBM network) are in `overdata.py` with sheet and page. Cases follow the other
steps (`typ`, `tol_high`, `temp_high`; `tol_low` for the handover). Headline: the isolation for the 3 dB margin criterion is 40.8 dB
typical and 48.9 dB at the worst case, set by U9 (the first stage to compress); with the mixer's lowest derived 1 dB point (VSET
unknown, R11) U29 asks 55.9 dB, but its small-signal margin is overstated once U9 compresses. The LNA's absolute maximum is reached
at 28.3 dB of attenuation at the high TX power (0.86 W): the bring-up rule is a rated 50 ohm load before the PA is enabled, and no
antenna with less than 28 dB (31 dB with margin) of TX-to-RX attenuation on a powered board. The antenna ports have no DC return and
no ESD part (R14): shunt-element options (stub, inductor, diode) are priced in loss and match; ESD levels are what-ifs, the project
has no requirement. The LO at the mixer with the PA off is at most -35.9 dBm (-28.9 dBm with the stage table's coupler), under the
-10 dBm minimum; the PA's off-state isolation is unpublished (R15). `handover` in `overload.json` is the leakage level and delay for
ana-04 and ana-06. Run `./run --native uv run python analysis/33_rf_chain/overload.py [--show] [--check] [--verbose] [--set NAME=VALUE]`.
Tests: `tests/test_rf_chain.py` (the typical margin by hand, the susceptance formulas, the HBM current and energy, the beat as slope
times delay).

Done (ana-03 step 6, findings R9 and R1 answered, new R16 and R17): `tx.py` takes the TX output. Constants (the PA's gain against
temperature from p5, the VCO's power against temperature from p2, the VCO's harmonics, the Qorvo evaluation schematics) are in
`txdata.py` with sheet and page. Power at the SMA in six cases (`typ`; `min_25`/`max_25`: every stage at its datasheet minimum or
maximum; `tol_low`: minima at the 70 C ambient; `temp_low`: the same with the local temperature clamped at 85 C, the end of the PA's
curves; `tol_high`: maxima at 0 C) is judged against `tx_power_min_dbm` (24.4 dBm): typical 24.4 dBm +-0.6 dB (the disagreement of the
sources for each stage: the PA's table, graph and S-parameter file; the assumed and the simulated coupler loss), 18.3 dBm at the
datasheet minimum, 16.1 and 15.4 dBm at the hot cases. The PA's temperature curve (the stage table had called it 25 C only) takes
1.9 dB off at 70 C and 2.5 dB at 85 C, so even a typical unit is 2 to 3 dB short when hot (R16). Harmonics: the VCO's -15 and -30 dBc
pass a chain whose only published roll-off is the PA's curve (0 dB at 7.8 GHz, falling): the ceiling for the VCO-sourced part is
-42 dBc at 2 f0 and -55 dBc at 3 f0; the PA's own harmonics are unpublished (R9, R17). The filter rows give the rejection and ideal
Chebyshev order for candidate limits (what-if values; the project has no limit) and say a filter sits after Z1 so the LO does not
change. Pin 9 (R1): the netlist shows the pin-9 net with no feed, the two evaluation schematics feed it; the options are a tie in
the layout, a bench bridge, or leaving it. Run `./run --native uv run python analysis/33_rf_chain/tx.py [--show] [--check] [--verbose]
[--set NAME=VALUE]`; what-ifs: `--set filter_loss_db=1`, `--set ambient=85`, `--set harmonic_limit_dbc=-50`. Tests:
`tests/test_rf_chain.py` (the cascade and the temperature case by hand, the quadrature, the harmonic ceiling and the limiting case, the Chebyshev
order against the polynomial, the pin-9 net).

## Rebuild everything

```
./run tools/build_report.py analysis/33_rf_chain
```

Reads `chain.yaml`, `chain_1rx.yaml`, `stages.csv` and the level model outputs. Rewrite the stage table
with `./run uv run python analysis/33_rf_chain/build_stages.py` (needs the par-02 vendor files, see below),
then the level plan with `./run uv run python analysis/33_rf_chain/level_plan.py [--targets NAME]` (any set in
`analysis/targets/`; the default set writes `levels.csv` and `level_plan.json` here, another set writes to
`build/NAME/`, git-ignored), then the passive checks with `./run uv run python analysis/33_rf_chain/passives.py`
(writes `passives.csv`, `passives.json` and `sim/passives.net` and `sim/passives.asc`). Writes the report and deck to
`reports/33_rf_chain.pdf`, `.pptx` and `_ppt.pdf` (gitignored). The report build needs no simulator; the stored LTspice
result of the passive benches (`sim/passives_ac.json`) is rerun only through its own step, below.

The build runs `figures.py` first. It reruns the level model for the target set (`FMCW_TARGETS`, set by
`--targets NAME`; the default set reads the committed model, another set writes `build/NAME/levels.csv` and
`level_plan.json`), draws the block diagram, the margins chart, the IF-band chart and the sheet crops into `build/`,
writes every table of the report as `build/*.csv` and the numbers of `writeup.md` as `build/facts.json`, and writes
`deck.yaml` (never edit it: edit `figures.py` or `findings.py`, where the findings, their ranking and the decisions
with their recommendations live). `writeup.md` is the report text, with `{{fact:KEY}}` and `{{table:F.csv}}`
placeholders filled from those files. The deck is 19 slides (limit 20) on `reports/templates/CPSL@Duke_Template.pptx`
(not committed; keep a copy at that path). Check without building: `./run tools/build_report.py analysis/33_rf_chain --check`.

## Simulations and models

Steps 1 to 3 need no circuit simulator; step 4 (the passive benches, below) is simulated in LTspice. Step 1 is a netlist
trace, checked by a test:

- Trace: `kicad-cli sch export netlist --format kicadsexpr kicad/fmcw3.kicad_sch` (and
  `kicad-1rx/fmcw3_1rx.kicad_sch` for the 1-RX board) on the goal branch; the chain files record each
  stage's refdes, value, MPN, sheet and the net on each pin. Reproduce the check with
  `./run uv run pytest tests/test_level_plan.py -q`.
- Stage table (step 2): `build_stages.py` holds every number with its source and writes `stages.csv`.
  Vendor S-parameters are read at 5.8 GHz from `datasheets/files/` (TRF37A73 `.s2p` in the SLAM237 zip,
  QPA9501 `.s2p`, Johanson 5400BL15B050 `.s3p`; fetch them with `./run tools/fetch_sources.py`). Hand
  calculations in the script: the 3 x 16.9 ohm splitter star (-6.05 dB), balun loss as the power sum of S21
  and S31. Nothing to open in a GUI: it is a table.
- Level model (step 3): `level_plan.py` is a Python model, no simulator, nothing to open in a GUI (read
  `levels.csv` in a spreadsheet). Per board it runs the TX path (VCO to SMA) and the LO path (PA output
  through the coupler Z1, pad U3, balun U26 to the ADL5802 LO pins) at three corners (typ; low: VCO -1 dBm, PA
  gain and P1dB 29.5; high: PA gain 36 dB), the PA-off bound on the LO, the ADF4158 RFIN, the receive path from
  the antenna to the mixer (Friis NF, margin to each stage's 1 dB point and maximum input) for TX leakage at the
  target-set isolation and for a strong target, the radar equation for sensitivity and range, and the IF chain
  (half-circuit transfer of L12/L13, C13, C9/C16, R26 and the LT6232 feedback network; the 121-tap firmware FIR
  from `data/fir_hpf_400khz_gain16.coe`, a copy of the upstream firmware file). Probe: the margin columns of
  `levels.csv` (negative = past the point), `level_plan.json` for the statuses. Rules: margin = input 1 dB point
  minus input level; fail below 0 dB, marginal below 3 dB. The assumptions the target set does not hold (RCS 1 m2
  and 100 m2 at 20 m, 13 dB detection SNR, 1 ns leakage delay, 700 kHz reference beat) are in `ASSUMED` in the
  script and in the JSON.
- Coupler Z1 (step 3): `coupler_sim.py` is the openEMS model (`./run --sim-batch python3 analysis/33_rf_chain/coupler_sim.py`,
  geometry in `sim/coupler_<case>.xml` for CSXCAD's viewer AppCSXCAD, which the image does not ship), described under
  "Done (ana-03 step 3)" above; view the result with `coupler.py --show`. Probe: `data/coupler_sim.json` (S-parameter
  curves 4.5 to 7.5 GHz per case) and `coupler.json` (coupling, isolation, directivity, through loss at 5.6, 5.8, 5.9 GHz).
- ADF4158 phase detector: the datasheet limit is 32 MHz (adi-adf4158-datasheet p4 Table 1; p25 says the PFD
  cannot run above 32 MHz because of the speed of the sigma-delta circuit). The firmware runs 40 MHz / R = 1 =
  40 MHz (`FMCW3_App/src/helloworld.c`: `FREQ_REF` 40000000, `FREQ_PFD FREQ_REF / 1`, comment "max pfd is
  32mhz" on the R2 write). Over the limit by 8 MHz: an open decision for the user (see `level_plan.json`
  `pll_pfd`): R counter 2 (or RDIV2) gives 20 MHz, N 145 -> 290, in-band phase noise +3.0 dB, loop gain halved
  at the same charge pump current (4.69 mA now, 5 mA maximum, so the 9.4 mA needed is out of reach: the loop
  filter changes, for sim-03); firmware must change `FREQ_PFD` and the R field of R2 together.

- Passive checks (step 4): `passives.py` (Python, S-parameters of the vendor files at 5.8 GHz) and six circuit benches
  simulated in LTspice, each a 1 V AC source with 50 ohm behind it, the part, and 50 ohm load(s): `dc18` (18 pF DC
  block), `sh05` (0.5 pF shunt), `chk99` (9.9 nH choke), `split` (R9 R11 R12), `pad3` and `pad6` (ideal T-pads of U12
  and U3). S21 = 2 V(out), S11 = 2 V(in) - 1. Commands:
  - make the netlist and the schematic: `./run uv run python analysis/33_rf_chain/passives.py`
  - run both in LTspice and store the result: `./run --sim sh -c "xvfb-run -a python3 analysis/33_rf_chain/passives_sim.py"`
    (writes `sim/passives_ac.json` and LTspice's own netlist of the schematic, `sim/passives_from_asc.net`; about 2 minutes)
  - open the schematic in the LTspice GUI: `./run --sim-gui ltspice analysis/33_rf_chain/sim/passives.asc`, then Run
    (the `.ac list` directive is on the sheet) and probe: `V(dc18_out)` (S21 of the 18 pF block is twice this),
    `V(sh05_in)` (twice it is S21 of the 0.5 pF shunt), `V(chk99_in)`, `V(split_tx)` and `V(split_pll)`, `V(pad3_out)`,
    `V(pad6_out)`; the match is `2*V(<bench>_in) - 1`. The netlist opens the same way: `sim/passives.net`.
  - The values of the stand-in models: the 18 pF and 10 pF DC blocks have no vendor file (manifest
    `fh-0402cg180j500nt-model`: none found), so each is the nominal capacitance with the ESL and ESR of the Murata 0402
    C0G files on file at 5.8 GHz (220 pF, 2.2 nF, 10 nF); the largest-loss one (the 220 pF file: 0.421 nH, 1.12 ohm) is
    the conservative case, the 10 nF file (0.244 nH, 0.35 ohm) the best. The 0.5 pF shunt uses the GJM1555C1HR50WB01D
    file (series mode: Z = 2 Z0 (1/S21 - 1), the same two-terminal impedance when one end is grounded), the 9.9 nH
    choke the LQW15AN9N9J80D file; each simulated circuit is an RLC fitted to the file at 5.8 GHz (`passives.json`
    `models`). The pads are ideal T-pads: the vendors do not publish the internal resistor values.
  - `LTspice -b` on a schematic hangs under Wine here; `LTspice -netlist` works, so the schematic's run is its generated
    netlist.

- Report and deck (step 5): `rfdata.py` (the numbers, read from the level model through `level_plan.run`),
  `findings.py` (ten findings ranked high, medium, low, kept apart from seven decisions with labelled recommendations) and
  `figures.py` (figures, tables, facts, `deck.yaml`). Nothing to open in a GUI except the sheets: the figures name the
  refdes and the sheet crops come from `kicad-cli sch export pdf` rendered by Ghostscript (the same route as analyses 13
  and 19; no SVG rasteriser is in the tool image). Open the schematic itself with the KiCad Schematic Editor on the host
  (`kicad/fmcw3.kicad_sch`, sheets `tx`, `rx1`, `mixer`, `opamp_amp`). Probe, to check a slide: the same number in
  `levels.csv` or `level_plan.json`; the test below does it for every headline number.

## Inputs and sources

- `kicad/fmcw3.kicad_sch` and its sheets (2-RX board, with par-16's AD9238 applied).
- `kicad-1rx/fmcw3_1rx.kicad_sch` and its sheets (1-RX board), `parts/rx1_changes.csv` (which parts differ).
- `parts/final_parts.csv` for the part choices (QPA9501TR13 for U14 per par-07, ADL5802 for U29).
- Datasheets and vendor files by par-02 manifest id (`datasheets/manifest.yaml`); each stage row cites the id,
  the PDF page and the test condition. Not on file (user-fetch, `docs/user-fetch.md`): the SKY65404, ADL5802
  and PAT1220 S-parameter files and the TDK HHM1907B1 S-parameters; those stages use datasheet numbers.
- `analysis/02_pa/candidates.yaml` (par-07) for the assumed 0.1 dB DC-block loss and the 0.5 dB U14-to-SMA loss.
- Passive checks: `datasheets/files/murata/` (`gjm1555c1hr50wb01d.s2p`, `lqw15an9n9j80d.s2p`, and the C0G
  `grm1555c1h221ja01d`, `grm1555c1h222ga01d`, `grm1555c1h103je01d` `.s2p`), `datasheets/files/tdk/mlg1005s0n6bt000.s2p`,
  `datasheets/files/qorvo/qpa9501.s2p` (PA input match), the Skyworks SKY65404-31 sheet (p5 Figure 10: the 0.5 pF and
  0.6 nH values), the TRF37A73 sheet (p5: characterised with a 100 nH choke), the Murata LQW15 sheet (p6: SRF >= 6.0 GHz),
  the YAT-3A+ and PAT1220 sheets, and `levels.csv` for the power each part carries.

## Outputs

- `chain.yaml`: 2-RX chain (TX, LO, PLL feed, receive paths P1 to ADC A and P2 to ADC B).
- `chain_1rx.yaml`: 1-RX chain (one receive path; TDK HHM1907B1 baluns U26 and U27, labelled datasheet-only).
- `levels.csv`, `level_plan.json` (step 3, default target set): the node tables of every scenario and the
  checks, each with an explicit pass, marginal or fail; `data/fir_hpf_400khz_gain16.coe` is the firmware's
  decimation filter (input to the IF model).
- `passives.csv`, `passives.json` (step 4): one row per check (8 rows: `dc18`, `dc10`, `sh05`, `chk99`, `ind06`, `split`,
  `pad3`, `pad6`) with S21, S11, impedance, self-resonance, status (pass, marginal, fail or info), basis and source; the
  json also holds the fitted models and the splitter load sensitivity. `sim/passives.net`, `sim/passives.asc` (the
  circuits), `sim/passives_ac.json` (the LTspice result), `sim/passives_from_asc.net` (LTspice's netlist of the schematic).
- `rfdata.py`, `findings.py`, `figures.py`, `writeup.md`, `deck.yaml` (step 5; `deck.yaml` is written by `figures.py`), and
  `reports/33_rf_chain.pdf`, `.pptx`, `_ppt.pdf` (built, not committed). `build/` (git-ignored): `block_diagram.png`,
  `margins.png`, `ifband.png`, `sch_*.png` (six sheet crops, 2-RX and 1-RX), the tables (`levels_txlo.csv`, `levels_rx.csv`,
  `checks.csv`, `findings.csv`, `decisions.csv`, `compare.csv`, `assumptions.csv`, `passives_deck.csv`), `facts.json`,
  `build/geom/` (the PDF export and renders, a cache).
- `stages.csv`: one row per stage (51 rows): gain or loss, NF, output P1dB, maximum input (and minimum input
  for the mixer LO and PLL RFIN), VCO output level, ADC full scale and SNR, each with a source cell;
  `data_basis` says datasheet, datasheet+s2p, datasheet-only, computed, assumed or unpublished.

## Tests

- Every refdes, value, MPN, sheet, pin and net of both chain files against the netlist, and each path
  connected stage to stage: `./run uv run pytest tests/test_level_plan.py -q`.
- `stages.csv`: it is what `build_stages.py` writes; every stage of both chain files has a row; every number
  has a source naming a manifest id and page (or `computed:`, `assumed:`, `derived:`); cited ids exist in the
  manifest; S-parameter values against the vendor files; the splitter star, YAT-3A+, PAT1220, QPA9501,
  SKY65404, ADL5802 LO range, ADF4158 RFIN, ADC and IF gain values against hand-worked or datasheet numbers
  (same command).
- Level model (same command): hand-worked Friis cascade, TX levels (24.43 dBm at the SMA, 0.57 dB under 25),
  LO drive (3.10 dBm typ, 7.10 dBm at the high corner, -28.9 dBm bound with the PA off), ADF4158 RFIN, PFD
  against 32 MHz and the R counter option, radar equation, kT B F, beat frequency, the mixer balun add-back,
  the leakage compression margin (2.17 dB at U9/U13), IF noise and response, the FIR response, the status of
  each check, a changed target set, and that `levels.csv` and `level_plan.json` are current.

- Passive checks: `./run uv run pytest tests/test_passives.py -q`: the stand-in ESL and ESR by hand from the 220 pF
  file, the 18 pF loss (0.177 dB conservative, 0.053 dB best), the 0.5 pF shunt (0.618 pF effective, +24%), the choke
  (527 ohm, 0.027 dB), the star splitter (-6.051 dB, S11 -49.1 dB, the PLL-arm load sensitivity), the ideal T-pad values
  (8.55 / 141.9 and 16.61 / 66.93 ohm), the status of every check, every refdes and value against the netlist of both
  boards, the schematic and the netlist describing the same circuit (the schematic is read back from its geometry;
  LTspice's own netlist of it equals ours), the stored LTspice result against the hand calculation, and that the
  generated files are current.

- Report and deck: `./run uv run pytest tests/test_rf_report.py -q`: every headline number of the facts, the deck and the
  tables against the level model (the TX, LO, PLL, RX, ADC, PFD and range figures of `level_plan.json`), the pass, marginal
  or fail of the LO-drive and RX-compression checks, the findings ranked high before medium before low with a source each,
  every decision tied to a finding and labelled as a recommendation, the report text resolving, the deck at most 20 slides
  as drawn on the template, the target set named, and the build for a changed target set (the model follows it).

## Known gaps

- The deck's block diagram is the 2-RX board; the 1-RX board is shown by its numbers (the comparison slide) and by the
  1-RX mixer sheet crop in the report. The finding texts are written for the default target set's situation; a changed set
  changes their numbers, not their wording.
- The sheet crops are rendered from the PDF export, at the resolution of the page (150 dpi in the figure).
- Passive checks: the 18 pF and 10 pF DC blocks are stand-in models (no vendor file for the FH 0402CG180J500NT, nor for the
  Samsung CL05C100JB5NNNC); a user-fetch of a Murata GRM1555 18 pF file (the manifest's second choice) would replace the
  stand-in. Board pads and vias are not in the models. The 0.5 pF shunt is judged on its own: what +24% effective
  capacitance does to the LNA input match needs the SKY65404 S-parameter file (user-fetch pending). The pads use datasheet
  numbers (no S-parameter file on file for YAT-3A+ or PAT1220). The ADF4158 RFIN impedance is unpublished (R10): the
  splitter TX arm moves from -6.05 dB to -7.63 dB or -4.71 dB for a 25 or 100 ohm PLL arm load, and `splitter.py` bounds it
  for any passive load (above).
- Level model assumptions: PA, VCO and coupler corners are the datasheet spread (VCO maximum power is not
  published, so the high corner keeps the typical VCO); the 15 dB coupling and the 0.5 dB output loss are
  assumed (stages.csv); the QPA9501 off-state isolation is not in the datasheet, so the PA-off LO is a bound.
  The IF stage is derived, not measured: the ADL5802 IF output is open collector and the datasheet figures are
  into 200 ohm differential, the board has 49.9 ohm pull-ups, so the IF voltage is scaled by 99.8/200 and the
  IF amplifier noise (1.1 nV/rtHz, 1 pA/rtHz at 10 kHz, p3) and ADC noise (SNR spec over the Nyquist band) are
  referred to the mixer input; mixer output impedance and the 1/f noise of the op amp are not modelled. The
  as-built sensitivity assumes the only decimation filter is the survey's FIR (a high-pass with 16x gain from 1 to
  20 MHz, so no anti-alias filtering and the ADC noise folds about 24x into the 1 MHz output band); a second
  filter elsewhere in the FPGA (not in the survey) would remove that, and the "ideal filter" numbers apply.
  RCS, detection SNR, the strong target and the leakage delay are not in the target set (assumed, in the JSON).
- Assumed, not published: DC-block loss 0.1 dB each, U14-to-SMA loss 0.5 dB and the 15 dB coupling of the
  printed coupler Z1, connector and via loss. Read from graphs (+-0.2 to 0.5 dB): TRF37A73 NF 5.7 dB and
  OP1dB 9.3 dBm at 5.8 GHz, PAT1220 6 dB attenuation. The ADL5802 figures are at 5.5 GHz, VSET 4.8 V (the
  board's VSET bias is R49 2 k, R50 DNP, not evaluated), and their gain includes the balun and a transformer
  the board does not have. The 1-RX baluns carry the TDK maximum loss, no typical.
- analysis/02_pa says the PAT1220 is rated DC-3 GHz only; the Susumu sheet (p1) gives DC-10 GHz for the
  PAT1220 (the DC-3 GHz column is the PAT1632).
- U14's Value field still reads TQP5525 (MPN QPA9501TR13): the chain follows the MPN.
