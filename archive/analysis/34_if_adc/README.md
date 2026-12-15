# 34_if_adc: runbook

The receive path of the 2-RX board from the mixer output to the decimated samples (directive ana-04): the IF response and its
corners, the noise of the IF amplifier and the ADC against the mixer's, the range the thermal floor allows for the required chirp,
what aliases into the output band and the decimation filter the firmware needs, the headroom at the ADC, and three options for the
IF stage (evaluated, not applied). It replaces the IF and ADC input models of `analysis/16_adc_2rx` and `analysis/11_board_1rx`
(moved here); the 1-RX board is shelved and not analysed. Findings I1 and I3 of `docs/findings.md`.

## What this answers

Does the receive path of the 2-RX board, from the mixer outputs through the IF amplifier and the converter to the FPGA pins,
pass the signal, keep its noise, levels and pin voltages inside their limits, typical and at the worst case, part by part?

Status: survey added by the audit of 2026-12-12 (ana-04-audit, stage 1); stage 2 and the independent check's fixes (2026-12-13) added
the system rows and the deep dives restart, overdrive, thermal and levels.
Report: `reports/34_if_adc.pdf`, deck `reports/34_if_adc_ppt.pdf` (built, not committed).

## Survey

`coverage.yaml`: the IF amplifier and converter sheets (opamp_amp, adc) with the mixer IF outputs, the amplifier
outputs, the VCM nets, the clock, enables, data bus and overflow nets to the FPGA, the converter's own strap and input nets and
the rails `/3V3A`, `/3V3D`, `/3V8` and U45's summing nodes, plus six system rows (the decimator, REQ-10; the output rate,
REQ-03; the folded floor; the noise figure; the range; the buck tone): 89 parts and 49 nets in 30 rows, none excluded (the clock
source is on the clock sheet, ana-06; the bus timing is ana-07); `survey: strict`. On 2026-12-13: simulated 8, calculated 20,
datasheet 1, not evaluated 1; Gap 12, Marginal 2, Decision needed 1, Not checked yet 1, Above reference minimum 1, Meets 8,
Information 5; 15 flagged, each naming its deep dive (an evaluation of `review.yaml`) and its finding. The deck's bottom line
has one item per Gap and Marginal row, so its counts are the survey's. The headroom and leakage verdicts are conditional on
the placeholders of the target set (the 40 dB isolation, a 1 square metre target at the 10 m nearest range).
The survey's own models:

- `large_signal.py` (LTspice, the vendor LT6232 model): overdrive at +18 and +32 dBFS, the TX-leakage restart at each ramp of
  the as-built chirp and of the target set's ramp, the lowest-gain corner's noise, and both channels with every part drawn
  inside its tolerance (`sim/large_signal.json`; circuits `sim/ls_overdrive`, `sim/ls_chirp`, `sim/ls_match_b` `.cir`/`.asc`).
- `survey.py`: rails at each part, U39's dropout, straps, logic levels, U45's input range and grade, pads, and each headline's
  spread split into the share inherited from ana-03 and this analysis's own (`sim/survey.json`).
- `rf_inputs.py`: the RF chain's figures of record (33's survey cascade), one number per quantity.
- `data/corners.yaml`: the one corner table, every factor, placeholder and inherited figure with its range and source.

```
./run --native python3 tools/coverage.py analysis/34_if_adc --check
./run --native python3 tools/coverage.py analysis/34_if_adc --show --flagged
./run --native python3 tools/coverage.py analysis/34_if_adc --missing
```

## Evaluation map

One row per evaluation of `review.yaml` (each deep dive of a flagged survey row is one). Results are the committed files;
figures are in `build/` (made by `figures.py`); slides are those of `deck.yaml` today (method slides of the evaluation, then
the result slide of each check that names it); findings are rows of `docs/findings.md`. The survey's own tests are
`tests/test_if_adc_survey.py`; the step tests `tests/test_if_adc.py`. Every model named is run natively (`--native`)
unless it says `--sim-batch`.

