# Organization audit: can a human review the five analyses?

Date: 2026-12-12. Branch `friday/analysis` at `35afaef`. Scope: `analysis/31_power`, `32_sequencing`,
`33_rf_chain`, `34_if_adc`, `35_supply_noise` (35 was still being fixed today; findings on it may move), and the
shared pieces. This file covers organization only, not whether the numbers are right (see `RUBRIC.md` and the
per-analysis audits beside this file).

Method: I worked as a newcomer from the repo root. I read the entry docs and then ran what they say:
`tools/where.py`, `tools/build_report.py --check` on all five, `pytest tests/test_runbooks.py tests/test_manual.py`,
`./run --sim-gui --print`, and file and git listings. I did no model runs, no LTspice runs, and opened no GUI.
Side effect: the `--check` runs regenerated the gitignored `build/` folders of 31, 33 and 34. They also
**rewrote the tracked `analysis/33_rf_chain/deck.yaml`**: one slide title changed to what the committed
`tools/deckkit.py` now produces ("Corners: what varies and the worst case"). I restored the committed content
with `git show HEAD:... >`. So `build_report.py --check`, documented as "builds nothing", writes a tracked file.
It also shows that the committed 33 `deck.yaml` is behind the committed `deckkit.py` (see 4).

---

## 0. The short version

The work is reviewable in principle, and parts of it are very good. Every deck of 31 to 35 has the same
shape: one "Method N" group per evaluation, with "what was done", "the calculation", results and "how to run
it". `review.yaml` (33 to 35) holds, for each evaluation, the question, method, parts, inputs, sources,
figures, run command and test. That is the map a reviewer needs.

What gets in the way on Monday:

1. **Two of the five reports cannot be rebuilt today.** 32 stops on stale data: three inputs changed in the ana-13
   refactor, and the fix is a 15-minute LTspice run. 31 fails `--check` because `writeup.md` points to
   `build/tj.png`, a figure that no longer exists. That is why there is no `reports/31_power.pdf`. The 31 and
   32 decks in `reports/` were built on 12-09, before the 12-12 refactor commit `7f702f8`. Nothing in them
   says so.
2. **No index.** No file lists the analyses, which are current and which are superseded, and the order to read
   them in. `analysis/README.md` has no list. `MANUAL.md` 4a has a table, but it mixes retired and current rows
   in no order, and some single cells are whole paragraphs. `analysis/22_runbooks` calls itself "the index" but
   was last changed 12-08 and lists only 31.
3. **Most LTspice schematics cannot be read as circuits.** 19 of the 22 committed `.asc` files have zero wires.
   Every pin is a net-label flag, and the parts sit in a grid. LTspice opens and runs them, but a person cannot
   *see* the topology. Values are raw floats (`5.02991e-05`). Parts are lumps named `C77x8`. Only
   `31/sim/hotplug_*.asc` and `33/sim/passives.asc` are drawn with wires.
4. **Number tracing is a heuristic, with two tools that share one file name.** `tools/where.py` matches by
   value, so "808 m" finds the right key but also `gain_db[84] = 8.0848 (x100)`. Its `--slide` mode gave 39
   "candidate sources" for one slide and 0 for another. Meanwhile `tools/deckkit.py` writes an *exact*
   per-fact index, also called `build/sources.csv`, with a different schema. `where.py` never reads it.
5. **Two structural generations.** 31 and 32 predate the shared kit. They have no `review.yaml`, a
   `figures.py` that writes `deck.yaml`, different README sections, different command forms, and data placed
   differently. 33 also keeps results in three places (folder root, `data/`, `sim/`).
6. **Superseded folders look current, and current analyses still read them.** 12, 15, 16, 20 (and an empty
   leftover `17_rf_chain/`) sit beside 31 to 35, and built PDFs of 15 to 20 sit in `reports/` top level.
   Current code reads them: 32 reads `12_rail_loads/sim/currents.json` and `11_board_1rx/...`; 35 imports
   `20_adc_2rx_apply/psrr.py`. They cannot be archived without breaking 32 and 35.

---

## 1. Entry point per analysis

### How a newcomer finds an analysis today

- Repo `README.md` says only "Analyses ... each has its own README" (line 21).
- `analysis/README.md` describes the folder convention, but the convention is out of date. It lists `writeup.md`,
  `deck.yaml`, `figures.py` and `build/`. It does not mention `run.py`, `review.yaml`, `sim/`, `freshness.yaml` or
  the five-section writeup rule, which no current writeup follows (see 5). It has no list of analyses.
- The mapping from directive id (which `docs/findings.md` and `STATUS.md` use) to folder is only in `PLAN.md`,
  lines 103 to 114 ("ana-01 ... `analysis/31_power`"). The findings register says "ana-05 step 5", not
  `analysis/35_supply_noise`.
- So a newcomer has to know to open `analysis/3N_*/README.md`. Once there, 33 and 34 have a usable evaluation
  table at the top, 31 has one in the middle, and 32 and 35 have none.

The ideal chain is question -> model -> input -> simulation -> output data -> figure -> slide -> finding. Below
it is drawn per evaluation. Legend: **Y** present and easy to find; **H** present but hard to find (grep or
reading prose); **N** missing. "Slide" means the deck as built today (slide numbers from `deck.yaml`).

### 31_power (old structure; no review.yaml)

README: 40 KB. The table at lines 72 to 80 maps Method -> rerun command -> writes -> test. It has no question,
figure or finding column.

| # | Evaluation (question) | Model | Inputs | Simulation | Output data | Figure | Slides | Finding |
|---|---|---|---|---|---|---|---|---|
| 1 | Rail loads | `loads.py` (+`consumers.py`, `currents.py`, `vccint.py`) Y | netlist via `netlist.py` H | none | `sim/loads.json` Y | `m_calc_loads.png`, `m_rails.csv` H (grep `figures.py`/`methods.py`) | 8-11 Y | register rows name "ana-01 step 1", not the folder H |
| 2 | Bucks U17-U19 | `bucks.py` Y | `dcbias_cl21a106.csv` (an input in the folder root, beside outputs) H | none | `sim/bucks.json` (479 KB) Y | `m_ontime_corners.png`, `m_peak_output.png` H | 12-16 Y | P1, P2 (only in `docs/findings.md`) H |
| 3 | Regulators | `regulators.py` Y | `local_temperature.csv` (an output of 5) H | none | `sim/regulators.json` Y | `m_reg_diss.png` H | 17-20 Y | P6, P10, P11 H |
| 4 | Thermal | `thermal.py`, `plate_physics.py` Y | `sim/thermal_geom.json` (`--geom`, native only) H | none | `sim/thermal.json` Y | `m_dissipation.png`, `m_thermal_h.png` H | 21-25, 6 Y | BP-28, P12 H |
| 5 | Temperature audit | `temperature_audit.py` Y | BOM, `sim/part_positions.json` H | none | `temperature_audit.csv`, `local_temperature.csv` (root, not `sim/`) H | `m_audit.png` H | 26-29 Y | T1-T6 H |
| 6 | 12 V input / hot plug | `input12v.py`, `hotplug_circuit.py`, `hotplug_ltspice.py` Y | cable range assumed, in code H | `sim/hotplug_jack.asc`/`.cir`, `sim/hotplug_input.asc`/`.cir` Y (drawn with wires) | `sim/input12v.json`, `sim/hotplug_ltspice.json` Y | `m_circuit_*.png`, `m_waveforms.png` H | 30-35 Y | P4, P22 H |
| 7 | Rail voltage | `rail_voltage.py` Y | outputs of 2-5 | none | `sim/rail_voltage.json`, `rail_voltage.csv` (root) H | `m_railv.csv` H | 36-39 Y | P14-P17 H |

