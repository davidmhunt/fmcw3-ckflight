# 35_supply_noise: runbook

The ripple and noise that reach each sensitive supply pin of the 2-RX board (VCO and tune line, ADC, mixer pull-ups, IF amplifier,
reference clock), what each does to the radar output in dBFS and at the antenna port, and the PA load step on 5V6 and 5 V. Made by
directive ana-05; it answers finding P5 and the FB4 resonance question.

## What this answers

What do the bucks' and regulators' ripple and the board's load steps do at every supply-sensitive pin of the 2-RX board, and what
does each do to the radar output (a spur at the antenna port against the reference floor), typical and at the worst case, part
by part? Rails, supervisors and pin voltages are judged against their sheet limits.

Status: survey added by the audit of 2026-12-12 (ana-05-audit, stage 1); the deep dives of the flagged rows (stage 2, 2026-12-13)
are the record for the tune line, the PA keying tone, the IF amplifier and ADC supplies, the gain blocks and the DC rows.
Report: `reports/35_supply_noise.pdf`, deck `reports/35_supply_noise_ppt.pdf` (built, not committed).

## Survey

`coverage.yaml`: every part with a pin on a supply rail or on a bead-filtered branch of one (the 12 V input, the three bucks,
the seven linear regulators, every bead, every supply-sensitive pin): 209 parts and 27 nets in 31 rows, the five DNP parts
(C104 on 1V8, C32 on 3V3A, C103 on 5 V, R10 and R69 on 3V3D) excluded; `survey: strict`. On 2026-12-13: simulated 4, behavioural 1, calculated 23, not evaluated 3; 12 flagged, each naming
its finding or its deep dive. The survey's own models:

- `survey.py`: every row of the survey, the effects searched on the effect over `data/corners.yaml` (`--show`, `--worst`,
  `--set ROW=V`, `--check`); writes `sim/survey.json`.
- `if_supply_sim.py` (LTspice, the vendor LT6232 model): U45's channel with 1 V on 3V3A and on the mixer pull-up rail, the
  resistors 1 % apart; writes `sim/if_supply.json`; circuits `sim/ifsupply_va` and `sim/ifsupply_v5` (`.cir`/`.asc`).
  `./run --native python3 analysis/35_supply_noise/if_supply_sim.py --build` then
  `./run --sim-batch python3 -u analysis/35_supply_noise/if_supply_sim.py`.
- `fmcw_td.py`: an independent time-domain check of the FM and AM effect chain (behavioural: a sampled beat, a windowed FFT);
  writes `sim/fmcw_td.json` (run by `survey.py`; `fmcw_td.py --check` reruns the stored cases).
- `data/corners.yaml`: the one corner table, every factor, placeholder and inherited figure with its range, source and the code
  constant it must equal (`tests/test_supply_noise_survey.py` and `tests/test_supply_noise_deep.py` compare them); each assumption
  carries an `assumed:` line, and the leakage delay and isolation are read from analysis 34's table.

## Deep dives

Each flagged row of the survey has a deep dive (review.yaml evaluations dclevels, tuneline, pakeying, gainblocks, ifsupply,
adcsupply), with a second method, the uncertainty and options evaluated and not applied:

- `tune_board.py` (LTspice): analysis 31's 12 V switching circuit (`analysis/31_power/sim/sv_board_12v.cir`, elements unchanged)
  run once per case (four: the converters out of phase, in phase, with the trace inductance, and with every converter at its maximum load), the harmonics at U21's pin by FFT; and an independent nodal solve of the same ladder (`nodal()`), the second
  method. Writes `sim/tune_board.json` (cache `build/cache/tune_board`).
  `./run --sim-batch python3 -u analysis/35_supply_noise/tune_board.py` (`--check` compares, `--show` prints; the JSON is written
  to 12 significant digits so a rerun on another machine compares equal).
