# 32_sequencing: runbook

How the rails of the 2-RX board come up and go down: the start-up of each regulator with its bypass capacitor, the order and
ramp time of the FPGA rails against DS181, the supervisors, and what the LTC2292's pins see while its supply is down, with the
three 1-RX sequencing fixes sized for the 2-RX. Made by directive ana-02 (goal analysis). It retires `analysis/15_rx1_powerup`
(the 1-RX record, kept as a fallback) and the power-up part of `analysis/20_adc_2rx_apply`.

## What this answers

Does every rail of the 2-RX board come up and go down inside the rules of the parts on it, and does every pin that joins two
rails stay inside its receiver's limits at power-up, power-down and 12 V removal? The answer to each is a row of
`coverage.yaml`; the deck and the writeup open with the survey, then the deep dives (start-up of each regulator, the FPGA
rails, the converter's pins, the fixes, the bypass options).

## Survey

`coverage.yaml` (`survey: normal`; ana-02 audit) puts every item of the subject in one row: the power sheet, every supply
rail with its bead branches, every part with a pin on a rail and every signal net of an integrated part (the subject is
selected from the netlist; unpowered parts' nets and AC-coupled RF paths are excluded with their reasons). The numbers are
`sim/survey.json`, written by `survey.py` from the tree over 62 cases (56, and 6 with the U21 body-diode variant) (`sim/survey_runs.json`) and the anchors
(`sim/survey_anchors.json`: analysis 31's buck and U21 models at start-up), with the committed results of the folder.
Case sets: the survey rows are judged at the worst over typical, ambient and the local typical temperature; `powerup.py`,
`options.py` and `port.py` (and the facts from them) take the dividers at the local-worst temperature, above their rating
(`startup.HEADLINE_CASE`), and say so in their sources. The order table (`sim/survey.json#orders`) is the 2-RX one;
`sequence.csv` and `fixes.csv` are the 1-RX order map, kept as the record of analysis 15 and read by no card.

```
./run --sim-batch python3 -u analysis/32_sequencing/survey.py --runs       the tree over the survey cases (cache hits where powerup.py ran them)
./run --sim-batch python3 -u analysis/32_sequencing/survey.py --anchors    the analysis 31 buck and U21 models at start-up
./run --native python3 analysis/32_sequencing/survey.py                    the rows, the corner table and the order table -> sim/survey.json
./run --native python3 -u analysis/32_sequencing/survey.py --traces         the worst and typical trace of every row read from a waveform,
                                                                             with its measured values -> sim/survey_traces.json
                                                                             (cache only: a cache miss stops, it never starts LTspice)
./run --native python3 tools/coverage.py analysis/32_sequencing --check
./run --native python3 tools/coverage.py analysis/32_sequencing --show --flagged
```

## Evaluation map

One row per question the survey asks, grouped by root cause as the deck's bottom line. Results are committed files; figures
are in `build/`; findings are rows of `docs/findings.md`; tests are in `tests/test_sequencing_survey.py` (S) and
`tests/test_sequencing.py` (Q).

| Root cause | Survey rows | Model and evaluation | Results | Deep dive or finding | Test |
|---|---|---|---|---|---|
| Ramp times | rail_1v0, rail_1v8, rail_3v3d, u25_current, u21_softstart, u17/u18/u19_startup | tree of `powerup.py` run by `survey.py`; `startup.py` (each regulator alone, Figures 23, 24, 20); 31's buck and U21 models (`survey.py --anchors`) | `sim/survey.json#rows.t7_*`, `#anchors`, `sim/startup.json` | P3 (1V8), P23 (3V3D); the U21 model gap closed by the Figure 20 fit (at the figure's conditions) and C309 in the model | S `test_1v8_ramp_by_hand_*`, `test_3v3d_ramp_by_hand_from_figure_23`, `test_u21_model_at_figure_20_conditions_against_figure_20`, `test_one_u21_start_up_model_across_31_and_32`, `test_buck_typical_soft_start_reproduces_figure_9_4` |
| Cross-rail interfaces at removal | i_fpga_adf, i_adf_refin, u6_clocks, u1_vp, u14_pa_en, i_pa_en, u8_ovdd, the fall order | `survey.py` (every pair of rails the netlist joins, up and down); `powerup.py`, `uncovered.py` | `#rows.d3v3d_over_3v3a`, `d3v3a_over_5v`, `d3v3d_over_5v`, `d3v3d_over_3v0`; `sim/facts.json` | P37 (ADF4158 inputs, REFIN), P38 (VP below AVDD), P41 (PA_EN), P29, P25 | S `test_10v_over_12v_at_removal_by_rc_discharge` (the RC method these rows rest on) |
| Regulator pins | u22_adj, u23_adj, u24_adj, u21_reverse, u51_release, u50_release, ldo_out_in | `powerup.py`, `timing.py`, `survey.py` (with the U21 body-diode variant) | `sim/facts.json#adj_*`, `#u51_margin_*`; `#rows.d10v_over_12v`, `#rows.u21_body` | P27, P39 (U21 OUT above IN), P26 | S `test_u51_release_margin_by_hand_*`, `test_10v_over_12v_at_removal_by_rc_discharge`; Q `test_u51_release_margin_by_hand` |
| ADC pins | i_adc_analog, i_adc_clock, i_adc_control (pulled up and driven high), u45_vcm, i_vcm | `port.py`, `port_rows.py`; `survey.py` (the driven-high sweep of `powerup.py`) | `sim/port.json`, `port_rows.csv`, `#rows.ctl_driven` | N4, N5, N6, P24, P32 | Q `test_stored_runs_pin_*` (the injected current by hand), `test_all_three_fixes_*`; S `test_control_pins_driven_high_by_hand` |
| Other | i_adf_muxout, u10_vtune, usb_parts, i_usb, flash, rails' overshoot (rail_12v .. rail_10v) | `survey.py`, `uncovered.py` | `#rows.d3v3a_over_3v3d_up`, `#rows.v10_setpoint`, `#rows.over_*` | P40 (MUXOUT), P28, P31; u10_vtune deep dive: the set point and ripple by hand in the test | S `test_vtune_set_point_and_ripple_by_hand`, `test_overshoot_headroom_*`, `test_vbus_into_bcbus7_by_hand` |

## Reads from other analyses

| From | What | Used for |
|---|---|---|
| analysis 31 | `analysis/31_power/netlist.py` (the export), `analysis/31_power/sim/currents.json`, `analysis/31_power/local_temperature.csv`, `analysis/31_power/dcbias_cl21a106.csv`, `analysis/31_power/datasheet.py` (constants), `analysis/31_power/sim/sv_buck_u17_step.cir` (and U18, U19), `analysis/31_power/sim/sv_ldo_u21_step.cir`, `analysis/31_power/sim/hotplug_input.cir`, `analysis/31_power/sim/hotplug_ltspice.json` | loads per rail, divider and capacitor temperatures, rail capacitance, the start-up anchors, the plug-in bound |
| `analysis/targets/` | the 12 V range | the 12 V edge |

One start-up model per part: the buck's typical soft start at the sheet's typical 4.0 ms (Figure 9-4 is drawn at it), and U21's
reference as an exponential with tau = `startup.fit_fig20()['tau_per_nf_ms']` x C95 instead of equation 1's linear ramp. 32
makes both changes in its own models (`powerup.params`, `startup.TPS7A49`) and runs 31's files with them only as anchors. This
holds for the buck and for U21 as a whole: since the audit review fix (2026-12-13) 32's U21 has the board's R306, R307 and
C309 (the feed-forward capacitor) as 31's has (`startup.tps_lines`), and the two agree (`sim/survey.json#anchors.u21`,
`test_one_u21_start_up_model_across_31_and_32`).

## Read by

`docs/findings.md` (P3, P23 to P32, P37 to P41, N4 to N6, through `analysis/30_requirements/findings_register.yaml`;
`tests/test_findings.py` compares the evidence with `sim/facts.json`), `analysis/INDEX.md`, and the decisions of ana-09.

## What to plot and what to expect

Open with `./run --sim-gui ltspice analysis/32_sequencing/sim/<name>.asc` (the board circuits need `lp5907.lib`, see
Simulations and models). The schematics are drawn with wires (tools/asc_draw.py), one row per rail; a picture without
LTspice: `./run uv run python tools/asc_draw.py --png analysis/32_sequencing/sim/<name>.asc` (writes `build/<name>.png`).

| Circuit | Plot | Expect |
|---|---|---|
| `sim/ldo_u23.asc` | `V(out)` | 1.62 V (90 % of 1.8 V) 42.9 ms after the reference settles; 1.651 V (90 % of its final 1.834 V) at 46.4 ms |
| `sim/ldo_u22.asc`, `sim/ldo_u24.asc` | `V(out)` | 90 % of 5 V and 3.3 V at about 18.6 and 18.1 ms (typical) |
| `sim/tps_u21.asc` | `V(out)`, `V(fb)` | 10 % to 90 % of 10.07 V in about 8.4 ms: the reference (tau ln 9 = 7.4 ms, Figure 20's fit at 10 nF) lagged by C309 across R306 (1.5 ms); `V(fb)` follows the reference |
| `sim/ldo_fig23.asc`, `sim/ldo_fig24.asc` | `V(out)` | Figure 23: 90 % at 0.18 ms; Figure 24: 90 % of 3.3 V at 56.7 ms |
| `sim/powerup_asbuilt.asc` | `V(v1v0)`, `V(v1v8)`, `V(v3v3d)`, `V(v3v3a)`, `V(v10)`, `V(v12)` | 1V0, then 1V8 (about 43 ms ramp), then 3V3D after U51 (about 20 ms later); after the removal at 150 ms 1V0 falls first and 10V stays above 12V by about 6.4 V |
| `sim/powerup_case.asc`, `sim/port_all_case.asc` | the pins of U8 against `V(v3v0)` | with the fixes the analog pins stay inside VDD + 0.3 V at power-up |

## What if (three examples, rerun)

Each writes only `build/whatif/<tag>/` (`--fresh` empties a stale scratch copy first); output of 2026-12-12 on the models of
this pass (the 90 % times in ms after 12 V is applied; the analytic engine prints first, LTspice below it):

```
./run --sim-batch python3 analysis/32_sequencing/run.py --case u17s_u18s_ldos --set C97=100n --fresh
#   90 % time, ms                           1V0      1V8     3V3D     3V3A   U23 EN   U25 EN
#   LTspice u17s_u18s_ldos_if0_nosink_     5.29    38.01    63.08    28.28    24.99    62.89
#   pins: worst over the LTC2292 limit +0.439 V; ADJ lowest {'U22': -0.64, 'U23': -0.12, 'U24': -0.65} V
#   (committed slow corner: 1V8 at 85.81, 3V3D at 128.89; with C97 at 100 nF 1V8 is up 48 ms sooner and U23's ADJ
#   stays at -0.12 V: the P3 option, and it also clears P27 for U23)

./run --sim-batch python3 analysis/32_sequencing/run.py --case u17s_u18s_ldos --set adapter=1000 --fresh
#   LTspice u17s_u18s_ldos_if0_nosink_     5.34    85.86   128.94    28.33    25.04   128.75
#   pins: worst over the LTC2292 limit +0.432 V; ADJ lowest {'U22': -0.62, 'U23': -0.55, 'U24': -0.65} V
#   (the adapter's 1000 uF left on 12 V: power-up unchanged; its slow fall is where P38 and P41 come from)

./run --sim-batch python3 analysis/32_sequencing/run.py --case u17f_u18f_ldof --set tss17=5.4 --fresh
#   LTspice u17f_u18f_ldof_if0_nosink_     5.23    36.14    58.09     3.81    24.93    57.91
#   pins: worst over the LTC2292 limit +0.417 V; ADJ lowest {'U22': -0.51, 'U23': -0.56, 'U24': -0.49} V
#   (U17 at the sheet's slowest soft start on the fast corner: 1V0 later, the order 1V0, 1V8, 3V3D kept)
```

## Read in this order

The writeup's Survey section and its flagged rows, then section 4 (the whole tree), then the deep dives (sections 3, 5 to 8).

## Rebuild everything

The report and deck rebuild from the stored results in a minute and need no simulator:

```
./run tools/build_report.py analysis/32_sequencing
```

It reads `sim/*.json` (the stored results of the runs below), `limits.py`, `port_rows.csv` and the findings register, and writes
`build/` (figures, tables, `facts.json`), `deck.yaml`, and `reports/32_sequencing.pdf`, `.pptx` and `32_sequencing_ppt.pdf`
(not committed). It stops when the data is stale (`freshness.yaml`: an input's sha256 differs from `freshness.sha256.json`, or
`run.py --check` fails).

## Rerun everything

Prerequisites: the datasheets and model files are fetched (`./run python3 tools/fetch_sources.py`; the runs need
`datasheets/files/ti/snvmap8.zip`, the TI LP5907 model), and the `fmcw3-sim` image is built (the `--sim-batch` mode of `./run` runs it with
Xvfb; spicelib sets up Wine before it is imported, in `simcache.py`). Then, from the repo root:

```
./run --native python3 analysis/32_sequencing/startup.py --inputs          the board facts from kicad/ (kicad-cli) -> sim/startup_inputs.json
./run --sim-batch python3 -u analysis/32_sequencing/run.py --full          every simulation (about 15 min cold, 3 jobs)
./run --native python3 analysis/32_sequencing/circuits.py                  the netlist and schematic pairs in sim/
./run --native python3 analysis/32_sequencing/port.py --rows               port_rows.csv
./run --sim-batch python3 -u analysis/32_sequencing/uncovered.py --runs   the runs the audit added -> sim/uncovered.json
./run --sim-batch python3 -u analysis/32_sequencing/traces.py             the waveforms of the timing diagram -> sim/traces.json
./run --native python3 analysis/32_sequencing/verdicts.py --facts           every number the report and deck quote -> sim/facts.json
./run tools/build_report.py analysis/32_sequencing
```

`startup.py --inputs --check` compares the committed board facts with the export and writes nothing (`run.py --check` runs it
with the other checks). Every LTspice case is cached by the sha256 of its netlist in `build/cache/sim/` (gitignored): a case two
scripts share (the board as built in powerup.py, options.py and port.py) is simulated once, and a rerun simulates only what
changed. `run.py --full --cold` empties the cache first. Measured: see `build/runtime.json` after a run.

One script at a time (each takes `--jobs N`, default 3, never above 4, and prints an estimate first):

```
./run --sim-batch python3 -u analysis/32_sequencing/startup.py          the focused check of each regulator -> sim/startup.json
./run --sim-batch python3 -u analysis/32_sequencing/powerup.py          the corner set -> sim/powerup.json
./run --sim-batch python3 -u analysis/32_sequencing/options.py          the 100 nF bypass option -> sim/options.json
./run --sim-batch python3 -u analysis/32_sequencing/port.py             the fixes -> sim/port.json
./run --native python3 analysis/32_sequencing/timing.py                  the analytic engine against the runs -> sim/timing.json
./run --native python3 analysis/32_sequencing/verdicts.py --facts        every verdict number -> sim/facts.json
./run --native python3 analysis/32_sequencing/options.py --print         the option tables (no simulator)
./run --native python3 analysis/32_sequencing/port.py --print            the fix tables (no simulator)
```

## Review and what if

```
./run --sim-batch python3 analysis/32_sequencing/run.py --review                       two extreme corners, IF off, about 15 s
./run --sim-batch python3 analysis/32_sequencing/run.py --case u17s_u18s_ldos           one case, under a minute
./run --sim-batch python3 analysis/32_sequencing/run.py --case u17s_u18s_ldos --set tr12=10 --set U50.td=28 --set C97=100n
./run --native python3 analysis/32_sequencing/run.py --case u17s_u18s_ldos --show       the stored case and the analytic times
./run --native python3 analysis/32_sequencing/timing.py --show                          the analytic pre-screen only
```

The analytic pre-screen (`timing.py`: R x C x ln for each ramp, the supervisor releases, the shift from the 12 V ramp, the U51
release margin, the 3V3D ramp, the slow 12 V fall, ADJ below ground) prints first; LTspice then confirms it. `--review` and
`--case` never write `sim/`: the review goes to `build/review/`, a what-if to `build/whatif/<tag>/` (tools/whatif.py).

`--set` names of `run.py --case`: `tr12` (12 V rise, ms), `tss17` `tss18` `tss19` (buck soft start, ms), `uvr` `uvf` (buck UVLO,
V), `ton` (LP5907 turn-on, us), `von` (LD39200 EN threshold, V), `U50.td` `U51.td` (supervisor delays, ms, separate), `U50.vit`
`U51.vit` (thresholds, V), `U50.hys` `U51.hys` (hysteresis, fraction), `capk` (rail capacitance min / typ / max), `adjk` (divider
corner typ / fast / slow / vf_min / vf_max), `if` (IF envelope, peak mixer V, or `fs`), `u39` (nosink / ti), `fix` (none, chosen,
f3a, f4e, en, ...), `pon` (1: DS181 Table 6 power-on currents), `adapter` (adapter bulk capacitance, uF), `t_off` `tstop` (ms),
and any part value by refdes (`C97=100n`, `R45=47k`, `R15=68`).

## Simulations and models

In the order they run. The export of `kicad/` is read through `analysis/31_power/netlist.py` (kicad-cli, natively); the sim image has
LTspice but no kicad-cli, so the native steps write `sim/netlist.json` and `sim/startup_inputs.json` for the image to read.

- `powerup_board.py`: the board facts (values, nets) from the export; `verify()` lists any difference between what the models assume and the export.

```
./run --native python3 analysis/32_sequencing/powerup_board.py
./run --native python3 analysis/32_sequencing/powerup.py --netlist-only
```

- `limits.py`: every limit with its datasheet and page, written before any result (open limits are marked open). `./run --native python3 analysis/32_sequencing/limits.py` prints the table.
- `startup.py`: each adjustable LD39200 (U22, U23, U24) and the TPS7A4901 as a behavioural LTspice model with its divider and bypass capacitor, against the hand solution
  tau = R1 x CBYP and the datasheet's Figures 23 and 24 (`ld39200_fig23.csv`, `ld39200_fig24.csv`, read by `read_fig24.py`). Writes `sim/startup_inputs.json` and `sim/startup.json`.

```
./run --native python3 analysis/32_sequencing/startup.py --inputs
./run --sim-batch python3 -u analysis/32_sequencing/startup.py
```

  Its corners: every sign combination of R1 and R2 tolerance and TCR, VADJ, IADJ, CBYP (bounded minimum or physical maximum)
  and the board cold or hot, in the three temperature cases of analysis/31_power (ambient, local typical, local worst,
  resistors clamped at 155 C). `seqdata.py` holds every datasheet number with its sheet and page and every assumption with its
  reason (the bounded DC-bias loss of a capacitor with no curve, the physical maximum, the adapter's bulk capacitance).
- `timing.py`: the analytic engine (see Review and what if); `simcache.py`: the LTspice cache.
- `powerup.py`: the whole tree through power-up and 12 V removal, over the corner set: eight power corners x IF off / IF envelope x
  two U39 models x two fix sets, the supervisor ends (U50 and U51 each early or late), mixed corners, the power-on currents, the
  slow 12 V fall and the lowest final 1V8. Writes `sim/powerup.json`. It builds on the shared models of `powerup_sim.py` (LD39,
  the LP5907 wrapper), copied here from the 1-RX analysis (which keeps its copy as the record), its own BUCKD (with the maximum
  duty cycle) and TPS3808S (a smooth timer stop), and `bat54c.py` (the BAT54C diode fitted to `bat54c_curves.csv`). The IF is
  its peak envelope, not the 200 kHz sine (the docstring gives the reason); the step is 20 us.

```
./run --sim-batch python3 -u analysis/32_sequencing/powerup.py [--review] [--jobs N]
```

- `verdicts.py`: the worst case over the corner set against `limits.py`: rail order, ramp window, supervisor release, VCCO minus VCCAUX, pin margins. `passcheck.py` is the pass check on a waveform. `sequence.py` (with `sequence.csv`, `fixes.csv`, `place_fix.csv`) is the 1-RX order map, kept as the record.

```
./run --native python3 analysis/32_sequencing/verdicts.py
```

- `options.py`: C97, C96, C99 at 100 nF over the corner set. Writes `sim/options.json`.

```
./run --sim-batch python3 -u analysis/32_sequencing/options.py [--jobs N]
./run --native python3 analysis/32_sequencing/options.py --print
```

- `port.py` and `port_rows.py`: the clock divider (F3a), the clamp diodes (F4e) and the enables from 3V0 sized for the LTC2292 and simulated with and without each; `port_rows.csv` holds the rows for the first change list. `chosen_sim.py` is the 1-RX run of the same fixes, kept for the record.

```
./run --sim-batch python3 -u analysis/32_sequencing/port.py [--jobs N]
./run --native python3 analysis/32_sequencing/port_rows.py
```

- `circuits.py`: writes and checks the LTspice schematics that go with the netlists. Each simulated circuit has a netlist and a schematic, at the typical corner (the other corners, options and fix
  variants are the same circuits with other element values, written by the same functions): `sim/powerup_asbuilt.cir` with `sim/powerup_asbuilt.asc` (the board as built, which step 4's verdicts come from),
  `sim/powerup_case.cir` with `sim/powerup_case.asc` (the board with the chosen fixes), `sim/port_all_case.cir` with `sim/port_all_case.asc` (the board with all three fixes),
  `sim/ldo_u22.cir` with `sim/ldo_u22.asc`, `sim/ldo_u23.cir` with `sim/ldo_u23.asc` and `sim/ldo_u24.cir` with `sim/ldo_u24.asc` (each adjustable regulator alone), `sim/tps_u21.cir` with `sim/tps_u21.asc` (U21 alone),
  `sim/ldo_fig23.cir` with `sim/ldo_fig23.asc` and `sim/ldo_fig24.cir` with `sim/ldo_fig24.asc` (the datasheet's test circuits), with the symbols `sim/seq_*.asy`. The schematics are drawn with wires by the
  shared drawer `tools/asc_draw.py`: one row per rail, the signal path left to right, each regulator, supervisor and E/S/D part a block with its `seq_*.asy` box (inputs left, outputs right), the
  divider's bypass capacitor drawn across the top resistor, labels only for ground, supplies, long returns and the nets a directive or expression names; the 1V0 row follows the sequence U17, U50,
  U23, U51, U25. The drawer and the test compare each pair with the shared reader (`asc_draw.read_asc` / `check_files`), and LTspice itself reads every `.asc` back: `circuits.py --ltspice` (sim image) has LTspice write the netlist of each schematic and compares it with the
  `.cir` (`asc_draw.readback_diff`: elements, nodes, values, directives; unnamed nets by topology; LTspice's default `.model D D` and `standard.dio` ignored) into `sim/ltspice_readback.json`, with the sha256 of the files it read; the test fails when a file changed since.
  `circuits.py` writes the schematic from the netlist, and `--check` fails if a committed file differs.

```
./run uv run python analysis/32_sequencing/circuits.py --check
./run --sim-batch python3 -u analysis/32_sequencing/circuits.py --ltspice       LTspice writes each netlist -> sim/ltspice_readback.json
./run --sim-gui ltspice analysis/32_sequencing/sim/ldo_u23.asc
./run uv run python tools/asc_draw.py --png analysis/32_sequencing/sim/powerup_asbuilt.asc      a picture -> build/powerup_asbuilt.png
```

  The board schematics include the TI LP5907 model as `lp5907.lib`, which is not committed: write it beside them first with
  `./run --native python3 analysis/32_sequencing/circuits.py --lib` (from the fetched snvmap8.zip; gitignored).
  Open the schematic with the second command and run the transient (the stop time is on the `.tran` line): at the typical corner
  the node `out` of `sim/ldo_u23.asc` reaches 1.62 V, 90 % of the nominal 1.8 V (what DS181 Table 7 judges), 42.9 ms after the
  reference settles (by hand: 23.45 ms x ln(1.334 / 0.214)), and 1.651 V, 90 % of its final value 1.834 V (VADJ (1 + R45 / R46)),
  at 46.4 ms (23.45 ms x ln(1.334 / 0.183)); the two figures are the same run read at two levels. The other schematics open the
  same way (`sim/powerup_case.asc`: probe `v1v8`, `v1v0`, `v3v3d` for the order; the pins of U8 for the margins).
- `uncovered.py`: the items the audit added that the first pass did not cover (report section 8.1). By hand: USB plugged with 12 V absent (R82, R83, U33), brown-out and fast cycling (U50
  against VDRINT, C97's residual), the flash against TPOR, PA_EN with PUDC_B low, the inrush bound from the charge tables of `analysis/31_power/sim/hotplug_input.cir`, the 3V8 dip at U25's start, and the side
  effects of the BAT54C and the CLK divider. On the tree model (`--runs`, 96 cases, mostly cache hits): OVDD against VDD of the LTC2292 and 3V0 against U39's input, into `sim/uncovered.json`.

```
./run --native python3 analysis/32_sequencing/uncovered.py                          the hand items (printed)
./run --sim-batch python3 -u analysis/32_sequencing/uncovered.py --runs [--jobs N]  -> sim/uncovered.json
```

- `traces.py`: the waveforms of the deck's timing diagram: the three worst cases of the corner set (the slow power corner for
  the rails, the largest analog over-voltage at power-up, the largest over-voltage and widest wrong order at removal), each as
  built and with all three fixes, from the same netlists as powerup.py and port.py (cache hits when the cache is warm, so it
  runs natively then). Writes `sim/traces.json`: the rails from 0 ms to the removal and the first 10 ms after power-up and after
  removal with the LTC2292's VDD and three driven pins. `tests/test_sequencing.py` checks each trace against the stored case.

```
./run --sim-batch python3 -u analysis/32_sequencing/traces.py
```

- `figures.py` with `deck_system.py`, `deck_charts.py` and `deck_methods.py`: the tables, charts, `build/facts.json` and
  `deck.yaml`; it runs no simulator. Every number it prints is a fact of `sim/facts.json` (`verdicts.py --facts`), formatted
  here; `tests/test_sequencing.py` searches the deck code for typed-in numbers. These four files are not inputs of the data
  in `freshness.yaml`: changing how the deck is drawn does not make the data stale.

## Inputs and sources

- `kicad/fmcw3.kicad_sch` exported through `analysis/31_power/netlist.py` (read, never written); the loads of `analysis/31_power/sim/currents.json`; the local temperature of each part in `analysis/31_power/local_temperature.csv`; the capacitor models of `analysis/31_power`.
- Datasheets by manifest id and page: `amd-ds181-artix7-datasheet` (order p.8, Table 7 p.9), `adi-ltc2293-2292-2291-datasheet` (limits p.2, Note 3 p.5), `st-ld39200-datasheet` (Figures 23 and 24 p.13, EN p.7), `ti-tps3808-datasheet`, `ti-tps7a49-datasheet`, `nexperia-bat54-datasheet`.
- `docs/board-changes.md` rows of the 1-RX (rx1-05) and `parts/rx1_changes.csv` for the fixes ported in step 6; the part numbers of the fixes from `parts/out/availability/2026-12-08/lines.csv`.
- The target set (`analysis/targets/`) for the 12 V range.

## Outputs

- `sim/startup_inputs.json`, `sim/startup.json`, `sim/powerup.json`, `sim/options.json`, `sim/port.json`, `sim/timing.json`, `sim/facts.json`, `sim/netlist.json`, `sim/ltspice_readback.json`, `sim/uncovered.json`, `sim/traces.json`: stored results (committed); `sim/facts.json` holds every number the report and deck quote (verdicts, limits with their type, assumptions, corner counts, the worst case of each result, the fix variants, the hand items), each with its unit and source. `freshness.sha256.json`: the inputs they were computed from. `port_rows.csv`: the three change-list rows.
- `sim/*.cir`, `sim/*.asc`, `sim/*.asy`: the circuits, as above.
- `build/`: figures, tables and `facts.json` (generated, gitignored). `writeup.md` and `deck.yaml`: the report text and the deck, to the design-review standard of `docs/design-review-decks.md`: purpose, how it was checked, the system picture and the two timing diagrams, the corners, six Methods groups, the bottom line, the decision table, one slide per item, risks and actions, and Backup ending on How to reproduce.
- `reports/32_sequencing.pdf`, `.pptx`, `32_sequencing_ppt.pdf`: built, not committed. `docs/findings.md`: P3, P23 to P32 and N4 to N6 end here.

## Tests

- Everything here: `./run uv run pytest tests/test_sequencing.py -q`.
- Time constants, 90 % times and the supervisor times by hand: the tests `test_hand_*` of the same file; the netlist and schematic agreement: `test_circuit_*`; the findings and the correction note: `test_findings_*` and `test_board_changes_note`.
- The findings register: `./run uv run pytest tests/test_findings.py -q`. The deck standard: `./run uv run pytest tests/test_deck_standard.py -q`.
- The 1-RX record that stays with the retired folder: `./run uv run pytest tests/test_rx1_powerup.py -q`.

## Known gaps

- The 0402 470 nF bypass capacitors have no DC-bias curve on file: their minimum takes the bounded loss of `seqdata.CAP_BIAS_RULE`
  (an assumption with its reason), so the fast end of the 1V8 ramp rests on that bound.
- The LD39200 sheet gives the start-up of Figure 23 and ISC as typical only, and IADJ with no maximum (100 nA is taken): the 3V3D
  ramp and the U51 release margin have no published spread. The ADJ pin's protection diode is assumed (the sheet shows none).
- Runs are not windowed: with the IF as its envelope a whole 0 to 185 ms case takes a few seconds, so windows would save little.
- No LTC2292 pin has a continuous clamp-current rating on file (finding P24): the 100 mA of Note 3 (p.5) is a latch-up test figure for the analog inputs ("can handle input currents of greater than 100mA ... without latchup"), not a current the part may carry in use, and the logic pins have no figure at all. The runs report every clamp current and judge the voltage (an absolute maximum, p.2) only; a criterion (10 mA proposed, from DS181 Table 2 IIN) is the user's decision. `limits.LIMIT_TYPE` gives the type of every limit, and `limits_used.csv` carries it.
- The clamp diodes inside the LTC2292 are not specified (Note 3 says they exist, not their current against voltage): weak, typical and strong diodes of assumed Is and Rs bracket them, so the size of each over-voltage and clamp current rests on that assumption.
- The real ramp of 3V3D and the order at a sudden 12 V loss are not measured; they need the bench.
- The bucks are ideal sources (50 mohm, a current limit) with no inductor or control loop, so the rails of the model rise monotonically by construction; the 3V8 dip when U25 starts is bounded by hand
  (`uncovered.py`), not simulated.
- Not settled by any sheet on file: a back-power path through the FT2232H's CBUS pins with USB plugged and 12 V off (P28); the LTC2292 with OVDD above VDD (P29: its absolute maximum table is stated at OVDD = VDD);
  the pulse ratings of CON2 and FB11 for the plug-in current (P31).
- The LP5907 and LT6231 models are the vendor's files; their schematic symbols are drawn here as boxes.
- LTspice has read every `.asc` back (`sim/ltspice_readback.json`, 2026-12-09); before that the agreement rested on the Python re-reader alone, and the step 7 Log note saying LTspice had read them was wrong (audit A9).
- The U21 start-up is fitted to Figure 20, its only start-up curve: fitted, not validated, and typical only (tau scaled with
  C95 for the corners). The sheet states no reverse current OUT to IN: the body diode of the variant (`seqdata.U21_BODY`) is
  assumed, so the reverse current at removal rests on it (P39).
- The ADF4158's MUXOUT state before programming is not on its sheet: the row is judged with MUXOUT high (P40).
- `powerup_sim.py`, `chosen_sim.py`, `sequence.py`, `bat54c.py` and `passcheck.py` are also in `analysis/15_rx1_powerup` (copied, not moved; see that README); a test fails if the copies diverge.