The writeup (`writeup.md`) cannot be built: there is no PDF (see 4).

### 32_sequencing (old structure; no review.yaml; no evaluation table)

The README has no table of evaluations. The method tags exist only in the deck, built by `deck_methods.py`.
`build/` in this clone holds only `whatif/`: no figures have been built, so slides cannot be checked locally.

| # | Evaluation | Model | Inputs | Simulation | Output data | Figure | Slides | Finding |
|---|---|---|---|---|---|---|---|---|
| 1 | Start-up of each regulator | `startup.py` Y | `sim/startup_inputs.json` (from `startup.py --inputs`), `ld39200_fig23/24.csv` (digitised) H | `sim/ldo_u22/u23/u24.asc`, `ldo_fig23/24.asc`, `tps_u21.asc` Y (flags only, no wires) | `sim/startup.json` Y | `rise.png` H | 11-14 Y | P3 H |
| 2 | Timing (analytic) | `timing.py` Y | `limits.py`, `seqdata.py` H | none | `sim/timing.json` Y | `u51.png` H | 15-18 Y | P23, P26 H |
| 3 | Whole tree | `powerup.py` + `powerup_sim.py` (878 lines, copied from 15) Y | **`analysis/12_rail_loads/sim/currents.json` and `11_board_1rx/sim/adc_input.json` (retired folders)** H | `sim/powerup_asbuilt.asc`, `powerup_case.asc` Y (176 symbols, 393 flags, 0 wires) | `sim/powerup.json` (1.8 MB) Y | `order.png` H | 19-22 Y | P3, P24, P25 H |
| 4 | Fixes F3a/F4e/3V0 | `port.py`, `port_rows.py` Y | `11_board_1rx/route_space.csv` (retired) H | `sim/port_all_case.asc` Y (flags only) | `sim/port.json` (1.4 MB), `port_rows.csv` (root) H | `pins.png`, `m_fixes.csv` H | 23-26 Y | N4-N6, P32 H |
| 5 | Bypass options | `options.py` Y | | runs on the tree circuit | `sim/options.json` Y | `options.png` H | 27-30 Y | P3 H |
| 6 | Added checks | `uncovered.py` Y | | tree circuit, 96 cases | `sim/uncovered.json` Y | `m_added.csv` H | 31-34 Y | P27 and others H |
| - | Every quoted number | `verdicts.py --facts` H | all `sim/*.json` | | `sim/facts.json` (committed; in 33-35 facts are generated into `build/`) H | | all | |

### 33_rf_chain (kit; review.yaml; the best README table)

The README table (lines 11 to 18) maps # -> evaluation -> script -> writes -> findings. Only the figure and
slide columns are missing. Result files are split three ways: the folder root (`tx.json`, `overload.json`,
`level_plan.json`, `rx_path.json`, `splitter.json`, `coupler.json`, `passives.json`, and the CSVs), `data/`
(`coupler_geometry.json`, `coupler_sim.json`, and an input `.coe`), and `sim/` (`passives_ac.json`, `.asc`,
`.net`, openEMS `.xml`).

| # | Evaluation | Model | Inputs | Simulation | Output data | Figure | Slides | Finding |
|---|---|---|---|---|---|---|---|---|
| 1 | Stage table and levels | `build_stages.py`, `level_plan.py` (+`passives.py` loop) Y | `chain.yaml`, datasheets via `fetch_sources.py` Y | `sim/passives.asc` (wired) Y | `stages.csv`, `levels.csv`, `level_plan.json` (root) Y | `m_levels.png` Y (review.yaml) | 8-11 Y | R6 Y |
| 2 | Splitter | `splitter.py` Y | | none | `splitter.json`, `splitter_cases.csv` Y | `m_splitter.png`, `m_termination.csv` Y | 12-16 Y | R5, R10 Y |
| 3 | Coupler Z1 | `coupler_geometry.py`, `coupler_sim.py`, `coupler.py` Y | board file Y | openEMS `sim/coupler_*.xml`: geometry only; the viewer AppCSXCAD is not in the image H | `data/coupler_sim.json`, `coupler.json`; cache in untracked `runs/ana-03/coupler_cache/` H | `m_coupler_geom.png`, `m_coupler_s.png` Y | 17-21 Y | R6, R7 Y |
| 4 | Receive path | `rx_path.py`, `rxdata.py` Y | Y | none | `rx_path.json`, `rx_path.csv` Y | `m_rx.png` Y | 22-25 Y | R8, R11-R13 Y |
| 5 | Overload | `overload.py`, `overdata.py` Y | reads `tx.json` Y | none | `overload.json`, `overload.csv` Y | `m_overload.png` Y | 26-29 Y | R4, R14, R15 Y |
| 6 | TX | `tx.py`, `txdata.py` Y | Y | none | `tx.json`, `tx.csv` Y | `m_harmonics.png` Y | 30-33 Y | R1, R9, R16, R17 Y |

### 34_if_adc (kit; review.yaml; the cleanest folder)

README table (lines 9 to 16): # -> evaluation -> script -> writes. It has no figure, slide or finding column.
Findings I1 and I3 are named once in the intro. `review.yaml` names no finding id at all.