- `deep_dives.py`: the tune-line chain per harmonic through U21, U7, its gain, the PLL loop's disturbance transfer (loop filter from
  the netlist, charge pump from the firmware's code and R1) and the range correlation, its worst searched over the clock frequency,
  ESR, capacitance and converter phase; the PA keying tone (LTspice FFT, analysis 31's buck loop as a scale); the IF amplifier (the
  datasheet curve the record, the vendor model the second method); the ADC supply (U39 beyond its graph); the gain blocks'
  sensitivity on the floor; the DC rows split into DC, ripple and a load-step bound. Writes `sim/deep_dives.json`.
  `./run --native python3 analysis/35_supply_noise/deep_dives.py`

```
./run --native python3 analysis/35_supply_noise/survey.py --show
./run --native python3 tools/coverage.py analysis/35_supply_noise --check
./run --native python3 tools/coverage.py analysis/35_supply_noise --show --flagged
```

## Evaluation map

| Evaluation (review.yaml) | Survey rows | Model | Writes |
|---|---|---|---|
| sources | node_12v, buck_1v0, buck_3v8, buck_5v6 | `sources.py` | `sim/sources.json` |
| paths | ldo_u20 to ldo_u25, ldo_u39, ldo_u23, usb_phy | `paths.py`, `paths_sim.py` | `sim/paths.json`, `sim/paths_sim.json` |
| effects | tune, vco, mixer_pullups, ifamp, adc_supply | `effects.py` | `sim/effects.json` |
| loadstep | pa_step | `loadstep.py`, `loadstep_sim.py` | `sim/loadstep.json`, `sim/loadstep_sim.json` |
| options | tune, clock | `options.py` | `sim/options.json` |
| dclevels | ldo_u23, sup_u51, adc_ovdd | `deep_dives.py` | `sim/deep_dives.json` |
| tuneline | tune, node_12v | `tune_board.py`, `deep_dives.py` | `sim/tune_board.json`, `sim/deep_dives.json` |
| pakeying | pa_step | `deep_dives.py` | `sim/deep_dives.json` |
| gainblocks | gain_blocks | `deep_dives.py` | `sim/deep_dives.json` |
| ifsupply | ifamp | `deep_dives.py`, `if_supply_sim.py` | `sim/deep_dives.json`, `sim/if_supply.json` |
| adcsupply | adc_supply | `deep_dives.py` | `sim/deep_dives.json` |
| (survey) | jack, supervisors, gain_blocks, lnas, pa_supply, mixer_am, adc_ovdd, digital_3v3d | `survey.py` | `sim/survey.json` |
| (survey) | ifamp, mixer_pullups (second method) | `if_supply_sim.py` | `sim/if_supply.json` |
| (survey) | tune, vco, gain_blocks (second method) | `fmcw_td.py` | `sim/fmcw_td.json` |

## Read in this order

`coverage.yaml` (the survey), `data/corners.yaml`, `survey.py`, `if_supply_sim.py`, `fmcw_td.py`, `tune_board.py`,
`deep_dives.py`, then the models of `run.py` in its order: `sources.py`, `paths.py`, `effects.py`, `loadstep.py`, `compare.py`,
`options.py`.

## Rebuild everything

```
./run uv run python analysis/35_supply_noise/run.py
./run tools/build_report.py analysis/35_supply_noise
```

Both commands use the same interpreter as the Verify check (both run the venv Python). The data
does not depend on it: the worst corner is chosen by `paths.rank` and `paths.beats` (levels within `paths.TIE_RES`, 1e-6 relative, are a
tie, and a tie goes to the corner earlier in the fixed order of `corner_list`), and every float is written to 14 significant digits
(`paths.dumps`), so the venv Python (numpy 2.x) and the native Python (numpy 1.26) write byte-identical `sim/*.json` (checked
in ana-05 step 8 fix).