| Evaluation | Survey rows | Inputs | Command | Results | Figure | Slides | Findings | Test (`-k`) |
|---|---|---|---|---|---|---|---|---|
| response | if_lc_filter, adc_input_cm, adc_driver_rc | `kicad/` netlist, `adc_numbers.py` (sheets), 31's `rail_voltage.csv`, `local_temperature.csv` | `if_model.py`, `if_cases.py`, `--sim-batch adc_input_sim.py`, `if_chain.py` | `sim/if_sim.json`, `sim/if_chain.json`; circuits `sim/if_chain.asc`, `sim/if_settle.asc` | `m_gain.png` | 17-21; 70, 74 | I2, I6, I11 | `test_if_adc.py -k "gain or corner or settl"` |
| noise | if_gain_net, u45_grade, sys_nf, sys_floor | `sim/if_sim.json`, 33's `survey_cascade.json`, `rx_path.json`, `data/*.coe` | `noise.py` | `sim/noise.json` | `m_floors.png` | 22-27; 69, 84 | I1, I3 | `test_if_adc.py -k "noise or fold or floor"`; survey `-k "noise_figure"` |
| range | sys_range | `sim/noise.json`, targets | `range_model.py` | `sim/range.json` | `m_range.png` | 28-32; 81 | I10 | `test_if_adc.py -k "range or radar or window"` |
| alias | sys_decimator, sys_rate, sys_buck | `sim/if_chain.json`, the firmware's `fir_hpf_400khz_gain16.coe`, 31's `bucks.json` | `decimator.py` | `sim/decimator.json`, `data/fir_lp_*.coe` | `m_alias.png` | 33-38; 67, 68, 83 | I1, N3, I8 | `test_if_adc.py -k "flat or candidate or excess or fir20 or tone"` |
| headroom | adc_headroom, mixer_if_nets | `sim/if_chain.json`, `rf_inputs.py` (33), targets (placeholders) | `headroom.py` | `sim/headroom.json` | `m_headroom.png` | 39-42; 71 | I9, I7 | `test_if_adc.py -k "headroom or full_scale or leakage"`; survey `-k "headroom or leakage"` |
| options | if_lc_filter, if_gain_net | the nodal model, `sim/noise.json` | `options.py` | `sim/options.json` | `m_options.png` | 43-47; 82 | I3, I9 | `test_if_adc.py -k "option"` |
| restart | mixer_if_nets, if_dc_blocks | `sim/large_signal.json` (LTspice), firmware record of the as-built ramp | `--sim-batch large_signal.py`, `restart_options.py` | `sim/large_signal.json` (chirp), `sim/restart_options.json` | `restart.csv` table | 48-50; 72, 73 | I9 | survey `-k "restart"` |
| overdrive | adc_pins_overdrive | 31's rails, `sim/large_signal.json` (overdrive) | `--sim-batch large_signal.py`, `survey.py` | `sim/large_signal.json`, `sim/survey.json` (overdrive); circuit `sim/ls_overdrive.asc` | `overdrive.csv` table | 51-53; 75 | I12 | survey `-k "overdrive"` |
| thermal | u45_grade | 31's `local_temperature.csv`, LT6232 sheet (current, theta JA) | `survey.py` | `sim/survey.json` (u45_grade, u8_grade, u39) | `thermal.csv` table | 54-56; 76 | T2, T7 | survey `-k "junction or grade"` |
| levels | adc_clock, adc_ctrl, adc_ovdd, u45_supply | 31's `rail_voltage.csv`, the converter's and the amplifier's sheets | `survey.py` | `sim/survey.json` (logic_in, rails, u45_supply) | `levels.csv` table | 57-59; 77-80 | N4, N5, I13 | survey `-k "logic or supply"` |
| (survey, loop) | u45_loop | the vendor LT6232 model | `--sim-batch loop_gain.py` | `sim/loop_gain.json`; circuit `sim/lg_loop.asc` | survey table | 4-8 | none | survey `-k "loop_gain"` |

## Reads from other analyses

