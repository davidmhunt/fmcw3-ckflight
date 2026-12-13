# 33_rf_chain: runbook

The RF chain of the 2-RX board from the VCO to the mixer output (ana-03): TX power at the antenna port, LO drive at the
mixer, the level at the PLL input, receive gain and noise figure, and the margin of every receive stage to the TX leakage,
each typical and at its worst case over the datasheets and 0 to 70 C. Six evaluations, each a script of this folder; one
command runs them in order. The 1-RX board is shelved and not analysed: `level_plan.py` writes no 1-RX result; `chain_1rx.yaml` and the 1-RX stage rows remain as data only for the older capability brief (`analysis/30_requirements`).
This folder is the former `17_rf_chain`, moved here by ana-03.

## What this answers

Does the RF chain of the 2-RX board, from the VCO to the mixer outputs, give the TX power, LO drive, PLL input level, receive
gain and bias points its parts need, typical and at the worst case, part by part over the whole chain?

Status: current (survey and its headlines of record added by the audit of 2026-12-12). Directive: ana-03, audit
ana-03-audit. Report: `reports/33_rf_chain.pdf`, deck `reports/33_rf_chain_ppt.pdf` (built, not committed).

## Survey

`coverage.yaml`: the TX, RX and mixer sheets with the RF, LO, bias and supply nets of their parts (`/LO`, `/RF1`, `/RF2`,
`/PA_EN`, `/MIX_ENBL`, `/DET_OUT`, `/5V`, `/3V0`), 113 parts and 71 nets in 36 rows; the PLL loop filter, charge pump,
tune-line amplifier and PLL supply (28 items) are excluded to the phase-noise analysis (ana-06). The counts by method and
status and the flagged rows are the tool's (`--show` below prints them; the report quotes them as facts): on 2026-12-12
simulated 23, behavioural 4, calculated 4, datasheet 3, not evaluated 2, and 22 rows flagged, each naming a finding of the
register or the survey model whose deep dive is pending (`runs/ana-03-audit/notes.md`, untracked). Each row's method is what
produced its own number (a row whose number is typed from a sheet is `datasheet` even where the cascade uses that part). The
survey's own models:

- `survey_cascade.py`: the whole chain as one S-parameter network, 5.4 to 6.0 GHz, mismatch between stages included, the
  unknown reflections (VCO output, PLL pin, TX-port load) searched over every phase (`sim/survey_cascade.json`); in the
  high-side corner the PA output is held at its 1 dB point (33 dBm), so the TX and LO maxima are not linear figures past
  compression.
- `bias_dc.py`, `bias_dc_sim.py`: every bias network as a DC operating point, LTspice and by hand (`sim/bias_dc*.json`).
- `coupler_lines.py`: Z1 by a second method beside openEMS (`sim/coupler_lines.json`).
- `data/corners.yaml`: the one corner table, every factor and placeholder these models vary, with its range and source.

```
./run --native python3 tools/coverage.py analysis/33_rf_chain --check
./run --native python3 tools/coverage.py analysis/33_rf_chain --show --flagged
./run --native python3 tools/coverage.py analysis/33_rf_chain --missing
```

## Evaluation map

The headlines of record (TX power, LO drive, PLL input, receive gain and noise figure, Z1) come from S1, the survey's
S-parameter cascade over 5.6 to 5.9 GHz; evaluations 1 to 6 are the matched dB cascade and the single-purpose models, the second
method, which keep the corner breakdowns (and the tests that check them). Read one row left to right.