The first command runs the six models in order (`sources`, `paths`, `effects`, `loadstep`, `compare`, `options`; no loop), then
`survey` and `deep_dives`, and writes
`sim/*.json` and the committed circuits. It reads the netlist of `kicad/` (through `kicad-cli`), the targets and limits, and the committed
data of ana-01, ana-03 and ana-04. About four minutes (`paths` 45 s, `loadstep` 85 s, `options` 100 s, the rest seconds); no simulator
is needed. The LTspice stage is separate (next section) and its results are committed. The second command builds the report and deck
from `review.yaml` through `tools/deckkit.py`; it stops (or marks the deck STALE with `--allow-stale`) when a data file is older than
its inputs (`freshness.yaml`, record `freshness.sha256.json`).

`run.py --check` compares the committed data with what the models give now and writes nothing; `--show` prints each result table;
`--from NAME` restarts at one model. `build/sources.csv` lists, per slide, each number with its data file, key, model line and input.

## Simulations and models

Every model has the same command line: `--check` (compare, write nothing), `--show` (print the table), `--verbose`, `--set NAME=VALUE`.

- `sources.py`: ripple of each buck (U17 1V0, U18 3V8, U19 5V6) at its output, at the switching frequency and in the fold-back case of the
  1.0 V buck, and the ripple on the 12 V input; Python model on ana-01's buck and input models. Writes `sim/sources.json`.
  `./run --native python3 analysis/35_supply_noise/sources.py --show`
- `paths.py`: the transfer function of each path of step 2 (3V0, 3V3A, 5V, 10V, ADC3V0, 3V3D) as a nodal AC model in numpy: regulators by
  their supply-rejection and output-impedance curves, beads from the vendor models, capacitors with ESR, ESL and DC-bias derating; typical,
  worst and worst-with-local-temperature at every tap, the corner searched, not assumed. Writes `sim/paths.json`, `sim/paths_cases.json`
  and the circuits below. `./run --native python3 analysis/35_supply_noise/paths.py --show`