- Analysis 33 (`rf_inputs.py`, the only reader): `analysis/33_rf_chain/sim/survey_cascade.json` summary keys `tx_typ_5p8_dbm` (TX typical),
  `tx_high_max_dbm` (TX high), `tx_low_min_dbm` (TX worst over tolerance), `tx_low_local_min_dbm` (TX worst with the local
  temperature), `rx1_gain_typ_5p8_db` and `rx1_nf_fe_typ_db` (front end typical), `rx1/rx2_gain_high_max_db` (gain high),
  `rx1/rx2_gain_low_min_db` and `rx1/rx2_nf_fe_worst_db` (gain low, NF worst); `rx_path.json` `paths.rx_p2.<case>` `g_core_db`,
  `nf_core_ssb_db` (the mixer core); `overload.json` `handover` (leakage delay, beat frequencies).
- Analysis 31: `rail_voltage.csv` (3V3A at U45, ADC 3V0 and 3V3D at U8, 3V8 at U39), `local_temperature.csv`
  (`t_local_typ_max_c`, `t_local_max_c`; commit 171f1d6), `analysis/31_power/netlist.py`.
- The firmware checkout `runs/fnd-01/fw` (commit cb7f097): `fir_hpf_400khz_gain16.coe`, `fir_compiler_0.xci`.

## Read by

- Analysis 35: `sim/noise.json` (the IF-band noise, compare.py and effects.py), `if_model.py`, `ifdata.py`. The audit changed
  `noise.json` (the mixer cases from 33's cascade; the worst cases' IF noise from the lowest-gain corner); `if_model.py` did not change.
- Analysis 30: the findings register (I1 to I14, T2, T7) and `docs/board-parameters.md` (BP-09 to BP-26).

## Read in this order

`coverage.yaml` (the survey), `data/corners.yaml`, `rf_inputs.py`, `large_signal.py`, `survey.py`, then the table below in
its order (`if_model.py` first).

| # | Evaluation | Script | Writes |
|---|---|---|---|
| 1 | IF chain: netlist check, corners, LTspice AC, noise, settling, swing | `if_model.py`, `if_cases.py`, `adc_input_sim.py`, `if_chain.py` | `sim/if_chain.net`, `sim/if_chain.asc`, `sim/if_sim.json`, `sim/if_chain.json` |
| 2 | Noise to the decimated output | `noise.py` | `sim/noise.json` |
| 3 | Range for the required chirp | `range_model.py` | `sim/range.json` |
| 4 | Aliasing and the decimator | `decimator.py` | `sim/decimator.json` |
| 5 | Headroom and the consistency of the IF band | `headroom.py` | `sim/headroom.json` |
| 6 | Options for the IF stage | `options.py` | `sim/options.json` |

## Rebuild everything

```
./run --native python3 analysis/34_if_adc/run.py           # every model in order; no simulation runs (LTspice from the cache), about two minutes
./run --native python3 analysis/34_if_adc/run.py --check   # each model checked against the committed data, nothing written
./run tools/build_report.py analysis/34_if_adc             # the report and deck from the committed data
./run tools/build_report.py analysis/34_if_adc --check     # the deck against the template and the standard, nothing built
```

`run.py` runs `if_model.py` (the netlist check), `if_cases.py`, `if_chain.py`, `noise.py`, `decimator.py`, `range_model.py`,
`headroom.py`, `options.py`, then the survey's `large_signal.py` and `loop_gain.py` (from the LTspice cache: a case not in the
cache stops the run with the `--sim-batch` command that fills it), `restart_options.py` and `survey.py`, in that order, and stops
on the first failure; no loop is between them (each model reads the files of
the ones before it). `--from NAME` starts at a model; `--show` prints each model's tables from the committed data. A whole run
also writes `freshness.sha256.json`, the hash of every input named in `freshness.yaml`; `tools/build_report.py` compares it with
the inputs now and names stale data.

The LTspice stage of step 3 (`adc_input_sim.py`, 24 netlists, cached by their hash in `build/cache/sim/`) is not in `run.py`: it needs the
simulator image and `run.py` runs natively (the sim image has no `kicad-cli`). It is needed only when a part value, a target or
the netlist changed the circuit; its stored result `sim/if_sim.json` is an input of everything after it. The order then is the
three commands under "Simulations and models" (the cases, the batch run, then `run.py --from if_chain`).