| # | Evaluation | Model | Inputs | Simulation | Output data | Figure | Slides | Finding |
|---|---|---|---|---|---|---|---|---|
| 1 | IF response | `if_model.py`, `if_cases.py`, `adc_input_sim.py`, `if_chain.py` Y | netlist; 33's `rxdata.py` Y | `sim/if_chain.asc` + `.net` Y (43 symbols, 0 wires); 23 other netlists only in `build/cases.json` H | `sim/if_sim.json`, `sim/if_chain.json` Y | `m_gain.png`, `gain.csv` Y | 8-12 Y | I-row not on slides N |
| 2 | Noise | `noise.py` Y | 33's `fir_hpf_400khz_gain16.coe` Y | none (reads the LTspice noise) | `sim/noise.json` Y | `m_floors.png` Y | 13-18 Y | N |
| 3 | Range | `range_model.py` Y | targets Y | none | `sim/range.json` Y | `m_range.png` Y | 19-23 Y | N |
| 4 | Aliasing / decimator | `decimator.py` Y | `runs/fnd-01/fw/fir20.coe` (untracked) H | none | `sim/decimator.json`; candidate filters written to `data/` (outputs in `data/`) H | `m_alias.png` Y | 24-29 Y | I1 (README only) H |
| 5 | Headroom | `headroom.py` Y | 33's `tx.csv`, `overload.json` Y | none | `sim/headroom.json` Y | `m_headroom.png` Y | 30-33 Y | N |
| 6 | Options | `options.py` Y | | none | `sim/options.json` Y | `m_options.png` Y | 34-38 Y | N |

### 35_supply_noise (kit; in flux)

The README has no evaluation table (bullets only). `review.yaml` names no finding id. The finding rows (P5,
P33 to P35) are in the README intro and the register only.

| # | Evaluation | Model | Inputs | Simulation | Output data | Figure | Slides | Finding |
|---|---|---|---|---|---|---|---|---|
| 1 | Sources | `sources.py` Y | 31's `bucks.py` (imported) H | none | `sim/sources.json` Y | `m_sources.png` Y | 8-11 Y | N on slides |
| 2 | Paths | `paths.py` (916 lines), `paths_sim.py` Y | 31's `bucks`, `regulators`; **`20_adc_2rx_apply/psrr.py` (fallback folder)** H | six `sim/paths_*.asc`/`.cir` Y (0 wires) | `sim/paths.json`, `paths_sim.json` (4.4 MB) Y | `m_paths.png`, `taps.csv`, `beads.csv` Y | 12-17 Y | P5 H |
| 3 | Effects | `effects.py` Y | 34's IF gain H | none | `sim/effects.json` Y | `m_effects.png` Y | 18-22 Y | P33, P34 H |
| 4 | Load step | `loadstep.py`, `loadstep_sim.py` Y | | three `sim/loadstep_*.asc` Y (0 wires) | `sim/loadstep.json`, `loadstep_sim.json` Y | `m_loadstep.png` Y | 23-27 Y | P19 H |
| 5 | Options | `options.py` Y | | none | `sim/options.json` Y | `m_options.png` Y | 28-32 Y | P5 H |
| - | Reference floor | `compare.py` H (not a method group) | | | `sim/compare.json` | | bottom line | |

**The best existing map is `review.yaml` `evaluations:`** (33 to 35). Each entry has `question`, `method`,
`parts`, `inputs`, `sources` (model files and `sim/*.json`), `figures`, `run` and `test`. It only lacks a
`findings:` field and is not shown to a reader as a table. A generated "evaluation map" table in each README,
built from `review.yaml`, would close most of the H marks above.

---

## 2. Code review (organization and readability)

Sizes (lines; bytes show line width). Long lines are a real cost: an engineer reading against a datasheet
reads on a laptop.

| Analysis | .py files | lines total | worst files (lines, max width, lines >130 chars) |
|---|---|---|---|
| 31_power | 21 | 8 694 | `figures.py` 1010 / 407 / 184; `methods.py` 791 / 330 / 143; `temperature_audit.py` 865; `thermal.py` 748 |
| 32_sequencing | 25 | 8 792 | `powerup_sim.py` 878 / 151 / 14; `powerup.py` 828; `figures.py` 798; `verdicts.py` 554 / 152 / 29 |
| 33_rf_chain | 19 | 7 067 | `level_plan.py` 949 / 198 / 42; `build_stages.py` 726 / 271 / 130; `overload.py` 781 |
| 34_if_adc | 14 | 3 816 | `if_model.py` 552 / 170 / 21 (the cleanest) |
| 35_supply_noise | 11 | 3 771 | `paths.py` 916 / 191 / 68; `loadstep.py` 625 / 182 / 90; `effects.py` 533 / 165 / 111 |

What reads well:
- `34_if_adc/if_model.py` is the model to copy. The docstring draws the circuit with refdes. Then come the
  datasheet constants, one per line with sheet and page (`LT_GBW_HZ = 200e6  # lt6232 p4 Table ...`). Then the
  refdes roles (`CH`), the expected netlist values (`EXPECT`), and finally the solve. An engineer can check
  this against the LT6232 and ADL5802 sheets in one sitting.
- `33_rf_chain/rxdata.py`, `txdata.py`, `overdata.py` and `34/adc_numbers.py` put datasheet constants in
  small files. That is the right pattern.
- The model docstrings of 33 to 35 state the method, the corners and the run command at the top.

What gets in the way:
- **The docstrings are long essays.** The `35/paths.py` docstring is 57 lines of dense prose before the first
  import, and it mixes method, assumptions, corner search and history. A reviewer wants a five-line "what it
  computes, equations, inputs, outputs" header, with the assumptions as a list.