| # | Question | Model | Inputs | Simulation | Results | Figure | Slides | Findings | Test |
|---|---|---|---|---|---|---|---|---|---|
| S1 | what levels does the whole chain give across the band, with every mismatch? (survey rows tx_port_power, lo_balun, lo_into_mixer, lo_pad_tx_load, pll_input, pad_tx_drive, pa_u14, rx_gain, rx_input, splitter_star, mixer_rf_in, lna, routes) | `survey_cascade.py` | vendor S-parameter files, analysis 18 segments, `data/corners.yaml` | none (numpy network solve) | `sim/survey_cascade.json` | survey table | Survey | R5, R6, R10, R14, R16 | `tests/test_rf_survey.py`, `tests/test_rf_report.py` |
| S2 | do the bias networks put the parts at their rated voltages? (vco_supply, pa_supply, pa_enable, gain_block_supply, lna_supply, lna_enable, mixer_supply, mixer_vset, if_outputs) | `bias_dc.py` | netlist values, datasheet currents | LTspice `sim/bias_dc.asc`, `sim/bias_dc.cir` | `sim/bias_dc.json`, `sim/bias_dc_op.json` | survey table | Survey | R8, R11, R13, P14 | `tests/test_rf_survey.py` |
| S3 | how strongly does Z1 couple, by a second method? (coupler_z1) | `coupler_lines.py` | `data/coupler_geometry.json`, `data/coupler_sim.json` | none (2D field solve) | `sim/coupler_lines.json` | survey table | Survey | R6, R19 | `tests/test_rf_survey.py` |
| 1 | what are the levels along the chain in dB, node by node? (vco_u10, pad_tx_drive, interstage, rx_output, lo_route, lo_balun) | `build_stages.py`, `level_plan.py` | netlist, datasheets | LTspice `sim/passives.asc` (DC blocks, choke, shunt, pads) | `stages.csv`, `levels.csv`, `passives.csv` | `rf_chain.png` | Methods 1 | R6 | `tests/test_level_plan.py`, `tests/test_passives.py` |
| 2 | how much does the open PLL arm move the splitter's TX and PLL levels? (splitter_star, pll_input) | `splitter.py` | netlist | none (nodal solve) | `splitter.json` | `split_options.png` | Methods 2 | R5, R10 | `tests/test_rf_chain.py` |
| 3 | what do the coupling, directivity and loss of Z1 give the LO? (coupler_z1, z1_coupled_line, r17_isolated, lo_pad_tx_load) | `coupler.py` | board file | openEMS `sim/coupler_*.xml` | `coupler.json`, `data/coupler_sim.json` | `lo.png` | Methods 3 | R6, R7 | `tests/test_rf_chain.py` |
| 4 | what gain, noise figure and DC point does the receive path give the mixer outputs? (rx_gain, mixer_u29, mixer_vset, if_outputs, gain_block_supply, mixer_rf_in) | `rx_path.py` | datasheets | none | `rx_path.json` | `mixer_dc.png` | Methods 4 | R8, R11 to R13 | `tests/test_rf_chain.py` |
| 5 | how much TX leakage does each receive stage take, and what protects it? (gain_block; the LNA's own row is the cascade's) | `overload.py` | datasheets, targets | none | `overload.json` | `iso.png` | Methods 5 | R4, R14, R15 | `tests/test_rf_chain.py` |
| 6 | what power and harmonics reach the TX SMA, and is pin 9 fed as Qorvo feeds it? (tx_port_power, tx_harmonics, pa_u14, pa_pin9, pa_supply, pa_detector) | `tx.py` | datasheets | none | `tx.json` | `tx_cases.png` | Methods 6 | R1, R9, R16, R17 | `tests/test_rf_chain.py` |

### Reads from other analyses

| Reads | From | Used for | Where |
|---|---|---|---|
| local temperatures of every part | `analysis/31_power/local_temperature.csv` (ana-01) | the stage table's rated-range check (`t_local_max_c`, `t_local_typ_max_c`) and the 85 C clamp of the worst case | `build_stages.py` |
| line loss, via loss, stackup, the 50 ohm track | `analysis/18_impedance/stackups.yaml`, `analysis/18_impedance/sim_common.py`, the analysis-18 segment models | route sections of the survey cascade, the openEMS substrate, the Z1 through loss | `survey_cascade.py`, `coupler_sim.py`, `coupler.py` |
| the PA's candidate figures (0.1 dB DC block, 0.5 dB PA to SMA) | `analysis/02_pa/candidates.yaml` | the stage table's assumptions | `build_stages.py` |
| the TX power requirement, band, isolation placeholder, ambient | `analysis/targets/default.yaml`, `limits.yaml` through `tools/targets.py` | every margin | all models |
| findings table | `analysis/30_requirements/findings_register.yaml` | the deck's findings slides | `figures.py` |