- `paths_sim.py`: the LTspice stage of the same circuits, a second method. Batch (cached by netlist hash in `build/cache/sim/`, 4 jobs at
  most): `./run --sim-batch python3 -u analysis/35_supply_noise/paths_sim.py [--cold] [--jobs N]`; writes `sim/paths_sim.json`.
  GUI, one path at a time (probe the tap nets named in `sim/paths_cases.json`, for example `Net-(U6-VDD)` for the clock; the AC sweep
  is 1 kHz to 100 MHz and the tap magnitude is the figure of `paths.json`):
  `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_3V0.asc`
  - `sim/paths_3V0.cir`, `sim/paths_3V0.asc`: 3V8, U20, 3V0 and the beads FB3, FB5 to FB8 to the VCO, LNAs and gain blocks.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_3V0.asc`
  - `sim/paths_3V3A.cir`, `sim/paths_3V3A.asc`: 3V8, U24, 3V3A to the ADF4158 and U45.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_3V3A.asc`
  - `sim/paths_5V.cir`, `sim/paths_5V.asc`: 5V6, U22, 5 V and FB2, FB13, FB4 to the mixer pull-ups and the PA (the FB4 question).
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_5V.asc`
  - `sim/paths_10V.cir`, `sim/paths_10V.asc`: 12 V, U21, 10 V to U7 and the tune line; the source is the input current of each buck
    (1 A injected in the circuit) into the six capacitors the netlist puts on /power/12V, then U21's rejection curve.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_10V.asc`
  - `sim/paths_ADC3V0.cir`, `sim/paths_ADC3V0.asc`: 3V8, U39, ADC supply of the LTC2292.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_ADC3V0.asc`
  - `sim/paths_3V3D.cir`, `sim/paths_3V3D.asc`: 3V3D through FB1 to the TCXO Y2 and the buffer U6 (P5), and through FB12 and
    FB14 to the FT2232H's PHY and PLL supplies.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_3V3D.asc`
  - `sim/paths_1V8.cir`, `sim/paths_1V8.asc`: 3V8 through U23 to the FPGA's 1V8 (VCCAUX).
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_1V8.asc`
  - The drawings are wired by `tools/asc_draw.py` (ana-05 audit); `sim/sn_e2.asy` is the two-pin symbol of the regulator source.
- `if_supply_sim.py`: U45's supply rejection in LTspice (the survey section).
  - `sim/ifsupply_va.cir`, `sim/ifsupply_va.asc`: channel A with 1 V AC on 3V3A.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/ifsupply_va.asc`
  - `sim/ifsupply_v5.cir`, `sim/ifsupply_v5.asc`: channel A with 1 V AC on the mixer pull-up rail.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/ifsupply_v5.asc`
  Tests: `test_step2_netlist_and_asc_describe_the_same_circuit`, `test_step2_ltspice_agrees_with_the_nodal_solution`.
- `tune_board.py`: analysis 31's 12 V circuit in LTspice per case (the deep dive section); it runs 31's committed
  `analysis/31_power/sim/sv_board_12v.cir` with its TDK model inlined and draws no schematic of its own: view that circuit with
  `./run --sim-gui ltspice analysis/31_power/sim/sv_board_12v.asc`.
- `effects.py`: ripple at the VCO supply through the pushing figure and at the tune line through the tuning gain to FM sidebands and the
  leakage spur in the IF band; ADC supply, mixer pull-up rail and IF amplifier supply in dBFS through ana-04's IF gain; the clock supply
  tones handed to ana-06. Python model, writes `sim/effects.json`. `./run --native python3 analysis/35_supply_noise/effects.py --show`
- `loadstep.py`: the PA enabled and disabled each chirp (100 us on, 10 us off, as built): U19 and U22 by their output impedance
  (U22 fitted to the load transient of its sheet), the beads from vendor models; dip, overshoot and the chirp-rate tone in the IF
  band against the operating ranges. Writes `sim/loadstep.json` and `sim/loadstep_cases.json` and the circuits below.
  `./run --native python3 analysis/35_supply_noise/loadstep.py --show`
- `loadstep_sim.py`: the LTspice transient of the same circuits, twelve chirp periods, a second method. Writes `sim/loadstep_sim.json`.
  Batch: `./run --sim-batch python3 -u analysis/35_supply_noise/loadstep_sim.py [--cold] [--jobs N]`. GUI (probe the five rail nets of the
  last period; the dip at 5V and 5V6 is the number of `loadstep.json`): `./run --sim-gui ltspice analysis/35_supply_noise/sim/loadstep_typ.asc`
  - `sim/loadstep_typ.cir`, `sim/loadstep_typ.asc`: the typical corner.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/loadstep_typ.asc`
  - `sim/loadstep_worst_regulated.cir`, `sim/loadstep_worst_regulated.asc`: the worst corner with U22 regulating.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/loadstep_worst_regulated.asc`
  - `sim/loadstep_worst_dropout.cir`, `sim/loadstep_worst_dropout.asc`: the worst corner with U22 in dropout.
    `./run --sim-gui ltspice analysis/35_supply_noise/sim/loadstep_worst_dropout.asc`
- `compare.py`: every effect against the reference floor (the formula of the open limit `spur_limit_dbm`, as-built ramp, ana-04's lowest
  noise figure; not a limit, which is the user's), and the sweep of capacitors, ESR, ESL, beads and regulator curve one flag at a time.
  Writes `sim/compare.json`. `./run --native python3 analysis/35_supply_noise/compare.py --show`
- `options.py`: the options evaluated and not applied: the clock supply from 3V3A or through an RC in place of FB1, FB4 back to the part
  the schematic names, the 10 V rail with the LP2985A-10. Writes `sim/options.json`. `./run --native python3 analysis/35_supply_noise/options.py --show`
- `supplydata.py` and `figures.py`: the stored results and the facts of the report and deck; no model, nothing computed.

## What if

The analysis is opened, run and modified live in a design review. `run.py --set NAME=VALUE` (repeatable) overrides one input for one run,
in `build/whatif/<tag>/`, never in a tracked file, and prints each affected model's result beside the committed one; `--whatif LABEL`
keeps the folder. Each model that owns the name runs alone and the later models read the committed files, so a part value shows its
effect in the model that reads the part. Names:

- A part of the netlist by refdes (`C162=1u`, `L5=4.7u` is ana-01's): `paths` and `effects` (about 45 s).
- Any target of `analysis/targets/default.yaml` (`ambient_max_c`, `if_min_hz`, `tx_power_dbm`, ...): `effects` and `loadstep` (about 90 s).
- `output_rate_hz` (`effects`); `spur_limit_dbm` and `noise_density_dbm_hz` (`compare`, a second).
- `options.py --set REFDES=VALUE` and `sources.py --set REFDES=VALUE` run alone from their own command line.

Three worked examples, with the numbers they change (committed value, new value):

- A limit set, the user's spur criterion tried at -120 dBm instead of the reference floor (about -130 dBm):
  `./run --native python3 analysis/35_supply_noise/run.py --set spur_limit_dbm=-120` (output of the run, 18 of 18 compare results change) moves every
  margin by +9.8972 dB, for example the ADC supply, worst over tolerance, supply and ambient, from +0.88341 dB to +10.781 dB, the IF amplifier
  supply from -4.2735 dB to +5.6237 dB (it crosses from above the floor to under it), and the tune line from -65.328 dB to -55.431 dB
  (a negative margin is a level above the floor; the tune line and the PA keying tone, -72.935 dB to -63.038 dB, stay above it at -120 dBm).
- A component value changed, the 10 uF capacitor C162 on the mixer pull-up rail 5VF reduced to 1 uF:
  `./run --native python3 analysis/35_supply_noise/run.py --set C162=1u` (about 45 s) raises the ripple at `/mixer/5VF`, worst over
  tolerance, supply and ambient, from 0.0379 uV to 0.243 uV, the peak gain behind FB13 from 20.7 dB to 25.7 dB, and the mixer pull-up
  tone at the ADC, worst, from -181.68 dBFS to -145.73 dBFS (4 of 48 results of the paths and 3 of 31 of the effects change).
- A corner changed, the upper end of the ambient range from 70 to 85 degrees C:
  `./run --native python3 analysis/35_supply_noise/run.py --set ambient_max_c=85` (about 4 minutes with the load step) moves the VCO-supply
  spur, worst, from -127.68 dBFS to -127.65 dBFS (4 of 31 results of the effects change by 0.03 dB or less) and lowers the chirp-rate tone of
  the PA load step, worst, from -28.729 dBFS to -28.763 dBFS (1 of 33 results of the load step changes): the supply-noise answer is not
  sensitive to the ambient end.

## Inputs and sources

- The netlist of the 2-RX `kicad/fmcw3.kicad_sch`, exported with `kicad-cli sch export netlist` through ana-01's `analysis/31_power/netlist.py`
  when a model builds; no part value, net or part number is typed in (a test fails when one differs).
- Targets `analysis/targets/default.yaml` and limits `analysis/targets/limits.yaml` (`spur_limit_dbm`, `vco_supply_ripple_max_uv` and
  `adc_headroom_db` are open: the report gives the levels and a reference floor, and chooses no limit).
- Other analyses (committed outputs only): ana-01 `analysis/31_power` (buck, regulator, current and input models, local temperature,
  DC-bias curve `dcbias_cl21a106.csv`, `rail_voltage.csv`); `analysis/20_adc_2rx_apply/psrr.py` (method of the ADC supply path);
  ana-03 `analysis/33_rf_chain` (`overload.json`, `rx_path.csv`); ana-04 `analysis/34_if_adc` (`analysis/34_if_adc/if_model.py`, `analysis/34_if_adc/sim/noise.json`).
- Vendor models in `datasheets/files/` (Murata bead and capacitor models, regulator sheets); each datasheet constant is written once
  with its sheet and page beside it in the model that owns it and imported elsewhere.

## Outputs

- `sim/` (committed): `sources.json`, `paths.json`, `paths_cases.json`, `paths_sim.json`, `effects.json`, `loadstep.json`, `loadstep_cases.json`,
  `loadstep_sim.json`, `compare.json`, `options.json`, `survey.json`, `fmcw_td.json`, `if_supply.json`, `tune_board.json`,
  `deep_dives.json` and the circuits listed above.
- `build/` (generated, gitignored): figures, `facts.json`, `sources.csv`, `facts_sources.csv`, the CSV tables, the LTspice cache and the what-if folders.
- `writeup.md`, `review.yaml`, `deck.yaml` (built from `review.yaml`), `freshness.sha256.json` (written by a whole `run.py` run), and the
  built `reports/35_supply_noise.pdf`, `.pptx` and `_ppt.pdf` (not committed).

## Tests

`./run uv run pytest tests/test_supply_noise.py -q` covers: the model fails when a refdes, value or net differs from the netlist (steps 1 to
5); the buck ripple, duty and fold-back by hand and against a numerical Fourier series (step 1); one path's attenuation, the bead and
capacitor resonance frequencies by hand, the FB4 answer with the KG221 model, LTspice against the nodal solution and the netlist against
the `.asc` (step 2); the FM sideband by hand, the leakage beat against a numerical mixer, the ADC and IF amplifier levels by hand and the
mixer pull-up path against a direct nodal solve (step 3); the Fourier coefficients of the PA current against a sampled FFT, the nodal
solver against hand formulas, the fit of U22 to its sheet and the LTspice transient against the frequency-domain solution (step 4); the
reference floor and the sweep directions by hand, and the options not applied (step 5). `./run uv run pytest tests/test_runbooks.py -q`
checks this runbook. `./run uv run pytest tests/test_supply_noise_survey.py -q` checks the survey: the corner table against the
code, and each headline again by hand from netlist values and datasheet constants. `./run uv run pytest tests/test_supply_noise_deep.py -q`
checks the deep dives by hand: the ladder's fundamental, the nodal solve against LTspice, the loop crossover, the tune-line chain,
the PA tone and the buck's dip, the IF curve record, the ADC hold, the gain blocks' sensitivity and the DC terms.

## Known gaps

- The 12 V trace inductance is analysis 31's one assumed value (0.7 nH/mm, probably high); the tune line's headline uses it and the
  deep dive repeats the whole worst-case search for 0.10 to 0.90 nH/mm (figure and table). The number is not firm until the layout
  review or a bench reading of the ripple at U21's input pin gives the real inductance. The tune line's loop numbers rest on the
  firmware's PLL programming (cycle-slip reduction, charge-pump code 14, 40 MHz phase detector against the sheet's 32 MHz maximum),
  handed to ana-06 to confirm. The buck loop scale of the PA keying tone is a first estimate (the merged circuit is not simulated).

- The pushing figure of the VCO is a typical value at 5 V of the tune line with no minimum or maximum on the sheet (the worst case
  multiplies it by an assumed factor); the dynamic supply sensitivity of the TCXO and the clock buffer is not published; the closed-loop
  stability and output impedance of the regulators and the transient of the real board are bench items. Each is a row of `docs/findings.md`
  (step 9 of the directive).
- The comparison limits `spur_limit_dbm`, `vco_supply_ripple_max_uv` and `adc_headroom_db` are open (they wait for the user's ramp, antennas
  and spur criterion): the answer is levels against a reference floor, not a pass or fail against a limit.
- A what-if of a part value runs the model that reads the part only; the later models read the committed files (run the whole chain with
  `run.py` after a change to see every consequence).