The report build runs `figures.py`: it reads the committed results through `ifdata.py`, which records where each number comes
from, and writes the charts, the tables and `build/facts.json`; then `tools/deckkit.py` lays out `deck.yaml` and `build/sources.csv`
(per slide, each number with its data file, key, model and input) from `review.yaml` (the deck's words, its checks with their limits,
decisions and risks; never edit `deck.yaml`). `writeup.md` is the report text with `{{fact:KEY}}` and `{{table:F.csv}}`
placeholders. The deck is a design review (`docs/design-review-decks.md`). The template `reports/templates/CPSL@Duke_Template.pptx`
is not committed; keep a copy at that path. `./run python3 tools/where.py` finds a number's source in `build/sources.csv`.

## Simulations and models

In the order they run. Each runs alone and prints its table (`--show` reads the committed file, `--check` writes nothing).

1. Netlist check and analytic gain, `if_model.py`: the IF chain of both channels (U29 IF port, R53/R54 pull-ups, L12 to L15,
   C13, C36, C9, C16, C37, C38, U45 LT6232, R97/R99 and C163/C165 into U8 LTC2292) read from `kicad/` by
   `analysis/31_power/netlist.py`; fails when a refdes, value, MPN code or net differs from the model. Nodal complex solve of the
   half circuit and the envelope over every sign combination of the 11 tolerance groups at both ends of the ambient range (the
   second method the tests compare LTspice with). Source: `adi-adl5802-datasheet`, `adi-lt6232-datasheet`, the part sheets named in the file.
   `./run --native python3 analysis/34_if_adc/if_model.py --show`
2. The circuit and its corners, `if_cases.py`: writes `build/cases.json` (every netlist of the LTspice stage) and the committed
   circuit `sim/if_chain.net` with its schematic `sim/if_chain.asc` (typical corner, channel A, one set of elements written both ways;
   `tests/test_if_adc.py` reads the schematic back and compares them). The schematic is drawn by `tools/asc_draw.py` with wires:
   a row for the supplies and the VCM source, then each leg left to right (source, pull-up above, 0 ohm link, inductor, DC block,
   1 k, the op-amp with its 10 k || 5 p above it, 0 ohm link, 49.9 ohm, the ADC pin and its input network), labels only on ground,
   the supplies, `fn`, `vcm` and the probe nets `pinp`, `pinn`. LTspice reads it back:
   `./run --sim-batch python3 tools/asc_draw.py --readback analysis/34_if_adc/sim/if_chain.asc analysis/34_if_adc/sim/if_chain.net --ignore-directive '^\.options'`;
   a picture without LTspice: `./run python3 tools/asc_draw.py --png analysis/34_if_adc/sim/if_chain.asc` (`build/if_chain.png`).
   The settling bench, the worst settling case (`tran_reset_r200`: the sampler resets through an assumed 200 ohm switch), is
   committed the same way: `sim/if_settle.cir` (the text step 3 simulates) and its wired drawing `sim/if_settle.asc`, with the
   switch box `sim/settle_sw.asy` beside it (the track switch SSW into the sample capacitor CSMP, the reset switch SRST to ground,
   the clocks Vtrk and Vhld on the supplies row). LTspice reads it back as the same circuit:
   `./run --sim-batch python3 tools/asc_draw.py --readback analysis/34_if_adc/sim/if_settle.asc analysis/34_if_adc/sim/if_settle.cir --ignore-directive '^\.options'`.
   Open it: `./run --sim-gui ltspice analysis/34_if_adc/sim/if_settle.asc`, run the `.tran`, plot `V(hp)-V(hn)` against
   `V(pinp)-V(pinn)`: the held sample steps with the 40 MHz clock and follows the 1 MHz tone; the residual after the gain and
   delay fit is 0.55 LSB (`if_chain.py --show`, "settling reset_r200").
   `./run --native python3 analysis/34_if_adc/if_cases.py --show`