- **History in the code.** There are 55 "ana-NN step N" references in 31's code, 24 in 32's, 27 in 33's, 13 in
  34's and 15 in 35's (for example `ana-05 review fix`, "the first pass gave", "moved from
  `analysis/12_rail_loads`"). They mean nothing without the directive files. Keep that in git log, not in the
  equations.
- **Shared code lives inside analysis folders.** `analysis/31_power/netlist.py` is the netlist reader for all
  five. It is loaded by path with `importlib` (`34/if_model.py:_load`) or `sys.path.insert` (`35/paths.py`
  line 74). 35 imports `bucks` and `regulators` from 31 and `psrr` from the fallback folder 20. 34 loads 33's
  `rxdata.py`. A reviewer of 35 must also read parts of 31, 33, 34 and 20, and nothing lists those
  dependencies. `freshness.yaml` holds some of them, but it is not written for people.
- **Docstring and README disagree** in 35: the README says `paths.py` models regulators "by their
  supply-rejection and output-impedance curves" (line 38). The `paths.py` docstring (line 27) says output
  impedance is not published and the source is ideal. One of them is stale.
- **Figure code is the largest and hardest code** (31 `figures.py` + `methods.py` + `charts.py` = 2 026 lines;
  32 `figures.py` + `deck_*.py` = 1 792 lines). Lines run past 300 characters with slide text inside Python
  strings. In 33 to 35 the words moved to `review.yaml`, which is better. 31 and 32 still keep deck prose in
  code.
- **Magic numbers.** Mostly sourced in 33 to 35 (constants carry a sheet and page). 31 and 32 are uneven.
  `powerup_sim.py` is a copy of the 1-RX record (its own docstring says so) and still names 1-RX inputs. I did
  not grade the numbers themselves; that is the technical auditors' job.
- **Dead code** I could not measure reliably with a quick scan. One stale signal: `__pycache__` holds modules
  that are gone from other folders (`analysis/17_rf_chain/__pycache__/*.pyc` with no sources). The caches are
  gitignored, but they confuse a reader who lists the folder.

The worst files to review by hand: `31/figures.py`, `31/methods.py`, `33/build_stages.py` (130 over-long lines;
the stage table is a Python literal with prose sources inline), `35/paths.py` and `35/effects.py`, and
`32/powerup_sim.py` (an inherited copy).

---

## 3. SPICE review

Every simulation in the five folders:

| Analysis | Simulation (files) | .asc readable as a circuit? | .asc = netlist the batch run used? | Models present / fetched | README GUI command + what to plot + expected value | Board refdes? |
|---|---|---|---|---|---|---|
| 31 | `sim/hotplug_jack.asc/.cir`, `sim/hotplug_input.asc/.cir` | **Yes**: wired chain (8 and 2 wires) | same generator (`hotplug_circuit.py`); `test_hotplug_circuit.py::test_netlist_and_schematic_describe_the_same_circuit` | no vendor models | GUI command yes; probe and expected value are in the 31 README but buried in a 40 KB file | partial (`Lcable`, `Rcable`, part caps) |
| 32 | `sim/ldo_u22/u23/u24`, `tps_u21`, `ldo_fig23/24`, `powerup_asbuilt`, `powerup_case`, `port_all_case` (9 pairs) + 13 `.asy` symbols | **No**: 0 wires in all 9; `powerup_case.asc` is 176 symbols and 393 flags on a 4088 x 7424 sheet | `circuits.py` writes both; `--check` plus LTspice read-back (`sim/ltspice_readback.json`, `test_ltspice_itself_read_every_committed_schematic_back`): the strongest agreement test of the five | `lp5907.lib` is not present in this clone; `circuits.py --lib` writes it from `datasheets/files/ti/snvmap8.zip` (README line 151). `LTC2.lib` comes from the LTspice install | yes for `ldo_u23.asc`: node `out`, 1.62 V at 42.9 ms, with the hand formula. That is the model GUI instruction. Tree: "probe v1v8, v1v0, v3v3d" | yes for single regulators; nets are lower-case rail names |
| 33 | `sim/passives.asc`, `passives.net`, `passives_from_asc.net` (six benches) | **Yes**: 18 wires, laid out by bench | `passives.py` writes both; LTspice's own netlist of the `.asc` is committed and compared (`test_ltspice_netlist_of_the_schematic_equals_ours`) | S-parameter or model files from `fetch_sources.py` | yes: probes named, match formula given | bench names (`dc18`, `sh05`) rather than refdes |
| 33 | openEMS `sim/coupler_bare*.xml`, `coupler_mask_*.xml` (5) | geometry only. **No viewer in the image** (AppCSXCAD); the picture is `m_coupler_geom.png` | generated by `coupler_sim.py` | n/a | the README says what is modelled; no command opens it | Z1, U3, R17 named in prose |
| 34 | `sim/if_chain.asc`, `if_chain.net` (typical AC, channel A); 23 more netlists only in `build/cases.json` | **No**: 43 symbols, 92 flags, 0 wires | `if_cases.py` writes both; `test_schematic_and_netlist_describe_the_same_circuit`; `test_kicad_refdes_name_the_schematic_parts` | U45 vendor model from the LTspice library | **best**: plot `V(pinp)-V(pinn)`, expect 4.97 V (13.96 dB) at 1 MHz, and why | yes, board refdes |
| 35 | `sim/paths_{3V0,3V3A,5V,10V,ADC3V0,3V3D}.asc/.cir` (6), `sim/loadstep_{typ,worst_regulated,worst_dropout}.asc/.cir` (3) | **No**: 0 wires in all 9; `paths_3V0.asc` is 76 symbols and 152 flags | `paths.py`/`loadstep.py` write both; `test_step2_netlist_and_asc_describe_the_same_circuit`, `test_step4_...` | bead models inlined as R/L/C; regulators are behavioural `E ... FREQ` tables, not vendor models | GUI command for each file; "probe the tap nets named in `sim/paths_cases.json`". **No expected value** | **No**: lumps such as `C77x8`, `RC77x8`, `LC77x8` (8 capacitors as one); values `5.02991e-05`, `6.65162e-11` |

Answers to the brief:
- **Simulations with no human-readable schematic:** every 32 circuit (9), 34 `if_chain.asc`, every 35 circuit
  (9). Each opens in LTspice, but it is a grid of parts joined only by flag names. A reviewer has to
  rebuild the topology by hand from the labels. Add the 33 openEMS geometry: no viewer is shipped.
- **Schematic and netlist agreement:** good everywhere. Every pair comes from one generator, and every pair has
  a test. 32 and 33 also have LTspice itself read the `.asc` back. This is a strength; keep it.
- **Not committed as `.asc` at all:** 34's 23 corner, noise and transient netlists (in `build/cases.json`), and
  the corner variants of 32 and 35. That is reasonable (one `.asc` per circuit at the typical corner) and is
  stated in each README.
- **GUI instructions:** 34 and 32 (`ldo_u23`) give the command, the trace and the expected number. 35 gives the
  command but no expected value. 31's are buried. A reviewer cannot use the GUI commands remotely; they need
  the X11 desktop (`./run --sim-gui --print ...` shows the Docker command; the `fmcw3-sim` image is built,
  3 weeks old).

Why the `.asc` files are flag soup: the generators place each element at a grid position and flag every pin
(for example `35/paths.py` `asc_text`). There is a drawn picture of some circuits in the decks (31's
`m_circuit_*.png` are drawn from the netlist; 33 to 35 have `m_calc_*.png` block diagrams), but no picture of
the 35 or 32 circuits as simulated.

---

## 4. Artifacts

### Where outputs live, and can you tell committed from generated?

| Analysis | Committed results | Generated (gitignored `build/`) | Mixed in folder root |
|---|---|---|---|
| 31 | `sim/*.json` (16 files, incl. 479 KB `bucks.json`), `sim/fw_power_routed.rpt` | figures, `facts.json`, `sources.csv` (where.py schema) | outputs `rail_voltage.csv`, `temperature_audit.csv`, `local_temperature.csv` beside input `dcbias_cl21a106.csv` |
| 32 | `sim/*.json` incl. `facts.json` (102 KB), `traces.json` (538 KB), `powerup.json` (1.8 MB), `port.json` (1.4 MB) | only `build/whatif/` in this clone: no figures | inputs `ld39200_fig23/24.csv`, `bat54c_curves.csv`, `sequence.csv`, `fixes.csv`, `place_fix.csv` beside output `port_rows.csv` |
| 33 | root `*.json`, `*.csv`; `data/coupler_*.json`; `sim/passives_ac.json` | figures, `facts.json`, `sources.csv` (deckkit schema), `writeup.expanded.md` | inputs `chain.yaml`, `chain_1rx.yaml` beside 7 output JSONs and 6 output CSVs |
| 34 | `sim/*.json`; candidate filters in `data/*.coe` (outputs) | same as 33 + `cases.json`, `cache/sim/` | clean |
| 35 | `sim/*.json` (incl. 4.4 MB `paths_sim.json`, 1.2 MB `loadstep_sim.json`) | same as 33 | clean |

A person cannot tell inputs from outputs by location in 31, 32 or 33. The READMEs' "Outputs" section is the
only guide. The rule "results in `sim/`, inputs in `data/`" is followed by 34 and 35 only, and even 34 writes
outputs into `data/`.

### Tracing numbers and slides with `tools/where.py` (what actually happened)

| Try | Result |
|---|---|
| `where.py analysis/31_power 12.76` | Two exact candidates (`thermal.json:powers.max.p12_w`, `loads.json:budget...p12_W`) with model line and inputs. Good. |
| `where.py analysis/31_power --slide 8` | "20 candidate sources": `11.4` matched `vin_min_v` and also three `rail_voltage.csv` rows holding 11.378. Plausible, but the reader must judge. |
| `where.py analysis/32_sequencing --slide 8` | "65 candidate sources", all from `sim/facts.json`, each marked "no model script (the file is measured, read or exported, not computed here)". That is wrong: `verdicts.py` writes it. |
| `where.py analysis/32_sequencing "1.8 ms"` | Matched `v1v8_final_min_ambient_v = 1.755` (a voltage) and `nom_v.1V8 = 1.8`. The unit was ignored; misleading. |
| `where.py analysis/33_rf_chain --slide 10` | "0 candidate sources" (the slide is a table; tables are not traced). |
| `where.py analysis/34_if_adc 13.96` | Correct key `if_chain.json:probes.1 MHz.analytic_typ_db`, plus raw LTspice sweep points. OK. |
| `where.py analysis/34_if_adc "808 m"` | Correct `range.json` key, but marked "no model script": `range_model.py` is not mapped to `range.json`. Also `gain_db[84] = 8.0848 (x100)`. |
| `where.py analysis/34_if_adc --slide 5` | 39 candidates, many coincidental (`taps = 121` against `phase_deg[286] = 120.979`). |
| `where.py analysis/34_if_adc --slide 12` | 0 (a "how to run" slide). |
| `where.py analysis/35_supply_noise --slide 10` | 45 candidates, mostly LTspice sweep points (`power_5v6[100] = 5.6179`). |
| `where.py analysis/35_supply_noise "0.27 uV"` (the P5 headline) | First hit `effects.json:...if_gain_db = 0.274` (a dB value). The right number is not among the top hits. |

Why: `where.py` searches every number in `sim/*.json` and some hard-coded CSV names (`CSV_FILES`, `MODEL_OF`
in the tool list 31 and 33 files by name) for a value that rounds the same. The exact index already exists.
`tools/deckkit.py` writes `build/sources.csv` for 33 to 35 with one row per fact: slide, fact name, value, file,
key, model, inputs. For example, `grep ',12,' analysis/34_if_adc/build/sources.csv` gives the exact source of
every number on a slide. But `where.py --build` writes a *different* `build/sources.csv` (columns `slide,
title, number, key, stored, scale, model_line, inputs`), and that is what 31 has. The 34 README says "`where.py`
finds a number's source in `build/sources.csv`". It does not read that file.

Figures: a slide's figure name (for example `m_gain.png`) is found by grepping `figures.py` (`save(fig,
"m_gain.png")` at `34/figures.py:288`). Every slide has a "Sources:" line naming the data files. A figure-to-
function map is not written anywhere. Grade: hard to find, but findable.

### Are the built reports current?

| Report | Built | Last change to the analysis | Status today |
|---|---|---|---|
| `31_power.pptx`, `_ppt.pdf` | 12-09 10:15 | 12-12 08:58 (`7f702f8`, the kit refactor) | **older than HEAD; no `31_power.pdf` exists.** `build_report.py --check` fails: `writeup.md: unresolved reference build/tj.png` (line 140; the figure was dropped in `cedbbe1`, ana-12 step 8) |
| `32_sequencing.pptx`, `_ppt.pdf` | 12-09 10:15 | 12-12 08:58 | **older than HEAD; cannot rebuild.** `--check` stops: `analysis/31_power/datasheet.py`, `32/circuits.py`, `32/simcache.py` changed since the data; the fix is `./run --sim-batch python3 -u analysis/32_sequencing/run.py --full` (about 15 min cold). No `32_sequencing.pdf` either |
| `33_rf_chain.*` | 12-12 09:17 | 12-12 08:58 | current; `--check` ok (56 slides) |
| `34_if_adc.*` | 12-12 11:19 | 12-12 11:25 (`179585c`) | built 6 minutes before the last commit; `--check` ok (61 slides) |
| `35_supply_noise.*` | 12-12 17:19 | 12-12 17:25 (`35afaef`), and still moving | likely already behind; `--check` did not finish in 280 s (it runs `run.py --check`, about 4 min) |

`deck.yaml` is committed, but in 33 to 35 it is generated from `review.yaml` by `deckkit.py`. In 33 it was
already behind the committed `deckkit.py`: a `--check` regenerated it with a different corners-slide title. A
generated file that is committed, and that `--check` rewrites, will keep showing up as an unexplained diff.
Either stop committing it or test that it is current.

The freshness guard (`freshness.yaml` + `freshness.sha256.json`) is good: it compares *data* with *inputs* by
hash. Nothing ties a *built report* to a commit, though. The title slide has no date or hash (by the user's
rule), and the pptx metadata is the template's (creator and created date from 2017). A reader holding
`reports/31_power_ppt.pdf` cannot tell that it predates HEAD.

### Stale or superseded files beside current ones

- `analysis/17_rf_chain/`: untracked, only `build/` and `__pycache__/`. It looks like an analysis and fails
  `tests/test_runbooks.py` ("no README.md runbook").
- `analysis/12_rail_loads`, `15_rx1_powerup`, `20_adc_2rx_apply`: flagged `archive: true` / `fallback: true` in
  `deck.yaml`. That is invisible from a folder listing.
- `analysis/16_adc_2rx`, `11_board_1rx`: superseded by 34 and 31 (34's README says it "replaces" both). 16 has
  no archive flag, and `MANUAL.md` lists 16 with no "retired" mark.
- Current code reads the retired folders: `32/powerup_sim.py:92-93` (`12_rail_loads/sim/currents.json`,
  `11_board_1rx/sim/adc_input.json`), `32/sequence.py:39,430` (`11_board_1rx`), `35/paths.py:74`
  (`20_adc_2rx_apply/psrr.py`), `34/if_chain.py:232` (`16_adc_2rx/sim/adc_input.json`, as an anchor).
- `reports/` top level holds `15_rx1_powerup`, `16_adc_2rx`, `17_rf_chain`, `20_adc_2rx_apply` and `22_runbooks`
  builds next to 31 to 35. `reports/README.md` lists "Current parts reports" as 13, 14 and **15 ("it stays
  current")**. It does not list 30 to 35, and it says 20 has "no built copy", yet `reports/20_adc_2rx_apply.pdf`
  exists.
- `reports/temp/` holds 31 items: old mockups, "your edits" decks of 17 and 18, one-off scripts, and today's audit.
  It is not a place a reviewer should have to look.
- `tests/`: `test_par16_*`, `test_par15_adc.py`, `test_rx1_*` belong to superseded work. They sit beside
  `test_power.py`, `test_sequencing.py`, `test_rf_chain.py`, `test_if_adc.py` and `test_supply_noise.py`,
  whose names do not carry the folder number.
- The runbook gate fails in this clone: `pytest tests/test_runbooks.py` gives 4 failures (`17_rf_chain` no
  README; `20_adc_2rx_apply` README names `paths.py`/`effects.py`; `31_power` names
  `build/hotplug_ltspice`, a gitignored folder that exists only after a run; `35_supply_noise` has commands the
  checker cannot parse).

---

## 5. Consistency across the five folders

| Role | 31 | 32 | 33 | 34 | 35 |
|---|---|---|---|---|---|
| `run.py` (kit driver) | yes, 66 lines | yes, 291 lines, own CLI (`--full`, `--review`, `--case`) | yes | yes | yes |
| `review.yaml` (deck words) | **no** | **no** | yes | yes | yes |
| `deck.yaml` written by | `figures.py` + `methods.py` | `figures.py` + `deck_methods.py`, `deck_charts.py`, `deck_system.py` | `deckkit.py` | `deckkit.py` | `deckkit.py` |
| Facts file | `build/facts.json` | `sim/facts.json` (committed, by `verdicts.py`) | `build/facts.json` | `build/facts.json` | `build/facts.json` |
| `build/sources.csv` schema | where.py (fuzzy) | none built | deckkit (exact) | deckkit | deckkit |
| Data accessor module | none | `seqdata.py` | `rfdata.py` | `ifdata.py` | `supplydata.py` |
| Results location | `sim/` + root CSVs | `sim/` | root + `data/` + `sim/` | `sim/` (+ `data/` outputs) | `sim/` |
| Evaluation table in README | yes (mid-file, no figure/finding) | **no** | yes (with findings) | yes (no findings) | **no** |
| README sections | template + "What the analysis cannot show" | "Rerun everything", "Review and what if" (non-template names) | template | template | template |
| What-if form | `run.py --set` / each model `--set` | `run.py --case CORNER --set` (sim image) | `--set` | `--set` | `--set` |
| Rebuild command style | `./run python3` (38 times) | `./run --native python3` / `--sim-batch` | `--native python3`, `--native uv run python`, `uv run python`, `--sim sh -c "xvfb-run ..."` | `--native python3` | `./run uv run python` for the rebuild, `--native python3` for the steps |
| writeup sections | Summary / How it was checked / per topic | same as 31 | same as 31 | Summary / Method / Results / Cannot show | same as 34 |
| Tests file | `test_power*.py`, `test_temperature_audit.py`, `test_rail_voltage.py`, `test_hotplug_circuit.py` | `test_sequencing.py` | `test_rf_chain.py`, `test_level_plan.py`, `test_passives.py`, `test_rf_report.py` | `test_if_adc.py`, `test_if_adc_whatif.py` | `test_supply_noise.py` |
| Report builds today | **no** (writeup ref) | **no** (stale) | yes | yes | not checked (timeout) |

What a reviewer trips on with 31 and 32:
1. No `review.yaml`, so the deck text is spread through 2 000 lines of Python per folder. To change or check a
   slide sentence you edit code.
2. "Rebuild everything" in 31 is eleven `--check` commands, which build nothing. In 32 it is the report build
   only, and the real rebuild is in "Rerun everything" (eight commands, two images).
3. 32 needs the sim image for `run.py` itself. 31, 33, 34 and 35 run natively.
4. 32 commits `sim/facts.json`; the others generate facts.
5. `where.py` gives "no model script" for every 32 number.
6. The 31 README is 40 KB with whole paragraphs inside table cells. MANUAL 4a repeats it.
7. Neither has a built PDF write-up.

The five writeups also break `analysis/README.md`'s own rule ("Every report starts with these five sections:
Question, Inputs and assumptions, Method, Findings, Open decisions"). None does. Either the rule or the
writeups should change.

---

## 6. Top level

- **Index of analyses: none that is current.** `analysis/README.md` has no list. `MANUAL.md` 4a has a table:
  16 rows, not in number order (33, 34, 35 sit between 16 and 18; 31 and 32 come last), with no status column.
  "RETIRED" appears inside the prose of some rows and is missing from others (16, 11), and one cell runs to
  about 400 words. `analysis/22_runbooks` is "the index", but its `analyses.csv` predates 32 to 35. The
  directive-to-folder map is only in `PLAN.md`.
- **Fresh clone to one rebuilt report** (`MANUAL.md` 1, 2, 4, 8): the tools are covered (Docker, uv, KiCad
  10.0.5, `./run` modes, images built on first use, `fetch_sources.py`). The gaps:
  - The deck template `reports/templates/CPSL@Duke_Template.pptx` is not committed, and the build stops without
    it. MANUAL mentions it in section 4 but not in Setup, and does not say where to get it.
  - Nothing tells a newcomer which analyses rebuild without a simulator run today (31 and 32 do not).
  - Section 4 still describes the old folder layout (`writeup.md`, `deck.yaml`, `figures.py`).
- **Opening one simulation:** `./run --sim-gui ltspice <file.asc>` is documented (MANUAL 2), with X11 notes. It
  works only on a desktop session; the sim image takes about 25 minutes to build the first time. 32's board
  schematics also need `circuits.py --lib` first (in the 32 README only).
- **One place for open findings and decisions:** `docs/findings.md` (rendered from
  `analysis/30_requirements/findings_register.yaml`) is that place, and it is good. But its "Answered by"
  column names directives and steps (`ana-01 step 2`), not folders or slides. Only 9 rows link to an
  `analysis/` path. The decisions waiting on the user are spread over `STATUS.md` (one ~600-word table cell
  for the `analysis` row), each deck's decision table, and the register's "Options" column. No single table of
  open decisions links to the deck slide.

---

## (a) Ranked changes that would make human review easy

| # | What | Where | Effort | Scope |
|---|---|---|---|---|
| 1 | Make 31 and 32 build before Monday: drop or restore `build/tj.png` in `31/writeup.md:140`; rerun `32/run.py --full` (15 min, sim image) so the freshness record matches. Rebuild both. | `analysis/31_power/writeup.md`, `analysis/32_sequencing` | small (plus 15 min of compute) | per analysis |
| 2 | Write `analysis/INDEX.md` (or a section at the top of `analysis/README.md`): one row per folder with number, title, directive, status (current / superseded by NN / fallback / reference), one-line question, report file, and the reading order (30 -> 31 -> 32 -> 33 -> 34 -> 35). Generate it from a small `status:` field in each folder so a test keeps it current. Retire `22_runbooks` or make it this. | `analysis/`, `tools/` | small | rule + tool |
| 3 | Put an "Evaluation map" table at the top of every README: # / question / model / inputs / simulation (.asc) / output data / figure / slides / finding ids / test. Generate it from `review.yaml` and add a `findings:` key per evaluation and per check. | `RUNBOOK_TEMPLATE.md`, `tools/deckkit.py`, each README | medium | template + tool |
| 4 | One provenance tool. Make `where.py` read deckkit's exact `build/sources.csv` first (fact -> file -> key -> model line). Keep value search only as a fallback, labelled as a guess. Use one schema and one writer. Drop the hard-coded `CSV_FILES`/`MODEL_OF`; let each `freshness.yaml` or `run.py` model list name its outputs. | `tools/where.py`, `tools/deckkit.py` | medium | tool |
| 5 | Draw the LTspice schematics with wires: a left-to-right chain for each path (source -> regulator -> bead -> caps to ground), engineering values (`50.3u`, not `5.02991e-05`), one symbol per board part or a lump named for its members (`C77,C78..` in a comment), and a text block listing the refdes. Keep the read-back tests. Begin with 35 `paths_*` and 34 `if_chain`, then 32. | `35/paths.py`, `35/loadstep.py`, `34/if_cases.py`, `32/circuits.py`; a shared `asc` layout helper in `tools/` | large | tool + rule |
| 6a | Make `build_report.py --check` write nothing tracked (today it regenerates `deck.yaml`). Either stop committing the generated `deck.yaml` of the kit analyses, or add a test that the committed copy equals what `deckkit.py` gives. | `tools/build_report.py`, `tools/deckkit.py` | small | tool |
| 6 | Stamp each built report: write `reports/NN_name.build.json` (commit, dirty flag, freshness state, date) and put the short hash on the Backup "How to reproduce" slide (not the title, by your rule). `build_all.py --check` lists any report older than its sources. Fix `reports/README.md` (current list 30 to 35). | `tools/build_report.py`, `reports/README.md` | small | tool |
| 7 | Separate superseded work. Move the code that 32 and 35 still read (`12_rail_loads/sim/currents.json`, `11_board_1rx/route_space.csv`, `20_adc_2rx_apply/psrr.py`) into the current folders or a shared `analysis/lib/`. Then move 11, 12, 15, 16, 20 (and 00 to 03) under `analysis/archive/`. Delete the leftover `analysis/17_rf_chain/`. Move the old `reports/` top-level builds to `reports/archive/`. | `analysis/`, `reports/` | medium | per analysis + rule |
| 8 | Move shared code out of `31_power`: `netlist.py` (used by all five), `datasheet.py`, and the buck and regulator helpers 35 imports, into `analysis/lib/` or `tools/`. Each README lists "Reads from other analyses" as a short table. | `analysis/31_power/netlist.py` and importers | medium | rule |
| 9 | One layout rule: inputs in `data/`, committed results in `sim/` (rename to `results/` if you want it to say what it is), generated output in `build/`, nothing else at the root except code, `README.md`, `review.yaml`, `writeup.md`, `freshness.*`. Apply it to 31 (root CSVs), 32 (root CSVs, `sim/facts.json`), 33 (root JSON and CSV), 34 (`data/*.coe` outputs). Update `where.py` and the tests. | 31, 32, 33, 34 | medium | rule + per analysis |
| 10 | Bring 31 and 32 onto `review.yaml` + `deckkit.py`, so deck words live in YAML and `figures.py` only draws. | 31, 32 | large | per analysis |
| 11 | One command style in READMEs: `./run --native python3 ...` for models, `./run --sim-batch python3 -u ...` for LTspice/openEMS, `./run tools/build_report.py` for reports. Have `test_runbooks.py` reject the other forms (`./run python3`, `./run uv run python`, `--sim sh -c xvfb-run`). | 31, 33, 35 READMEs; `tests/test_runbooks.py` | small | rule + test |
| 12 | Short model headers: replace essay docstrings with a fixed header (Computes / Equations (with sheet and page) / Inputs / Outputs / Assumptions as a list / Run). Move history ("ana-NN step N", "review fix", "moved from") to git. Wrap code at 120 columns. Start with `35/paths.py`, `33/build_stages.py`, `31/figures.py`. | model files | medium | rule (lint) |
| 13 | Rewrite `analysis/README.md` and `MANUAL.md` 4 and 4a for the kit layout. Replace MANUAL 4a's paragraph cells with one line per analysis linking to the README. Fix the writeup-sections rule to match what the writeups do (Summary / Method / Results / What it cannot show / Reproducing). | `analysis/README.md`, `MANUAL.md` | small | rule |
| 14 | Add a "Decisions open" table to `docs/findings.md` (or `STATUS.md`): id, question, options, recommendation, analysis folder, deck slide. Make the register's "Answered by" link the folder. | `analysis/30_requirements/render_findings.py` | small | tool |
| 15 | Every GUI instruction gives the trace and the number to expect (34 and 32's `ldo_u23` are the model). Add it for 35's nine circuits and 32's tree circuits. | 35, 32 READMEs | small | per analysis + template |
| 16 | Ship AppCSXCAD in the sim image or commit a rendered view of each openEMS geometry, with the command. | `docker/Dockerfile.sim` or 33 | small to medium | per analysis |

---

## (b) Proposed standard folder and README

Based on 34 (cleanest folder), 33 (best README table), 34's GUI paragraph, and `review.yaml`.

```
analysis/NN_name/
  README.md          runbook (outline below); its evaluation map is generated
  review.yaml        the deck's words: evaluations (with findings:), checks, decisions, risks
  writeup.md         the report text with {{fact:...}} and {{table:...}}
  run.py             runs every model in order (tools/analysis_kit.py)
  freshness.yaml     inputs of the data; freshness.sha256.json is written by run.py
  <model>.py         one file per evaluation, named for it (if_response.py, noise.py, ...)
  <part>data.py      datasheet constants with sheet and page (one file per part family)
  figures.py         draws charts and tables, writes build/facts.json; no deck prose
  data/              inputs only: digitised curves, firmware files, hand tables (each with a source line)
  sim/               committed results (*.json) and committed circuits (*.asc + *.cir, one pair per circuit)
  build/             generated, gitignored: figures, facts, sources.csv, cache, whatif/
```

Cross-analysis code goes in `analysis/lib/` (netlist reader, buck and regulator models, asc writer), never
imported by path from another analysis folder. Superseded folders go to `analysis/archive/`.

README outline (each heading fixed, checked by `test_runbooks.py`):

1. **What this answers** (2 lines) and **Status**: current / superseded by NN; directive; report files; the
   date and commit of the last full run.
2. **Evaluation map** (generated): # | question | model | inputs | simulation | results | figure | slides |
   findings | test.
3. **Read in this order**: the deck (`reports/NN_name_ppt.pdf`), then the README, then each model in the map
   order. This is also the review order.
4. **Rebuild**: the one command for the data, the one for the report, times, whether a simulator is needed,
   and what `--check` does.
5. **Each evaluation**: the command alone with `--show`; the equations in one line; the simulation batch
   command; the GUI command, the trace to plot and the number to expect; the test.
6. **What if**: the names each model owns; three worked examples with old and new values.
7. **Inputs**: a table of file, source (datasheet id and page, other analysis, netlist), committed or fetched.
   Include **Reads from other analyses** as its own sub-table.
8. **Outputs**: a table of file, written by, committed or generated.
9. **Tests**: a table of headline, test command, second method.
10. **Known gaps**: each with its finding id.

---

## (c) How to review an analysis: a one-page guide for Monday

Use this per analysis, in the order 33, 34, 31, 35, 32. 33 and 34 build cleanly today. 31 and 32 need fix 1
first. 35 is still changing.

**0. Once (10 minutes).**
```
cd ~/Documents/pcb_work/fmcw3-ckflight
git log -1 --oneline                                   # note the commit you review
ls reports/templates/CPSL@Duke_Template.pptx           # the deck build needs it
./run --native uv run pytest tests/test_runbooks.py -q # 4 known failures today (section 4)
```

**1. Read the deck first (30 to 45 minutes).** Open `reports/NN_name_ppt.pdf`. Slide 2 lists the evaluations.
Each "Method N" group has four parts: what was done, the calculation, results, how to run. Then come the
results, the decisions and the backup. Write down the 3 to 5 numbers you care about and their slide numbers.
*Check the build is current:* `ls -l reports/NN_name*` against `git log -1 --format=%cd -- analysis/NN_name`.
If the deck is older, rebuild it (step 5).

**2. Open the runbook.** `analysis/NN_name/README.md`. The table at the top (33, 34; mid-file in 31) maps each
evaluation to its script and result file. For 33 to 35, `review.yaml` `evaluations:` gives the question,
parts, inputs, sources, run and test of each method, in deck order.

**3. Trace your numbers to code (per number, 2 minutes).**
- 33, 34, 35 (exact): `grep ',<slide>,' analysis/NN_name/build/sources.csv` gives the fact, value, data file,
  key and model for every number on that slide. If `build/` is empty, run
  `./run tools/build_report.py analysis/NN_name --check` first.
- 31, 32 (guess): `./run --native python3 tools/where.py analysis/NN_name "<number> <unit>"`. Treat the hits as
  candidates. For 32, the writer of `sim/facts.json` is `verdicts.py`.
- Then open the model at the line named and check the equation against the datasheet constant. Constants with
  sheet and page sit at the top of the model or in `*data.py` / `adc_numbers.py`.

**4. Rerun one evaluation and print its table (1 minute each).**
```
./run --native python3 analysis/34_if_adc/if_model.py --show
./run --native python3 analysis/33_rf_chain/run.py --check        # whole analysis, writes nothing (~2 min)
./run --native python3 analysis/34_if_adc/run.py --check          # under a minute
```
Each model takes `--show` (print the table), `--check` (compare with the committed data, write nothing) and
`--set NAME=VALUE` (what-if). Try one of your own:
```
./run --native python3 analysis/34_if_adc/run.py --set C13=47p    # committed vs new, nothing written
./run --native python3 analysis/34_if_adc/run.py --set isolation_db=30
```

**5. Rebuild the report from the committed data (1 to 3 minutes).**
```
./run tools/build_report.py analysis/34_if_adc --check   # validate only
./run tools/build_report.py analysis/34_if_adc           # writes reports/34_if_adc.pdf, .pptx, _ppt.pdf
```
It refuses stale data and names what to rerun. Do not use `--allow-stale` for a review copy.

**6. Look at a circuit (needs your desktop; 5 minutes).**
```
./run --sim-gui ltspice analysis/34_if_adc/sim/if_chain.asc       # plot V(pinp)-V(pinn): 4.97 V (13.96 dB) at 1 MHz
./run --sim-gui ltspice analysis/31_power/sim/hotplug_input.asc   # drawn with wires
./run --sim-gui ltspice analysis/33_rf_chain/sim/passives.asc     # drawn with wires; probe V(dc18_out)
./run --native python3 analysis/32_sequencing/circuits.py --lib   # first, for the 32 board circuits
./run --sim-gui ltspice analysis/32_sequencing/sim/ldo_u23.asc    # node out: 1.62 V at 42.9 ms
```
Expect the 32, 34 and 35 schematics to be a grid of parts joined by net labels, with no wires (section 3).
Read the topology from the netlist beside it (`.cir` / `.net`), which is the same circuit (a test checks
this).

**7. Run the headline tests (under a minute each).**
```
./run uv run pytest tests/test_if_adc.py -q
./run uv run pytest tests/test_rf_chain.py tests/test_level_plan.py tests/test_passives.py -q
./run uv run pytest tests/test_power.py tests/test_hotplug_circuit.py -q
./run uv run pytest tests/test_supply_noise.py -q
./run uv run pytest tests/test_sequencing.py -q
```

**8. Check the findings.** Open `docs/findings.md` and filter by the directive (ana-01 = 31, ana-02 = 32,
ana-03 = 33, ana-04 = 34, ana-05 = 35; the map is in `PLAN.md`). Each row's Evidence column should match the
deck's item slide. Each row's Options column is a decision for you.

**What to write down per analysis:** commit reviewed; numbers traced (slide, file:key, model line, OK or not);
one what-if tried; circuits opened; anything you could not trace in five minutes. That last list is the
organization debt to fix first.