What other analyses read from this one: `rx_path.json` and `overload.json` `handover` blocks (IF, ana-04; phase noise, ana-06),
`sim/survey_cascade.json` summary (`analysis/30_requirements/figures.py`: the typical TX power of record, REQ-04's status).

### Circuits to open and the number to expect

LTspice (each from the repo root: `./run --sim-gui ltspice <file>`, Run, then probe):

| Circuit | Probe | Expect (5.8 GHz or DC) |
|---|---|---|
| `sim/bias_dc.asc` (`.param k=0` typical, `k=1` worst) | `V(u14_vcc1)` | 4.44 V typical, 3.59 V worst (first stage behind R302, 40 mA at the low rail) |
| | `V(u11_ven)` | 2.77 V typical, 2.64 V worst (3 mA through R22, 100 ohm) |
| | `V(u9_rfout)` | 2.99 V typical, 2.93 V worst |
| | `V(u29_vset)` | 2.30 V typical, 2.22 V worst |
| `sim/passives.asc`, bench `dc18` (18 pF DC block) | `V(dc18_out)`; S21 = 2 V(out) | -0.18 dB, S11 -17.3 dB (inductive: series resonance 1.83 GHz) |
| bench `sh05` (0.5 pF shunt on the LNA RF_IN; a shunt part, so S21 = 2 V(in)) | `V(sh05_in)` | S21 -1.22 dB, S11 -6.2 dB |
| bench `chk99` (RF choke, TRF37A73 RFOUT/VCC; a shunt part, S21 = 2 V(in)) | `V(chk99_in)` | S21 -0.03 dB, S11 -26.5 dB |
| bench `split` (3 x 16.9 ohm star) | `V(split_tx)`, `V(split_pll)` (S21 = 2 V(split_tx)) | -6.05 dB to each arm, S11 -49 dB |
| bench `pad3`, `pad6` (resistor pads) | `V(pad3_out)`, `V(pad6_out)` | -3.00 dB and -6.00 dB, S11 under -85 dB (ideal resistors; the part's own figure is in `passives.csv`) |

S11 of a bench is `2*V(<bench>_in) - 1`; S21 is `2*V(<bench>_out)` for a through part. The survey cascade has no GUI circuit (a numpy solve); its traces are the vectors of
`sim/survey_cascade.json` (`tx.typ.tx_dbm` and the others, 5.4 to 6.0 GHz in 0.05 GHz steps) and the summary values the deck
quotes: TX typical 23.6 dBm at 5.8 GHz (+-0.35 dB over the uncertain typicals, `tx_typ_spread`, and up to 1.06 dB higher on
the PA's table gain), LO -3.3 dBm, PLL input -3.3 dBm, RX1 gain to the mixer pins 23.1 dB.

The headline worst cases, each with where it is formed (`worst_cases` in `sim/survey_cascade.json`; reflection magnitudes:
VCO 0.501, PLL pin 1.0, YAT-3A+ 0.259 and PAT1220 0.130 at the phase given, the mixer legs at 25 ohm with a 10 dB return loss
of either sign, or 50 ohm). Recompute one with `./run --native python3 analysis/33_rf_chain/survey_cascade.py --worst NAME`,
which prints the record and the value again:

| NAME | Value | Corner | Frequency | VCO power, phase of its reflection | PLL pin phase | YAT, PAT phase | Mixer leg |
|---|---|---|---|---|---|---|---|
| `tx_low_local_min_dbm` | 7.0 dBm | every part low, 85 C local | 5.65 GHz | -1.4 dBm, 75 deg | 300 deg | 180, 180 deg | 25 ohm, - |
| `lo_low_local_min_dbm` | -23.3 dBm | the same, weak coupling | 5.75 GHz | -1.4 dBm, 90 deg | 300 deg | 180, 0 deg | 25 ohm, - |
| `pll_low_local_min_dbm` | -8.9 dBm | the same | 5.90 GHz | -1.4 dBm, 120 deg | 0 deg | 180, 180 deg | 25 ohm, - |
| `lo_high_max_dbm` | 7.0 dBm | every part high, 0 C, the PA held at 33 dBm (0.85 dB under its linear output there) | 5.60 GHz | 1.96 dBm, 0 deg | 15 deg | 0, 180 deg | 25 ohm, + |
| `rx1_gain_low_min_db` | 17.2 dB | every part low; LNA reflections 0.501 at 150 deg (in), 180 deg (out) | 5.60 GHz | | | | 50 ohm |

In the capped high corner the level does not depend on the VCO and PLL phases wherever the PA is held, so the phases given
there are the first of a plateau.

openEMS (Z1, `sim/coupler_*.xml`, opened in AppCSXCAD; the data is `data/coupler_sim.json`): the case `bare` (zero-thickness copper)
gives S31 (port 3, the coupled pad toward the LO) of -20.9 dB at 5.8 GHz, directivity 5.0 dB, through loss 0.29 dB, return loss 29.9 dB;
the case `cu35` (35 um copper, the geometry of record) gives coupling 18.1 dB (18.1 to 18.2 dB over 5.6 to 5.9 GHz), directivity 4.3 dB;
`mask_thin` 20.3 and `mask_thick` 19.8 dB; the mesh spread is 0.5 dB. The cross-section solve of `coupler_lines.py` gives
18.6 dB for the same geometry (second method).

The evaluations, their findings (`docs/findings.md`) and their result files:

| # | Evaluation | Script | Writes | Findings |
|---|---|---|---|---|
| 1 | Stage table and levels | `build_stages.py`, `level_plan.py` | `stages.csv`, `levels.csv`, `level_plan.json` | R6 |
| 2 | Splitter | `splitter.py` | `splitter.json`, `splitter_cases.csv` | R5, R10 |
| 3 | Coupler Z1 (openEMS) | `coupler_geometry.py`, `coupler_sim.py`, `coupler.py` | `data/coupler_geometry.json`, `data/coupler_sim.json`, `coupler.json` | R6, R7 |
| 4 | Receive path | `rx_path.py` (constants in `rxdata.py`) | `rx_path.json`, `rx_path.csv` | R8, R11 to R13 |
| 5 | Overload and protection | `overload.py` (constants in `overdata.py`) | `overload.json`, `overload.csv` | R4, R14, R15 |
| 6 | TX output, harmonics, pin 9 | `tx.py` (constants in `txdata.py`) | `tx.json`, `tx.csv` | R1, R9, R16, R17 |

The passive parts at 5.8 GHz (`passives.py`, LTspice benches) feed the stage table's DC-block loss and sit in the stage-table loop.

## Read in this order

The deck (Survey section first), this README, `coverage.yaml` with `data/corners.yaml`, the survey models S1 to S3, then the six
evaluations in the order of the map. The review follows the same order (`docs/analysis-review-checklist.md`, section 0 first).

## Rebuild everything

```
./run --native python3 analysis/33_rf_chain/run.py           # every model in order, the stage-table loop to its fixed point
./run --native python3 analysis/33_rf_chain/run.py --check   # each model checked against the committed data, nothing written
./run tools/build_report.py analysis/33_rf_chain             # the report and the deck from the committed data
./run tools/build_report.py analysis/33_rf_chain --check     # the deck against the template and the standard, nothing built
```

`run.py` runs `coupler.py` and `splitter.py`, then the loop `build_stages.py`, `level_plan.py`, `passives.py` until none of
its seven files changes (the stage table reads the passive checks' DC-block loss; the passive checks read the power each part
carries), then `rx_path.py`, `tx.py`, `overload.py` (overload reads tx.json for the highest TX power over temperature). `--from NAME` starts at a model; `--show` prints each model's tables
from the committed data. A whole run also writes `freshness.sha256.json`, the hash of every input named in `freshness.yaml`;
`tools/build_report.py` compares it with the inputs now and names stale data. About two minutes.

The field solve and the LTspice benches are not rerun by `run.py` (they need the simulator images); their stored results are
inputs. Rerun them by their own commands under "Simulations and models" when the board file or a bench changes.

The report build runs `figures.py` (with `methods.py` for the method diagrams and charts): it reads the committed results through
`rfdata.py`, which records where each number comes from, and writes the charts, the tables and `build/facts.json`; then
`tools/deckkit.py` lays out `deck.yaml` and `build/sources.csv` from `review.yaml` (the deck's words, its checks with their
limits, decisions, risks and the schematic crops and board pictures of the six evaluations; never edit `deck.yaml`, edit
`review.yaml`; a status is derived from the facts, a number in prose must be a fact). `writeup.md` is the
report text with `{{fact:KEY}}` and `{{table:F.csv}}` placeholders. The deck is a design review
(`docs/design-review-decks.md`): purpose, the system picture and corners, then Methods (one group per evaluation: what was
done with the parts pictured, the model, the results, how to run it), then "Results and decisions" (the bottom line by root
cause, the decision table with cost and consequence, one slide per item, risks and actions) and the Backup tables. The
template `reports/templates/CPSL@Duke_Template.pptx` is not committed; keep a copy at that path.

The command of each evaluation on its own (each takes `--show`, `--check`, `--set NAME=VALUE`; `--verbose` where noted):

```
./run --native python3 analysis/33_rf_chain/run.py --from build_stages        # 1. stage table, levels and passives (the loop)
./run --native uv run python analysis/33_rf_chain/level_plan.py --show        # 1. the node table of every scenario
./run --native uv run python analysis/33_rf_chain/splitter.py --show          # 2. the splitter bound and the shunt option
./run --native uv run python analysis/33_rf_chain/coupler.py --show           # 3. coupling, directivity and loss of Z1 per case
./run --native uv run python analysis/33_rf_chain/rx_path.py --show           # 4. gain, noise figure, the mixer DC point
./run --native uv run python analysis/33_rf_chain/overload.py --show          # 5. leakage against every stage, ESD options
./run --native uv run python analysis/33_rf_chain/tx.py --show                # 6. TX power in six cases, harmonics, pin 9
./run --native python3 analysis/33_rf_chain/survey_cascade.py --show          # S1. summary of the cascade over the judged band
./run --native python3 analysis/33_rf_chain/coupler_lines.py --show           # S3. Z1 by the 2D solve beside openEMS
```

## Simulations and models

- Survey cascade (`survey_cascade.py`, numpy): each part an S matrix at 50 ohm connected port to port, external ports terminated
  afterwards (b = (I - S G)^-1 S a0) so the VCO, PLL-pin and TX-load reflections are searched over 24 phases in one batched
  solve; corners from `data/corners.yaml` only. Vendor files: QPA9501, TRF37A73, Johanson 5400BL15B050; Murata-fitted RLC of
  `passives.py`; behavioural: HMC431 (power, 6 dB return loss), YAT-3A+ and PAT1220 (loss, VSWR), SKY65404 (Table 4 gain,
  return loss, isolation), ADL5802 ports, ADF4158 pin. The LNA's reflections are searched over 12 phases each (30 degrees),
  the PA's and VCO's temperature curves are rows of `data/corners.yaml` (the VCO's power taken constant over the band), and
  the high-side corner holds the PA output at its 1 dB point. Command:
  `./run uv run python analysis/33_rf_chain/survey_cascade.py` (a few seconds; `--check` compares, `--show` prints the table,
  `--set ROW=VALUE` a what-if, `--worst NAME` one worst case again). Writes `sim/survey_cascade.json`; checked by
  `tests/test_rf_survey.py` (the typical TX, LO, PLL input, receive gain and the TX low worst case worked again in the test
  by circuit theory from the datasheet constants).
- Bias benches (`bias_dc.py`): writes the netlist `sim/bias_dc.cir`, the schematic `sim/bias_dc.asc` and the hand solution
  `sim/bias_dc.json`; `./run --sim-batch python3 analysis/33_rf_chain/bias_dc_sim.py` runs both in LTspice at k=0 and k=1 and
  keeps LTspice's netlist of the drawing as `sim/bias_dc_from_asc.net` and the result as `sim/bias_dc_op.json` (about 30 s).
  GUI: `./run --sim-gui ltspice analysis/33_rf_chain/sim/bias_dc.asc`, Run, probe `V(u14_vcc1)` (4.44 V typical),
  `V(u11_ven)` (2.77 V), `V(u9_rfout)` (2.99 V); `.param k=1` gives the worst corner (3.59, 2.64, 2.93 V).
- Z1 second method (`coupler_lines.py`, numpy): even/odd-mode 2D solve of the cross-section with 0 or 35 um copper and the
  pour at 0.16 mm, and the coupled-line 4-port fitted to the openEMS magnitudes (the Z1 of the cascade). Command:
  `./run uv run python analysis/33_rf_chain/coupler_lines.py` (about 25 s; `--check`, `--show`, `--set` as above; the copper
  thickness and the mesh spread are rows of `data/corners.yaml`). Writes `sim/coupler_lines.json`.
- Stage table (`build_stages.py`): every gain, noise figure, 1 dB point and limit with its datasheet page or vendor file
  (`datasheets/files/`, fetched with `./run tools/fetch_sources.py`), typical, minimum and maximum, each part's rated range and
  local temperature (ana-01). A table: nothing to open in a GUI.
- Level model (`level_plan.py`): a cascade in dB, node by node, of the TX, LO, PLL and receive paths at the six cases of
  `tx.py` (`typ`, `low`, `low_hot`, `low_local`, `high`, `high_cold`) and each non-typical one again with the splitter bound on
  top (`bound_low`, `bound_low_hot`, `bound_low_local`, `bound_high`, `bound_high_cold`), so the worst case takes every extreme
  at once; `three_cases` in `level_plan.json` (and in `tx.json` for the TX power) names the typical case, the worst without the
  local temperature and the worst with it. Probe: the margin columns of `levels.csv` (negative is past the point).
- Splitter (`splitter.py`): a complex nodal solve of the 3 x 16.9 ohm star with a reflection at each port, every phase in 15
  degree steps; the PLL pin may be any passive load (its impedance is unpublished, R10). The option of a 51 ohm shunt at the
  pin is evaluated for pin impedances of 0 to 500 ohm, and its PLL level carried by `level_plan.py` (`pll.termination_option`).
- Coupler Z1, an openEMS field solve, in three steps:

  ```
  ./run --native uv run python analysis/33_rf_chain/coupler_geometry.py            # the board file to data/coupler_geometry.json
  ./run --sim-batch python3 analysis/33_rf_chain/coupler_sim.py                    # openEMS, every case, to data/coupler_sim.json
  ./run --native uv run python analysis/33_rf_chain/coupler.py --show              # coupler.json; --show mask_thin prints one case
  ```

  `coupler_sim.py` models the footprint as placed: two zero-thickness copper polygons on layer 1 (the 0.169 mm through line,
  pads 1 to 2, and the U-shaped coupled strip, pads 3 and 4, 0.14 mm from it over 8.17 mm), 0.0994 mm of prepreg (Er 4.1,
  JLC06161H-3313, constants of `analysis/18_impedance/sim_common.py`) and the solid layer-2 plane as the domain floor. Four
  microstrip ports of the board's 0.17 mm track, port 1 (the PA output) driven: port 2 the SMA, port 3 the coupled pad toward
  the LO pad U3, port 4 the isolated pad at R17. Mesh 0.12 mm (0.18 and 0.09 mm for the mesh spread), PML at the x ends, Mur
  elsewhere, each run to the -40 dB energy criterion. Cases: `bare` (as built: the board opens the mask over Z1, R7),
  `bare_coarse`, `bare_fine`, `mask_thin` and `mask_thick` (15 and 30 um of mask). The geometry of each case is in
  `sim/coupler_bare.xml`, `sim/coupler_bare_coarse.xml`, `sim/coupler_bare_fine.xml`, `sim/coupler_mask_thin.xml` and
  `sim/coupler_mask_thick.xml` (CSXCAD's viewer AppCSXCAD opens them; the image does not ship it). A case is cached by the hash
  of its inputs in `runs/ana-03/coupler_cache/`; `--case NAME` runs one, `--force` ignores the cache. Not modelled: the layer-1
  ground pour, the board edge and SMA launch, copper thickness and loss (the line loss is added by `coupler.py` from analysis
  18's dB per mm).
- Receive path (`rx_path.py`): the front end and the mixer to the mixer output with the noise of both sidebands
  (F = 2 F_fe + (F_mixer - 2) / G_fe), the mixer's DC point through R51 to R54, its Thevenin source, the gain blocks on their
  3.0 V rail; the mixer's VSET is unknown (R49, R11), so its figures are bounds over the plotted 2 to 5 V.
- Overload (`overload.py`): the TX leakage at the target-set isolation against the input 1 dB point of every receive stage,
  the isolation that keeps a 3 dB margin, the LNA's absolute maximum, ESD stress against the ratings and the shunt options
  (stub, inductor, diode) priced in loss.
- TX (`tx.py`): power at the antenna port in six cases (`typ`; `min_25`, `max_25`; `tol_low` at 70 C; `temp_low` with the
  local temperature clamped at 85 C; `tol_high` at 0 C) with the PA's and VCO's temperature curves, the source disagreements in
  quadrature, the harmonic ceiling through the PA's roll-off, and pin 9 against the evaluation schematics.
- Passive parts (`passives.py`, `passives_asc.py`, `passives_sim.py`): six LTspice benches, each a 1 V AC source behind
  50 ohm, the part and 50 ohm loads (`dc18`, `sh05`, `chk99`, `split`, `pad3`, `pad6`); S21 = 2 V(out), S11 = 2 V(in) - 1.
  - netlist and schematic: `./run uv run python analysis/33_rf_chain/passives.py` writes `sim/passives.net` and `sim/passives.asc`
  - the run: `./run --sim sh -c "xvfb-run -a python3 analysis/33_rf_chain/passives_sim.py"` writes `sim/passives_ac.json` and
    LTspice's own netlist of the schematic, `sim/passives_from_asc.net` (about 2 minutes)
  - the GUI: `./run --sim-gui ltspice analysis/33_rf_chain/sim/passives.asc`, then Run and probe `V(dc18_out)`, `V(sh05_in)`,
    `V(split_tx)`, `V(pad3_out)`; the match is `2*V(<bench>_in) - 1`.

## What if

`run.py --set NAME=VALUE` runs each model that owns the input alone in a scratch folder (`build/whatif/<tag>/`) and prints
every result that changes beside the committed one; the committed data is untouched. `--whatif LABEL` keeps the scratch folder
as `build/whatif/LABEL/`. The models after it read the committed files: a change that must reach a later model (a coupler case
into the LO drive) is run by hand in that order. An unknown name lists the names each model owns (`tools/whatif.py`).

Worked examples (rerun 2026-12-12 against the committed data). `run.py --set` runs the matched dB models, so a TX figure there
is the dB cascade's 24.4 dBm typical; the survey cascade, the model of record, takes its own `--set` on any row of
`data/corners.yaml` (`ROW=` its typical, `ROW.lo=` / `ROW.hi=` its ends), and `coupler_lines.py` the same plus the
cross-section (`gap_mm`, `w_mm`, `h_mm`, `er`):

- The PA on its table gain (32 dB) instead of its S-parameter file (30.94 dB):
  `./run --native python3 analysis/33_rf_chain/survey_cascade.py --set pa_gain_db=32` prints 20 of 63 results changed: TX
  typical 24.70 dBm at 5.8 GHz (was 23.64), its lowest over the band 24.65 dBm (was 23.59), the LO 1.06 dB up (-2.19 dBm, was
  -3.25), the PA's compression headroom 1.06 dB less (7.5 typical, 1.9 dB worst, was 8.6 and 3.0), the one-sided table-gain
  uncertainty 0 (was 1.06); the PLL input and the PA input do not move. The worst cases are the low end of the same row, so
  they do not move either.
- Antennas with 53 dB of isolation instead of the 40 dB placeholder:
  `./run --native python3 analysis/33_rf_chain/run.py --set tx_rx_isolation_db=53` prints 8 of 52 overload results changed:
  leakage at the RX port -28.6 dBm typical (was -15.6) and -20.1 dBm at the worst case (was -7.1), the margin to the gain
  block's 1 dB point +15 dB typical (was +2) and +4 dB at the worst case (was -9): the receiver meets its 3 dB margin (the worst
  case has the PA at its typical 1 dB output point, a lower bound); the mixer's derived 1 dB point is still 3 dB short (-3, was -16).
- A harmonic filter with 1 dB of passband loss (the dB model):
  `./run --native python3 analysis/33_rf_chain/run.py --set filter_loss_db=1` prints 30 of 48 `tx` results changed, every TX case
  down 1 dB: 23.4 dBm typical (was 24.4), the margin to the requirement -1 dB (was 0), 15.4 down to 14.4 dBm at the clamped local
  temperature, and the harmonic ceilings up 1 dB (2nd -41 dBc, 3rd -54 dBc).
- The mixer's VSET measured at 3.5 V:
  `./run --native python3 analysis/33_rf_chain/run.py --set vset=3.5` prints 12 of 45 `rx_path` and 4 of 52 `overload` results
  changed: the mixer's noise figure through the balun narrows to 15.2 to 16.1 dB (was 12.7 to 19.2), the derived 1 dB point
  at VSET 2 V rises from 4.1 to 9.2 dBm, and the isolation needed with the derived 1 dB point falls from 59 to 54 dB.
- A PLL pin reflecting half the voltage: `./run --native python3 analysis/33_rf_chain/run.py --set gamma_load=0.5`.
- The coupler under 30 um of mask: `./run --native python3 analysis/33_rf_chain/run.py --set case=mask_thick`, then the stage
  table with that coupler by hand.
- A PA hotter than its curve: `./run --native python3 analysis/33_rf_chain/run.py --set ambient=85`.

The owners: `coupler` (`case`, `loss_per_mm`, `via_loss`), `splitter` (`R9`, `R11`, `R12`, `term_ohm`, `gamma_load`,
`gamma_vco`, `gamma_tx`), `level_plan` (`tx_power_dbm`, `tx_rx_isolation_db`, `max_range_m`), `rx_path` (`vset`, `leg_ma`,
`r_out`, `f_beat_khz`, `R49` to `R54`, `ambient`, `ambient_cold`), `overload` (`tx_rx_isolation_db`, `margin_db`, `vset`,
`leak_delay_ns`, `pa_off_gain_db`, `esd_kv`, `shunt_l_nh`, `esd_c_pf`, `ambient`, `ambient_cold`), `tx` (`R9`, `R11`, `R12`,
`tx_power_min_dbm`, `harmonic_limit_dbc`, `filter_loss_db`, `pa_edge_gain_db`, `ambient`, `ambient_cold`). A target set other than
the default: `./run uv run python analysis/33_rf_chain/level_plan.py --targets NAME` writes to `build/NAME/`.

## Inputs and sources

- `kicad/fmcw3.kicad_sch` and its sheets (the netlist, exported headless with `kicad-cli`); `chain.yaml` records each stage's
  refdes, value, MPN, sheet and pin nets and is checked against it. `kicad/fmcw3.kicad_pcb` for the coupler's copper and the
  board pictures.
- `parts/final_parts.csv` for the part choices (QPA9501TR13 for U14, ADL5802 for U29).
- Datasheets and vendor files by manifest id (`datasheets/manifest.yaml`); every number cites the id, the page and the
  condition. Not on file: the SKY65404, ADL5802 and PAT1220 S-parameter files; those stages use datasheet numbers.
- `analysis/targets/default.yaml` through `tools/targets.py` (band, TX power requirement, ambient, the 40 dB isolation placeholder).
- `analysis/18_impedance/stackups.yaml` and `analysis/18_impedance/sim_common.py` (stackup, line loss, via loss).
- `analysis/02_pa/candidates.yaml` for the assumed 0.1 dB DC-block loss and the 0.5 dB PA-to-SMA loss.
- The local temperatures of ana-01 (`analysis/31_power`), read by `build_stages.py`.
- `docs/requirements.md` (requirement numbers on the slides) and `analysis/30_requirements/findings_register.yaml` (the findings table).

## Outputs

- Committed data: `stages.csv`, `levels.csv`, `level_plan.json`, `splitter.json`, `splitter_cases.csv`, `coupler.json`,
  `data/coupler_geometry.json`, `data/coupler_sim.json`, `rx_path.json`, `rx_path.csv`, `overload.json`, `overload.csv`,
  `tx.json`, `tx.csv`, `passives.csv`, `passives.json`, `sim/passives_ac.json`, `freshness.sha256.json`. The `handover` blocks of
  `rx_path.json` and `overload.json` are what the IF (ana-04) and phase-noise (ana-06) analyses read.
- `review.yaml` (the deck's data), `deck.yaml` (written by `tools/deckkit.py` through `figures.py`), `writeup.md`.
- Built, git-ignored, in `build/`: `facts.json` (the numbers of the report), `facts_sources.csv` (each fact to its file and
  key), `uncertainty.json` (the level facts with the uncertainty that sets their rounding), `sources.csv` (every number of every
  slide to its data key and model line: `./run uv run python tools/where.py analysis/33_rf_chain` traces one), the charts
  (`rf_chain.png`, `tx_cases.png`, `iso.png`, `split_options.png`, `lo.png`, `mixer_dc.png`, `esd_options.png`,
  `harm_filter.png` and the Methods views `m_*.png`), the tables (`stages_deck.csv`, `levels_deck.csv`, `tx_cases.csv`,
  `rx_cases.csv`, `handover.csv`, `coupler_spots.csv`, `passives_deck.csv`, `findings.csv`), `build/geom/` (the PDF export and
  renders, a cache) and `build/whatif/` (scratch folders of the what-if runs).
- `reports/33_rf_chain.pdf`, `reports/33_rf_chain.pptx` and `reports/33_rf_chain_ppt.pdf` (built, not committed).

## Tests

- `./run uv run pytest tests/test_level_plan.py -q`: every refdes, value, MPN, sheet, pin and net of the chain files against
  the netlist; the stage table's sources; the cascade, the LO drive and the PLL input worked by hand; the files current.
- `./run uv run pytest tests/test_rf_chain.py -q`: each evaluation against a second method written in the test (the splitter
  by modified nodal analysis and the ideal star; the coupler's power conservation and quarter-wave law; the noise count both
  ways; the leakage margin, the HBM stress and the shunt formulas by hand; the TX cascade and its temperature case, the
  quadrature, the harmonic ceiling, the pin-9 net), and that each model's committed data is current.
- `./run uv run pytest tests/test_passives.py -q`: the passive benches by hand and against LTspice.
- `./run uv run pytest tests/test_rf_report.py -q`: every fact of `writeup.md` is defined; the headline facts against the data
  files by a second route; the deck carries its figures and tables; no level is quoted finer than its uncertainty; the chain
  depends on the netlist; `freshness.yaml` names the inputs and `run.py --check` passes.
- `./run uv run pytest tests/test_deck_standard.py -q`: the deck against the design-review standard.

## Known gaps

- No quantity is measured on the board: TX power, LO drive, isolation, the PLL pin impedance, the mixer's DC point and the
  harmonics are the bring-up readings that settle the open items (Risks and actions slide).
- The 40 dB TX-to-RX isolation is a placeholder of the target set, not an antenna figure.
- The PA's off-state gain, its harmonics, its gain above 7.8 GHz and the passives' loss above the band are unpublished; the
  PA-off LO and the harmonic ceiling are bounds.
- The survey cascade (`sim/survey_cascade.json`) is the model of record for the TX power, the LO drive, the PLL input and the
  receive front end; the level model and `tx.json` are the second method (matched dB cascade, the corner breakdowns). On the
  record the PLL input's worst case is -8.9 dBm, 1.1 dB inside its -10 dBm minimum (the matched dB cascade put it 0.1 dB
  under); the PLL pin's impedance is unpublished, so the level is still a bring-up reading. The level model's TX column keeps
  the stage table's 0.5 dB coupler loss.
- The PA's compression: a linear network cannot compress, so the high-side corner holds the PA output at the sheet's typical
  1 dB point (33 dBm, no maximum published); its saturated power is unpublished, so the LO and TX maxima could be higher by
  up to the difference to the linear figures (`lo_high_linear_max_dbm`, `tx_high_linear_max_dbm`).
- The 18 pF and 10 pF DC blocks are stand-in models (no vendor file); board pads and vias are not in the passive models.
- The ADC rows of `stages.csv` still carry the AD9238's full scale and SNR (ana-04's).
- U14's Value field reads TQP5525 (MPN QPA9501TR13): the chain follows the MPN.
- The schematic crops are rendered from the PDF export at the page's resolution.