3. LTspice, `adc_input_sim.py` (LTspice through the kit's cached runner; the netlists are those of step 2): AC corners, noise, the
   DC operating point at the ADC's bias-output corners, and the transients (settling into the switched sampling load, swing, clip). Batch:
   `./run --sim-batch python3 -u analysis/34_if_adc/adc_input_sim.py [--cold] [--jobs N]` (4 jobs at most; cold, a few minutes; cached, seconds).
   Open the schematic in the GUI: `./run --sim-gui ltspice analysis/34_if_adc/sim/if_chain.asc`; run the `.ac` line and plot
   `V(pinp)-V(pinn)`: the sources (`VSP`, `VSN`, 1.1375 V each) are the Thevenin voltage that puts 1 V differential (`V200`) into
   the mixer's 200 ohm reference load, so the trace is the gain itself: 4.97 V (13.96 dB) at 1 MHz at the typical corner, the
   typical row of the table of `if_model.py --show`. Writes `sim/if_sim.json`; the test `test_ltspice_agrees_with_the_analytic_model` compares it.
4. `if_chain.py`: the three cases of every figure (typical; worst over tolerance and the ambient range; worst with the local
   temperature, clamped at U45's rating) from `sim/if_sim.json`, the analytic model and the datasheet figures; writes `sim/if_chain.json`.
   `./run --native python3 analysis/34_if_adc/if_chain.py --show`
5. `noise.py`: mixer, IF stage and ADC noise kept apart, referred to the mixer's `V200`, folded at 40 MSPS, passed through the
   firmware's filter as built (`../33_rf_chain/data/fir_hpf_400khz_gain16.coe`, response by a direct DFT sum) and an ideal band-limited
   decimator; dBFS per hertz at the ADC input; writes `sim/noise.json`.
   `./run --native python3 analysis/34_if_adc/noise.py --show`
6. `range_model.py`: the radar equation of the target set's chirp against that floor, with the losses named and the usable window;
   no range beyond the alias limit is quoted; writes `sim/range.json`.
   `./run --native python3 analysis/34_if_adc/range_model.py --show`
7. `decimator.py`: the stop band the filter needs for the alias limit (with and without credit for the analog roll-off), the
   as-built filter, the firmware repo's `fir20.coe` (`data/fir_lp_5msps_x8.coe` and `data/fir_lp_8msps_x5.coe` are the candidates it
   writes), and where the buck tone lands; writes `sim/decimator.json` (and the candidates' `.coe`).
   `./run --native python3 analysis/34_if_adc/decimator.py --show`
8. `headroom.py`: the strongest return and the TX leakage against full scale at three cases, the consistency of `if_max_hz`, the
   output rate and the analog response; writes `sim/headroom.json`.
   `./run --native python3 analysis/34_if_adc/headroom.py --show`
9. `options.py`: the IF network impedance scaled for noise, a gain change and a steeper analog alias filter, each on the nodal model
   with its own noise solve; evaluated, nothing applied, nothing under `kicad/` changes; writes `sim/options.json`.
   `./run --native python3 analysis/34_if_adc/options.py --show`

10. `large_signal.py` (survey, LTspice): `--build` natively, then `./run --sim-batch python3 -u analysis/34_if_adc/large_signal.py`
    (81 netlists, about 9 minutes cold, cached by hash); natively with no flag it rebuilds the circuits and the JSON from the
    cache; `--check` compares the committed circuits and the JSON; `--show` prints the committed results. Read back each drawing:
    `./run --sim-batch python3 tools/asc_draw.py --readback analysis/34_if_adc/sim/ls_chirp.asc analysis/34_if_adc/sim/ls_chirp.cir --ignore-directive '^\.options'`
    (likewise `sim/ls_overdrive.asc` with `sim/ls_overdrive.cir`, `sim/ls_match_b.asc` with `sim/ls_match_b.cir`). Open and plot, expect:
    `./run --sim-gui ltspice analysis/34_if_adc/sim/ls_overdrive.asc`, plot `V(pinp)` and `V(qp)`: both flat at about 3.47 V
    (U45 saturated at 3V3A 3.487 V) for the 30 us burst, then the recovery to within 1 LSB about 70 us after it stops;
    `sim/ls_chirp.asc`, plot `V(pinp)-V(pinn)`: clipped at about +-3.3 V from each ramp start (100 us ramp, 10 us gap), the steady
    8 kHz tone itself above full scale (+25 dBFS); `sim/ls_match_b.asc`, run `.ac`, plot `V(pinp)-V(pinn)`: about 15.5 dB at 100 kHz
    (channel B, draw 0, within 0.2 dB of channel A).
11. `survey.py`: the calculated rows, the headline splits, U45's junction estimate and the system rows;
    `./run --native python3 analysis/34_if_adc/survey.py [--check] [--show]`.
12. `restart_options.py` (deep dive of I9, nodal, checked against LTspice): `./run --native python3 analysis/34_if_adc/restart_options.py [--check] [--show]`.
13. `loop_gain.py` (survey row u45_loop, LTspice, the vendor LT6232 model): `--build` natively, then
    `./run --sim-batch python3 -u analysis/34_if_adc/loop_gain.py` (three corners, seconds); read back:
    `./run --sim-batch python3 tools/asc_draw.py --readback analysis/34_if_adc/sim/lg_loop.asc analysis/34_if_adc/sim/lg_loop.cir`.
    Open and plot, expect: `./run --sim-gui ltspice analysis/34_if_adc/sim/lg_loop.asc`, run `.ac`, plot `-V(xp)/V(xi)`: the loop
    gain falls through 0 dB near 49 MHz with its phase near -95 deg there (phase margin 85 deg typical, 83.8 at the low corner).

Every simulated circuit has a batch command (step 3, run in the sim image) and a GUI command (`./run --sim-gui ltspice
analysis/34_if_adc/sim/if_chain.asc`). The other cases of the batch run (the corners, the noise run, the transients) are the netlists
of `build/cases.json`, written by step 2; only the typical AC bench is committed as an `.asc`.

## What if

An analysis is opened, run and modified live in a design review. `run.py --set NAME=VALUE` (repeatable) overrides one input for
one run without editing a tracked file, writes nothing, and prints the committed result beside the new one. Each model that owns
the input runs alone (`tools/whatif.py`); the models after it read the committed files. One case runs in 2 to 5 seconds.

The names:

- `if_model.py` and `headroom.py`: any part of the netlist by refdes (`C13=47p`, `R28=2k`, `L12..L15=4.7u`): the analytic IF gain
  and everything `headroom.py` derives from it. A part that is not in the netlist is an error.
- `headroom.py`: `isolation_db` (TX to RX), `rcs_m2` (target cross-section), `ramp_s` (chirp time), `antenna_gain_dbi`.
- `range_model.py`: `rcs_m2`, `snr_detect_db`, `extra_loss_db` (an atmosphere or polarisation loss, dB) and every target of
  `analysis/targets/default.yaml` (`chirp_duration_s`, `chirp_bandwidth_hz`, `antenna_gain_dbi`, `tx_power_dbm`, `if_max_hz`,
  `sample_rate_hz`): the range table is recomputed (analytic, about a second).
- `noise.py`, `decimator.py`: every target of the set (`sample_rate_hz`, `if_max_hz`, `if_min_hz`); the floors and the filter
  requirement are recomputed. The ambient and a part value reach them only through the LTspice stage (step 3 above), because the
  mixer cases and the IF noise are read from the RF chain analysis and the LTspice results; `options.py` has no `--set`.
  `run.py --set` with a name no model owns stops and lists the names.

Three worked cases (committed value, new value; the whole command prints a table before the lines shown):

- A target changed, the isolation between TX and RX antennas 40 dB (the target set's placeholder) to 30 dB:
  `./run --native python3 analysis/34_if_adc/run.py --set isolation_db=30`
  gives (rerun 2026-12-13 on the RF chain of record), for the worst-over-tolerance case, a leakage at the antenna port of -7.46 dBm
  committed and +2.54 dBm now, and for the typical case the as-built leakage at the ADC (80 kHz beat) from 16.1 dBFS to 26.1 dBFS;
  only the leakage rows change. The ramp-start step (I9) scales the same way: `restart_options.py` takes the placeholder from
  `large_signal.json` and has no `--set` yet; its isolation for full scale, 72.5 dB, does not depend on the placeholder.
- A component changed, the filter capacitor C13 (2.2 n) to 47 p:
  `./run --native python3 analysis/34_if_adc/run.py --set C13=47p`
  gives, from `if_model.py`, a typical gain at 2 MHz of 7.80 dB committed and 14.07 dB now (+6.27 dB), at 5 MHz -11.04 and +10.29 dB,
  and, from `headroom.py`, a flatness spread over 20 kHz to 2 MHz of 7.9 dB committed and 2.0 dB now against the 2 dB limit; the
  noise, which that part also changes (a wider noise bandwidth into the ADC), is not in this what-if: it needs the LTspice stage. An
  evaluation for the user, not a recommendation: this is not an option of `options.py`.
- A load changed, a target of 10 m^2 in place of the 1 m^2 default:
  `./run --native python3 analysis/34_if_adc/run.py --set rcs_m2=10`
  gives the return at 10 m of -38.3 dBm committed against -28.3 dBm now, the level at the ADC at that range from -8.0 dBFS to +2.0 dBFS
  (it clips by 2.0 dB; the largest cross-section that reaches full scale at 10 m is 6.24 m^2), and 19 of 60 lines of
  `headroom.py` change. `range_model.py` takes the same name: its range table is recomputed too (the worst case at the required TX power,
  band-limited at the required rate, quoted 808 m committed and 999 m now; 48 of 62 lines change).

## Inputs and sources

- Netlist: `kicad/fmcw3.kicad_sch`, exported by `kicad-cli sch export netlist` through `analysis/31_power/netlist.py` when a model runs.
- Datasheets by id (`datasheets/`, `adi-adl5802-datasheet`, `adi-lt6232-datasheet`, `adi-ltc2293-2292-2291-datasheet`, the 0402 resistor, capacitor and inductor
  sheets): each constant is written once with its sheet and page in `adc_numbers.py` (the ADC) and at the top of `if_model.py`
  (the others), and imported everywhere else.
- Targets and limits: `analysis/targets/default.yaml`, `analysis/targets/limits.yaml`, read through `tools/targets.py` and `tools/limits.py`.
- Other analyses, RF chain (ana-03): one number per quantity across analyses, read through `rf_inputs.py` (ana-04 audit; run it
  for the table). The model of record is 33's survey S-parameter cascade, `analysis/33_rf_chain/sim/survey_cascade.json` `summary`
  (judged over 5.6 to 5.9 GHz); 33's older `tx.csv` / `rx_path.csv` levels are its second method and are no longer read here.

  | Input of this analysis | Case | Key read |
  |---|---|---|
  | front-end gain, antenna port to the mixer RF pins | typical | `summary.rx1_gain_typ_5p8_db` (23.1 dB; RX2 `rx2_gain_typ_5p8_db` 22.9 dB beside it) |
  | | high (headroom, leakage) | max of `rx1_gain_high_max_db`, `rx2_gain_high_max_db` (27.4 dB) |
  | | low (noise, range) | min of `rx1_gain_low_min_db`, `rx2_gain_low_min_db` (17.1 dB) |
  | front-end noise figure | typical, high | `summary.rx1_nf_fe_typ_db` (1.6 dB) |
  | | low | max of `rx1_nf_fe_worst_db`, `rx2_nf_fe_worst_db` (2.4 dB) |
  | mixer conversion gain and SSB noise figure | each case | `rx_path.json` `paths.rx_p2.<case>.g_core_db`, `nf_core_ssb_db` (the cascade stops at the mixer RF pins) |
  | gain and noise figure to the mixer output | each case | computed: front end + core; F = 2 F_fe + (F_ssb - 2) / G_fe (typical 20.8 dB, 4.8 dB) |
  | TX power at the SMA | typical | `summary.tx_typ_5p8_dbm` (23.6 dBm) |
  | | high (both worst cases) | `summary.tx_high_max_dbm` (32.5 dBm, the PA held at its 1 dB point, 0 C) |
  | | low, ambient / local | `summary.tx_low_min_dbm` (7.8 dBm) / `summary.tx_low_local_min_dbm` (7.0 dBm) |
  | leakage delay and beat frequencies (geometry, not a level) | min, typ, max | `overload.json` `handover.delay_ns`, `handover.beat_hz` |
  | Thevenin source of the mixer pins | | `rx_path.json` `handover.source.rho` |

  Also from ana-03: `data/fir_hpf_400khz_gain16.coe` (the firmware's filter, identical to
  `runs/fnd-01/fw/fir_hpf_400khz_gain16.coe` at the commit `docs/firmware-asbuilt.md` names), `analysis/31_power/rail_voltage.csv`,
  `local_temperature.csv`, `analysis/31_power/sim/bucks.json` (the switching tone).
- The firmware repo's `fir20.coe` (`runs/fnd-01/fw/fir20.coe`, read only).
- The anchors that do not come from the model: the LTspice stage against the analytic model, and the earlier models'
  figures (`analysis/16_adc_2rx`) in `sim/if_chain.json` under `anchor_analysis16`.

## Outputs

- `sim/if_sim.json`, `sim/if_chain.json`, `sim/noise.json`, `sim/range.json`, `sim/decimator.json`, `sim/headroom.json`,
  `sim/options.json`, `sim/if_chain.net`, `sim/if_chain.asc` (committed), `data/fir_lp_5msps_x8.coe`, `data/fir_lp_8msps_x5.coe`
  (candidate filters), `freshness.sha256.json` (written by a whole `run.py`).
- `build/` (generated, gitignored): `cases.json`, the charts and tables, `facts.json`, `facts_sources.csv`, `sources.csv`,
  `writeup.expanded.md`, `build/cache/sim/` (the LTspice runs by hash).
- `writeup.md`, `review.yaml`, `deck.yaml` (built from `review.yaml`), `figures.py`, `ifdata.py`; the built `reports/34_if_adc.pdf`, `.pptx`
  and `34_if_adc_ppt.pdf` (not committed).
- `docs/firmware-requirements.md` (the decimation filter the firmware needs), `docs/findings.md` (I1, I3, and what the analysis cannot show).

## Tests

`./run uv run pytest tests/test_if_adc.py -q` (53 tests). Each headline against an independent calculation:

- Gain and corners, against a hand calculation and LTspice: `./run uv run pytest tests/test_if_adc.py -q -k "gain or corner or netlist or asc"`
- Netlist and `.asc` agree: `-k "schematic or ltspice"`; a changed value or net fails: `-k "changed_value or expects"`.
- Noise sum, the fold factor and the filter response against a direct DFT: `-k "noise or floor or fold or filter"`
- Range by the radar equation: `-k range`; aliasing, `fir20.coe` and the tone landing: `-k "decimat or alias or fir or tone"`
- Headroom and the leakage: `-k "headroom or leak"`; the options: `-k option`
- The committed data is current: `-k current`; no part value typed into a model: `-k typed`.

The what-if has its own test: `./run uv run pytest tests/test_if_adc_whatif.py -q`.

## Known gaps

- The LTspice stage is not in `run.py` (see above); a part change reaches the noise, decimator and range only through it.
- The mixer's own noise above 100 MHz, the amplifier's 1/f noise and its 3.3 V noise figures, the FIR's rounding noise and the
  mixer's DC offset and LO self-mixing product are not on the datasheets; each is a row of `docs/findings.md` with the bench
  measurement that settles it (bring-up list of lay-03). The loop stability of the inverting stage with the ADC's switched load is
  checked by the transient only, not by a phase-margin measurement.
- Phase noise on the leakage (ana-06) and supply-borne spurs (ana-05) are not in the floor; the report says so.
- `tools/whatif.py` runs `if_model.py` and `headroom.py` with a part value; the other models' `--set` is "not available" by design.
