# 31_power: runbook

ana-01: the power tree of the 2-RX board (`kicad/`), read from today's netlist: the load on every rail, the bucks,
regulators, thermal model, temperature audit and the 12 V input, with the report and deck (final state, step 7). Python
models; one circuit (the 12 V hot plug) also committed as a SPICE netlist and LTspice schematic. The folder replaces `analysis/12_rail_loads` (retired: `fallback: true`, its READMEs name
this folder) and the power part of `analysis/16_adc_2rx` (a note in its README; its files stay because other analyses read
them).

## What this answers

Does every part of the power tree stay inside its limits, typical and at the worst case: the load on every rail, each
buck's loop, on-time, inductor and output, each linear regulator's headroom, loop and load step, the voltage at every
supply pin of every load, the heating of the hot parts and the ratings of every BOM line, and what the 12 V input survives
(ripple of the shared node, hot plug). The answer to each is a row of `coverage.yaml`; the deck and the writeup open with
them.

## Survey

`coverage.yaml` (`survey: normal`; ana-01 audit, survey stage 1) puts every item of the subject in one row: the power
sheet, every supply rail net on every sheet with its bead-filtered branches, and every part with a pin on one of them.
`./run --native python3 tools/coverage.py analysis/31_power --show` prints the rows with their status, `--flagged` only the
flagged ones, `--missing` the items in no row (none), `--check` exits 1 on an error. Each row's number is a key of
`sim/survey.json`, written by `survey.py` from the LTspice results of the survey circuits and the committed results of the
older evaluations; `sim/survey.json#corners` is the one corner table (every factor varied and every placeholder, with its
range and source). The survey circuits:

```
./run python3 analysis/31_power/survey_circuits.py --check
./run python3 analysis/31_power/survey_circuits.py --fit
./run --sim-batch python3 -u analysis/31_power/survey_ltspice.py ltspice analysis/31_power/build/survey_ltspice
./run python3 analysis/31_power/survey_ltspice.py collect analysis/31_power/build/survey_ltspice
./run python3 analysis/31_power/survey.py --check
./run python3 analysis/31_power/survey.py --thermal-note
```

In order: the circuits `sim/sv_*` (no flag writes them, `--check` compares); `--fit` refits `sim/survey_fit.json` from the
sheets' figures, then writes the circuits; the LTspice run (`--skip=NAME` leaves one circuit out); `collect` writes
`sim/survey_ltspice.json`; `survey.py` writes `sim/survey.json` (no flag) or compares (`--check`); `--thermal-note` prints
the board rise with a film coefficient that depends on temperature (notes only, nothing written).

The LTspice run takes a few minutes (the switching board circuit most of it); its results are cached by the circuits' hash.
Open any circuit with `./run --sim-gui ltspice analysis/31_power/sim/<name>.asc`. What to plot and what to expect (the
numbers are `sim/survey_ltspice.json`):

| Circuit | Plot | Expect |
|---|---|---|
| `sim/sv_buck_anchor_loop` (the sheet's 500 kHz design and two Table 9-2 rows) | `-V(out)/V(fbx)`, Bode | step 1: crossover 12 kHz, phase margin 45 deg; steps 2, 3: 62 and 57 deg |
| `sim/sv_buck_anchor_step` (Figure 9-6) | `V(out)` around t1, t2 | about 216 mV over and under for the 1 A step (sheet 236 / 226 mV) |
| `sim/sv_buck_u17_loop`, `_u18_`, `_u19_` (8 corners each) | `-V(out)/V(fbx)` | step 1 (typical): 22, 23, 25 deg at about 13 kHz; worst step: -38, 2, -0 deg |
| `sim/sv_buck_u17_step`, `_u18_`, `_u19_` | `V(out)` at the load step | typical dips 34, 164, 90 mV; U17's worst corner oscillates (unstable loop) |
| `sim/sv_board_12v` (3 steps: one node; trace; staggered clocks) | `V(n12)` .. `V(n21)`, `I(C60)` .. `I(C89)` | node ripple 25 mV p-p (step 1), up to 105 mV at U21's input (step 2); C62 0.36 A RMS |
| `sim/sv_hotplug_fb11` (9 cables) | `V(con)`, `V(n12)`, `I(Lcable)` | central (1 uH, 0.1 ohm): 39 V at C64, 33 V on the rail, 48 A; worst 47 V, 74 A |
| `sim/sv_ldo_u22_loop` .. `_u25_` | `-V(out)/V(fbx)` | phase margin -4, 1, 0, 2 to 4 deg (at the edge of Figure 20's stable area) |
| `sim/sv_ldo_u20_loop`, `_u39_`, `_u21_` | `-V(out)/V(fbx)` | 87 to 88, 75, 46 to 55 deg |
| `sim/sv_ldo_*_step` | `V(out)` at the load step | U22 511 mV, U25 340 mV (ringing), U23 62 mV, U24 23 mV, U20 6 mV, U39 3 mV |

## Evaluation map

| Row group of coverage.yaml | Evaluation (script) | Result file |
|---|---|---|
| Buck loops (`u17_loop` ..), output capacitors, start-up | `survey_circuits.py`, `survey_ltspice.py` | `sim/survey_ltspice.json` -> `sim/survey.json` |
| Buck on-time, inductor peak | `bucks.py` | `sim/bucks.json` |
| 12 V hot plug, input capacitors, FB11, jack | `survey_circuits.py` (`sim/sv_hotplug_fb11`, `sim/sv_board_12v`) | `sim/survey_ltspice.json` |
| Regulator headroom | `survey.py` (Ron dropout) from `regulators.py` | `sim/survey.json#headroom` |
| Regulator loops and load steps | `survey_circuits.py` (`sim/sv_ldo_*`) | `sim/survey_ltspice.json` |
| Every rail and every load's supply pin | `rail_voltage.py` | `sim/rail_voltage.json` |
| PA junction, LED resistors, beads | `thermal.py`, `temperature_audit.py` | `sim/thermal.json`, `temperature_audit.csv` |

## Read in this order

The writeup's Survey section and its flags; then `coverage.yaml` beside `sim/survey.json`; then the evaluation of a flagged
row (the table above); then the older sections of the writeup, which stay the analysis of record until the deep dives
reconcile them with the survey's models.

## Rebuild everything

```
./run python3 analysis/31_power/consumers.py --check
./run python3 analysis/31_power/currents.py --check
./run python3 analysis/31_power/vccint.py --check
./run python3 analysis/31_power/loads.py --check
./run python3 analysis/31_power/bucks.py --check
./run python3 analysis/31_power/regulators.py --check
./run python3 analysis/31_power/thermal.py --check
./run python3 analysis/31_power/temperature_audit.py --check
./run python3 analysis/31_power/input12v.py --check
./run python3 analysis/31_power/hotplug_circuit.py --check
./run python3 analysis/31_power/rail_voltage.py --check
```

Each evaluation runs alone, prints its table, and takes the same flags (ana-12 step 7; `--help` prints them and runs nothing):
no flag writes the committed data and prints the table; `--show` prints the table and writes nothing; `--check` rebuilds in
memory, runs the model's checks and compares with the committed files, and **never writes** (exit 1 when they differ);
`--verbose` adds the model's detailed text; `--set NAME=VALUE` changes one input for the run (see "What if" below).

Or all of it, in order, in one command (about 3 minutes; `--check` of every model about 1 minute, the thermal solve cached),
which iterates the one loop to its fixed point and stops on the first failure:

```
./run python3 analysis/31_power/run.py [--from NAME] [--max-iter N] [--check] [--show] [--set NAME=VALUE ...]
```

Order matters: each step reads the `sim/` file of the one before. The FPGA core current is in the loop (ana-12 step 4): the
static part of `vccint.json` depends on the junction temperature that `thermal.json` gives U30 (clamped at its rated 100 C,
rounded to 0.1 C), `loads.json` sums it into the 1V0 rail and the 12 V budget, and `thermal.py` turns the powers back into
junctions; `run.py` runs `vccint, loads, bucks, regulators, thermal, temperature_audit` until none of seven files changes
(three passes from a changed netlist). The loop (ana-12 step 2) is `regulators.json` (dissipation of
each regulator) -> `thermal.json` -> `local_temperature.csv` (written by `temperature_audit.py`) -> `bucks.py` and
`regulators.py` (the temperature of their divider resistors) -> `regulators.json`. It is broken at the power: the dissipation
`thermal.py` reads is the worst over tolerance, supply and ambient (no local temperature in it), so the temperatures do not move
the powers that make them. `run.py` states the iteration and proves it, and does not assume two passes: it repeats the loop until a whole pass changes none
of its seven files (a sha256 of each before and after), and that pass is the fixed point. From a committed state at the fixed
point that is one pass; when an input changes it is as many as it takes (the trial of the audit showed that "the second pass is
the fixed point" does not hold: the FPGA's static current follows its junction, which follows the powers). The what-if runs of
the section below took three passes: pass 1 gives `thermal.json` and the new `local_temperature.csv`; pass 2 gives `bucks.json`,
`regulators.json` and `vccint.json` their new divider and junction temperatures and changes neither the powers nor
`thermal.json`; pass 3 changes nothing. It fails after `--max-iter` passes (default 8) and says which files still change. The
`--check` runs above are for the committed state afterwards, and `run.py --check` is all of them in one command.

Corners (ana-12 step 2, the goal's audit rule). Every electrical check of `bucks.py` and `regulators.py` reports four columns:
typical; worst over tolerance, supply and the ambient range (`ambient`, the divider at 0 and 70 C); worst with the local
temperature of the typical board on top (`local_typ`); and worst with the local temperature of the worst-case board on top
(`local_worst`, the headline). The local temperature of a divider resistor is clamped at its rated maximum, 155 C
(`dk-0402wgf6802tce` p5, `bucks.R_T_MAX_C`): a resistor hotter than that is a thermal finding of the temperature audit, not an
electrical corner. `bucks.part_temps(ref, case, clamp=True)` is the one function; `by_case` of each rail in `sim/bucks.json` and
`headroom.cases` of each regulator in `sim/regulators.json` hold the columns.
Then the report and deck:

```
./run tools/build_report.py analysis/31_power
```

`figures.py` reads the `sim/` files, `temperature_audit.csv` and the limits, and writes `build/` (the charts, the
tables, `facts.json`) and `deck.yaml` (`standard: design-review`, no slide cap); `writeup.md` is the report. The deck's
"Methods" section (ana-10) comes from `methods.py`, which `figures.py` calls: six groups of slides, each tagged "Method N",
one per evaluation, each with what was done (the schematic crop or board picture of the parts, from `tools/pictures.py`),
the model (a block diagram with the values used, or the circuit drawn from the committed netlist), the results and how to
run it. The command that reruns each evaluation alone:

| Method | Evaluation | Rerun alone | Writes | Test of its headline |
|---|---|---|---|---|
| 1 | Rail loads | `./run python3 analysis/31_power/loads.py` (after `consumers.py`, `vccint.py`, `currents.py` when the netlist changed) | `sim/loads.json` | `tests/test_power.py -k "hand_sum or rail_membership or pass_through"` |
| 2 | Bucks U17 to U19 | `./run python3 analysis/31_power/bucks.py` | `sim/bucks.json` | `tests/test_power.py -k "p1_ or p2_ or peak_current or output_capacitance_and_ripple"` |
| 3 | Regulators U20 to U25, U39 | `./run python3 analysis/31_power/regulators.py` | `sim/regulators.json` | `tests/test_power.py -k "headroom or dissipation or output_capacitance_u2 or regulator_loads"` |
| 4 | Thermal model | `./run --native python3 -I analysis/31_power/thermal.py --geom` (only when the board changes), then `./run python3 analysis/31_power/thermal.py` | `sim/thermal_geom.json`, `sim/thermal.json` | `tests/test_power.py -k "thermal or plate or ep_path or corr_path or junction or pa_current"` |
| 5 | Temperature audit | `./run python3 analysis/31_power/temperature_audit.py` | `temperature_audit.csv`, `local_temperature.csv` | `tests/test_temperature_audit.py` |
| 6 | 12 V input and hot plug | `./run python3 analysis/31_power/input12v.py`, then `./run python3 analysis/31_power/hotplug_circuit.py`; open `./run --sim-gui ltspice analysis/31_power/sim/hotplug_input.asc`; run the circuits in LTspice with `./run --sim-batch python3 -u analysis/31_power/hotplug_ltspice.py ltspice analysis/31_power/build/hotplug_ltspice` | `sim/input12v.json`, `sim/hotplug_*.cir`, `.asc` | `tests/test_hotplug_circuit.py`, `tests/test_power.py -k "input or hot_plug or faults"` |

The pictures and charts of the section are written to `build/m_*.png` (`m_sch_*` schematic crops, `m_board_*` board pictures,
`m_calc_*` block diagrams, `m_circuit_*` the hot-plug circuits drawn from `sim/hotplug_*.cir`, `m_waveforms.png` the same
netlists integrated again in Python). `tests/test_power_methods.py` checks the groups, that every command names files and
tests that exist, and that the waveforms peak where the model does.

## Simulations and models

The survey circuits (ana-01 audit; section "Survey" above), each a netlist and a schematic drawn with wires, written by
`survey_circuits.py`: `sim/sv_board_12v.cir`, `sim/sv_board_12v.asc`; `sim/sv_hotplug_fb11.cir`, `sim/sv_hotplug_fb11.asc`;
`sim/sv_buck_anchor_loop.cir`, `sim/sv_buck_anchor_loop.asc`, `sim/sv_buck_anchor_step.cir`, `sim/sv_buck_anchor_step.asc`;
`sim/sv_buck_u17_loop.cir`, `sim/sv_buck_u17_loop.asc`, `sim/sv_buck_u17_step.cir`, `sim/sv_buck_u17_step.asc`;
`sim/sv_buck_u18_loop.cir`, `sim/sv_buck_u18_loop.asc`, `sim/sv_buck_u18_step.cir`, `sim/sv_buck_u18_step.asc`;
`sim/sv_buck_u19_loop.cir`, `sim/sv_buck_u19_loop.asc`, `sim/sv_buck_u19_step.cir`, `sim/sv_buck_u19_step.asc`;
`sim/sv_ldo_u20_loop.cir`, `sim/sv_ldo_u20_loop.asc`, `sim/sv_ldo_u20_step.cir`, `sim/sv_ldo_u20_step.asc`;
`sim/sv_ldo_u21_loop.cir`, `sim/sv_ldo_u21_loop.asc`, `sim/sv_ldo_u21_step.cir`, `sim/sv_ldo_u21_step.asc`;
`sim/sv_ldo_u22_loop.cir`, `sim/sv_ldo_u22_loop.asc`, `sim/sv_ldo_u22_step.cir`, `sim/sv_ldo_u22_step.asc`;
`sim/sv_ldo_u23_loop.cir`, `sim/sv_ldo_u23_loop.asc`, `sim/sv_ldo_u23_step.cir`, `sim/sv_ldo_u23_step.asc`;
`sim/sv_ldo_u24_loop.cir`, `sim/sv_ldo_u24_loop.asc`, `sim/sv_ldo_u24_step.cir`, `sim/sv_ldo_u24_step.asc`;
`sim/sv_ldo_u25_loop.cir`, `sim/sv_ldo_u25_loop.asc`, `sim/sv_ldo_u25_step.cir`, `sim/sv_ldo_u25_step.asc`;
`sim/sv_ldo_u39_loop.cir`, `sim/sv_ldo_u39_loop.asc`, `sim/sv_ldo_u39_step.cir`, `sim/sv_ldo_u39_step.asc`. The custom symbols are
`sim/sv_B.asy` (a behavioural source) and `sim/sv_X_MPZ2012S101AT000_p.asy` (FB11, TDK's model, `.include`d from
`datasheets/files/tdk/mpz2012s101at000_p.mod`, not copied here).

Each step is a Python model. The one simulated circuit, the hot plug of the 12 V input (step 10), is also committed as a
SPICE netlist and an LTspice schematic (`sim/hotplug_jack.cir`, `.asc`, `sim/hotplug_input.cir`, `.asc`), written by
`hotplug_circuit.py`. LTspice (Wine, in the `fmcw3-sim` image) runs the netlists over the assumed cable range
(ana-12 step 5, `hotplug_ltspice.py`; the model is in the tools image and LTspice in the sim image, hence three commands):

```
./run python3 analysis/31_power/hotplug_ltspice.py nets analysis/31_power/build/hotplug_ltspice
./run --sim-batch python3 -u analysis/31_power/hotplug_ltspice.py ltspice analysis/31_power/build/hotplug_ltspice
./run python3 analysis/31_power/hotplug_ltspice.py collect analysis/31_power/build/hotplug_ltspice
./run python3 analysis/31_power/hotplug_ltspice.py check
```

(`--sim-batch` runs the command that follows in the sim image under a virtual display, which Wine needs; it wraps the command in `sh -c`,
because `xvfb-run` as the container's own process hangs here. About 8 minutes for the 24 runs. The schematics open in the
LTspice GUI with `./run --sim-gui ltspice analysis/31_power/sim/hotplug_input.asc`.) `collect` writes `sim/hotplug_ltspice.json`: for each circuit (jack, input) and cable (L 0.5, 1, 2 uH; R 0.03, 0.1,
0.2, 0.4 ohm) the LTspice peak, the model's and the closed form of a constant capacitance. Result: LTspice and the model agree to
0.7 % at every cable (the integrator is not the uncertainty), the peak runs from 12.6 to 47.7 V over the cables (the cable is),
and the constant-capacitance closed form stays at 12.6 to 24.1 V, under twice the 12.6 V input: the peak of the real circuit passes
twice the input because the 10 uF ceramics keep 18 % of their capacitance at 12 V, so the same energy sits at a higher voltage.

1. **Netlist** (`netlist.py`). `kicad-cli sch export netlist` of `kicad/fmcw3.kicad_sch`, headless, parsed into parts
   (value, MPN, LCSC number, sheet) and nets. Every other module reads its part values and connections from it.
   - `./run python3 analysis/31_power/netlist.py`
2. **Consumers per rail** (`consumers.py`). Follows each regulator output (12 V after FB11, the bucks U17 to U19, the
   LDOs U20 to U25 and U39, U21) through ferrite beads and 0 ohm links to every part it feeds; an LDO passes its load
   plus its ground current back to its input rail. `EXPECTED` lists the refdes, value and pin-net pairs the model
   depends on; the build stops when the netlist differs.
   - `./run python3 analysis/31_power/consumers.py --check` (`--show` prints the walk). Writes `sim/consumers.json`.
3. **FPGA core current, 1V0** (`vccint.py`; ana-12 step 4). Core current = dynamic + static(Tj). Dynamic: the routed Vivado
   power report of the firmware repo (copy in `sim/fw_power_routed.rpt`; `report_power`, process typical, no activity file),
   typical as reported, worst case times K_TOGGLE = 4. Static: DS181 Table 5 (`amd-ds181-artix7-datasheet` p5, p7: ICCINTQ 155
   mA + ICCBRAMQ 4 mA, typical process, 85 C Tj) carried to the junction temperature the thermal model gives U30 (clamped at
   the rated 100 C, p3) by the exponential through Vivado's own 16 mA at 26.3 C (it doubles every 17.9 C); the worst case
   times `PROCESS_MAX` = 2. XPE, the sheet's tool for other conditions (p7 note 3), is not installed and has no design to
   read here, so the static term is a bound from DS181; the process factor is an allowance, not a sheet figure, and is the
   first thing a Vivado/XPE run of the final design replaces.
   - `./run python3 analysis/31_power/vccint.py --check` (`--fetch` refreshes the report copy from
     `davidmhunt/fmcw3-ckflight-fw` with `gh api`: needs network and a GitHub login, and changes the stored copy).
     Writes `sim/vccint.json`.
4. **Current per consumer** (`currents.py`). One row per (part, supply path), typical and maximum, with a manifest id
   and PDF page, or `computed` (Ohm's law on netlist values, C V f), `bound` (stated allowance), `step3` (the FPGA
   core) or `unknown`. The QPA9501 (U14) is `unknown`: its datasheet gives the supply current only at 22 dBm average
   (`qorvo-qpa9501-datasheet` p.2), not at the required TX power (`tx_power_min_dbm` of `limits.yaml`); the 22 dBm row
   is carried as a floor and every total is reported with and without it.
   - `./run python3 analysis/31_power/currents.py --check` (`--show`). Writes `sim/currents.json`.
5. **Rail loads and the 12 V budget** (`loads.py`). DC load per rail, inductor ripple (`ti-lmr51420-datasheet` eq. 10)
   and peak against the APS0650M330A pass marks (`coilank-aps-series-datasheet` p.6), buck efficiency from the
   datasheet's 1.1 MHz curves (p.7, read from graphs; the fitted converters are the 1.1 MHz variant) with the fitted
   inductor's copper loss I^2 x 0.178 ohm added once to the input power (the graph does not contain it; the converter's own
   loss for the thermal model is the graph's loss with nothing subtracted), the 12 V current at 12 V and at the lowest
   input, and the load on every LDO against its rating.
   - `./run python3 analysis/31_power/loads.py --check` (`--show`). Writes `sim/loads.json`.

6. **Bucks U17 to U19** (`bucks.py`, step 2). From the LMR51420 equations over the 12 V range (11.4 to 12.6 V), the
   switching frequency (0.95 to 1.25 MHz, `ti-lmr51420-datasheet` p5), Vfb, divider tolerance and TCR, the inductor
   tolerance (33 uH +-20 %) and the derated output capacitance: on-time against tON_MIN and the input voltage at
   which frequency foldback starts (P1); ripple ratio against the 20 to 60 % of p18 (P2); peak against the inductor
   Isat and the current limit; output ripple; what the sheet allows one to say about loop stability and what needs the
   encrypted model (`cannot_show`). The options for the register (inductor value over the APS0650 rows of p6, the
   500 kHz variant for U17, U17 fed from 5V6) are each recomputed for every check, per rail, in `options` of the
   output. The only DC-bias curve on file is the Samsung CL21A106KAYNNN (10 uF 0805): `dcbias_cl21a106.csv` is its
   plot read by `read_dcbias.py` (reads pixels of the vendor PDF; run once, the CSV is committed). Capacitors
   with no curve are not counted in the minimum capacitance.
   - `./run python3 analysis/31_power/bucks.py --check` (`--show`). Writes `sim/bucks.json`.
   - The temperature of each part is the ambient (0 and 70 C) until `local_temperature.csv` (columns `refdes,
     t_local_min_c, t_local_max_c`, written by step 5) exists; `bucks.py` then reads it, and its output says which.

7. **Linear regulators U20, U39 (LP5907), U21 (TPS7A4901), U22 to U24 (LD39200 adjustable), U25 (LD39200 3.3 V)**
   (`regulators.py`, step 3; finding P6). Per regulator, typical and worst case: the output voltage corners (reference
   accuracy over -40 to 125 C, divider +-1 % and TCR, feedback current); the input headroom `Vin_min - Vout_max - Vdo`
   with Vin_min from the source rail (the 3V8 and 5V6 buck corners of `bucks.py` less half their ripple, the 12 V less
   the FB11 drop) and the sheet's dropout at its rated current at every load (no scaling with the load; where the sheet prints
   a typical curve down to the load, TPS7A49 Figure 10 and LD39200 Figure 9, the margin with it beside), in the four columns
   of the corner rule, and, when the margin is negative, the output the regulator then gives (Vin minus dropout) against the
   lowest supply of the parts on it (`LOAD_RANGES`: U22's mixer, PA and PLL; U24's PLL and IF amplifier); the input
   maximum against the sheet's operating range; the load against the rating and the current limit (the QPA9501 floor
   keeps U22 marked incomplete); the dissipation `(Vin - Vout) Iout + Vin Iq` and a junction-temperature bound from
   the sheet's RthJA (step 4 replaces it with the board path); and the output capacitance derated for DC bias,
   tolerance and class against the stability range of each sheet (LP5907 0.7 to 10 uF, TPS7A49 2.2 to 10 uF, LD39200 1 to
   22 uF with the ESR window of Figure 20 read from the plot). The capacitors with no DC-bias curve on file count nothing
   in the minimum that can be shown; the output gives the loss they could suffer and still meet it. `options` adds
   10 uF 25 V parts to the regulator that falls short (U21).
   - `./run python3 analysis/31_power/regulators.py --check` (`--show`). Writes `sim/regulators.json`.
   - The part temperature is the ambient until `local_temperature.csv` exists, as for `bucks.py`.

8. **Thermal** (`thermal.py`, step 4; finding P9). The dissipation of every hot part (the PA U14, ADC U8, FPGA U30, the
   LDOs U20 to U25 and U39, U21, the bucks U17 to U19; typical and maximum, from `currents.json`, `regulators.json` and
   `loads.json`, the PA at its 22 dBm floor current less the RF leaving at the SMA), the board's total (12 V input power less
   that RF), and each junction temperature on the board copper: the plate model of `plate_physics.py` (this folder; moved
   out of the retired `analysis/20_adc_2rx_apply/thermal.py` in ana-12 step 1) with every part a source on the same
   plate, so the board's own heating, the neighbours' hot spots, each part's spreading and its package path add up. The
   package path is theta JC plus the pad copper and GND vias (`ep`: U14, U22 to U25), theta JB plus the GND lead (`lead`:
   U20, U39), the sheet's theta JB alone (`jb`: U30 6.9 C/W, UG475 Table 5-1; U17 to U19 23.3 C/W, LMR51420 p5; U21 37.4
   C/W, TPS7A49 DGN p6; psi JB is within 0.3 C/W of each) or, where no theta JB is on file, the sheet's theta JA less the
   JEDEC board's plate resistance at the JEDEC still-air condition (`corr`: U8 only). That plate resistance is taken at a
   fixed `H_JEDEC` = 10 W/m^2 K, not at the film coefficient being swept: the package term of every part is independent of
   the cooling (ana-12 audit item 1: it was computed at the swept h, so the FPGA "could not be cooled"; its h_required is now
   143 W/m^2 K). The PA's dissipation subtracts the RF at the level its supply current is specified for (22 dBm, qorvo p2:
   158 mW), not the 24.4 dBm required at the SMA. Cases: typical (all GND fills, h = 10 W/m^2 K) and worst (maximum
   powers, the L2 and L5 planes only), each at 70 C (required) and 85 C (goal), and the worst case at h = 7 and 15. Output:
   Tj and margin per part, the film coefficient `h_required` at which each part meets its limit at 70 C with the junction
   temperature at that cooling (`tj_at_need_c`), the still-air ambient `ta_max`, the PA supply current at which U14
   reaches its 170 C (`pa_current_limit_ma`) and the `anchor`. A junction above the model's range (`MODEL_TJ_MAX_C`, 175 C:
   the PA's 170 C limit is the highest in the table) is reported as "above 175", never as a number (`tj_report`).
   - Anchor. The upstream board ran on the bench (the survey records the hardware history in the xdc log; it does not say
     "open air", taken here from the directive) with a PA enabled for a fraction of the time that the host sets: in
     `control.vhd` /PA_EN is high in the ramp and, in the gap, only when `pa_mode` = 0 (host packet byte 19); the sweep
     delay is also the host's, and neither is on file. Run at a 25 C room, still air, typical powers and copper: with the
     PA on all the time (h = 10) the board averages 97 C, the PA is at 166 C (limit 170) and the FPGA at 104 C (over the
     industrial 100 C of the part fitted); with the PA on half the time the board averages 82 C, the PA 116 C and the FPGA
     88 C. At h = 7 the full-time case crosses ten limits; at h = 15 nothing does. A hand estimate of the film coefficient
     at the board's 72 K rise (free convection on a 0.1 m plate 1.42 (dT/L)^0.25 plus radiation 4 eps sigma T^3) is about
     15 W/m^2 K, so h = 10 is the pessimistic end for a hot board. Believable as a hot board that works (a PA near 116 to
     166 C, an FPGA near 88 to 104 C), not as a
     validation: no temperature of that board was measured, so the absolute numbers are unconfirmed; a thermocouple or
     infrared reading of the PA and FPGA on the upstream board settles it.
   - `./run --native python3 -I analysis/31_power/thermal.py --geom` reads `kicad/fmcw3.kicad_pcb` with pcbnew (read
     only) into `sim/thermal_geom.json`; `./run python3 analysis/31_power/thermal.py [--check] [--show]` writes
     `sim/thermal.json` (about 30 s).
   - The Tj above the model's range are not predictions (radiation and convection rise with the temperature, so the real
     board is cooler than the constant-h model); the verdict "over the limit" holds, and the h that meets the limit is the
     useful number. A part's limit and the page of its theta are in `PARTS`; the FPGA is judged at the industrial 100 C of its MPN
     (the schematic value says commercial, 85 C).
9. **Temperature audit** (`temperature_audit.py`, step 5; findings T1 to T6). One row per fitted BOM line of the 2-RX
   (`parts/final_parts.csv`, `parts/decisions.csv`, the netlist): the rated range with its datasheet id and page (the JLC
   attribute where no sheet is on file, marked `jlc`; `none` where there is neither), the capacitor dielectric class limit and
   change with the rated against the applied voltage, the resistor power against its rating at the local temperature and the
   TCR of the dividers and current-setting resistors, the bead and inductor current rating at temperature, and the verdicts
   (ambient only, typical, worst case, goal ambient). Writes `temperature_audit.csv`, `local_temperature.csv` (every refdes:
   ambient + board rise + hot-part coupling + junction rise at the hot end; the cold end `t_local_min_c` is the ambient
   minimum, 0 C, with no heating (switch-on), and `t_local_typ_min_c` the steady state at 0 C) and, with `--geom`
   (`./run --native python3 -I analysis/31_power/temperature_audit.py --geom`, pcbnew read only),
   `sim/part_positions.json`. The junction of a regulator is the board under it (`bucks.plate_hot`) plus p x theta, since the
   local temperature of a hot part already holds its own rise. Lines outside the range, commercial parts and lines with no
   rating are rows T1 to T6 of `docs/findings.md`.
10. **12 V input** (`input12v.py`, step 6; finding P4). (a) The derated input capacitance of each consumer of the 12 V rail
    (U17 to U19 and U21; the capacitors within 8 mm of it on the board, from `sim/part_positions.json`) against the
    LMR51420's "4.7 uF or higher" (`ti-lmr51420-datasheet` p19) and the TPS7A49's 2.2 uF minimum CIN (p5), at the DC bias of
    11.4 to 12.6 V (the Samsung curve), tolerance and class; the voltage rating against the maximum input and against the
    sheet's "twice the maximum input voltage"; the input ripple of each buck at the derated capacitance (an estimate from
    the charge balance of the input capacitor, not a sheet equation). (b) A hot plug of the adapter: the capacitance behind the
    jack as the DC-bias curve's charge-voltage relation, two nodes (C64 alone before FB11, and the whole input lumped), the
    R = 0 bound from the energy balance (independent of the unknown cable) and an RLC estimate over assumed cable L and R
    (`assumptions` of the output says they are not on file), with the series resistance that holds the peak at 24 V (the
    jack's rating) and 25 V (the capacitors'). (c) What each part on the 12 V net survives: the over-voltage at which it
    reaches its limit (lowest first) and a reversed adapter against each part's minimum. (d) Options for the register
    (series Schottky, series P-FET, TVS, fuse, an electrolytic damper by Middlebrook's rule, more ceramics), each as a
    sizing window with its effect on the checks and on the U21 headroom; the part choice is the user's.
    - `./run python3 analysis/31_power/input12v.py --check` (`--show`). Writes `sim/input12v.json` (about 3 s; no numpy).
    - `./run python3 analysis/31_power/hotplug_circuit.py [--check]` writes the netlist and the LTspice schematic of the hot-plug
      circuit (the adapter V1, the lead Lcable and Rcable, the capacitors C64, C60, C61, C62, C70, C71 as charge tables of the
      vendor curve and C89 constant). `tests/test_hotplug_circuit.py` compares the two files, the model's values and the KiCad
      refdes, and integrates the netlist again. The schematics `sim/hotplug_jack.asc` and `sim/hotplug_input.asc` open in
      LTspice (`./run --sim-gui ltspice analysis/31_power/sim/hotplug_input.asc`).
    - The ring above 25 V uses the DC-bias curve held at its 25 V value (the curve ends at the rated voltage), and the charge
      is its integral: the peaks above 25 V are estimates good to tens of percent; that they exceed 25 V is not sensitive to it.

11. **Rail voltage at every load** (`rail_voltage.py`, ana-12 step 3; findings P14 to P17). One row per (rail, part, supply pins),
    `ROWS` in the script: the rail's output in the four columns of the corner rule (typical, `ambient`, `local_typ`,
    `local_worst`; a buck from `sim/bucks.json` by_case with half its ripple, a linear regulator from `sim/regulators.json`
    `headroom.cases` with the low end the smaller of the set-point minimum and Vin_min less the maximum dropout, the 12 V from
    REQ-06 less the FB11 drop) against the part's recommended operating range and absolute maximum, each with its manifest id and
    PDF page. The rails: 12V, 10V, 1V0, 3V8, 5V6, 5V (U22), 3V0 (U20), ADC 3V0 (U39), 1V8, 3V3A, 3V3D; the parts: every IC on
    each, the inputs of the regulators included (the LD39200's 6.0 V maximum operating input against the 5V6 buck, the
    LP5907's 5.5 V against 3V8, the LMR51420 and TPS7A49 against the 12 V). A part behind a ferrite bead has the bead's drop
    (BLM18PG181SN1D 0.18 ohm maximum, murata p1, times the maximum current of what it feeds, `currents.json`) taken off its
    minimum; FB4 has no sheet (T3) and no correction. `check_expected` reads the netlist: each listed pin is on the rail's supply
    group (the output net and what the beads, chokes and links reach), each bead sits between the rail and its part, and every IC
    of a rail is a row or a stated exemption (J2, P13), so a part added to the board without a row fails the build. The
    crossings are listed in `crossings`, and the register rows P14 (mixer, 5 V), P15 (ADF4158, 3V3A), P16 (VCCAUX, 1V8) and P17
    (TRF37A73, 3V0) hold their numbers (`tests/test_rail_voltage.py` compares them with the table).
    - `./run python3 analysis/31_power/rail_voltage.py --check` (`--show` prints the rails and the rows). Writes
      `sim/rail_voltage.json` and `rail_voltage.csv`; reads `sim/bucks.json`, `sim/regulators.json` and `sim/currents.json`, so it
      runs after the loop (`run.py` runs it last).
    - Not in the table: the regulators' own load and line regulation where the sheet gives only a typical figure, the ripple of the
      LDO outputs, and over-voltage events (the hot plug of the 12 V is `input12v.py`, step 5 of ana-12).

No GUI: these are tables and equations. To see the parts a rail feeds, open `kicad/fmcw3.kicad_sch` in the KiCad
Schematic Editor on the host.

## What if

`--set NAME=VALUE` (repeatable) changes one input for one run, on any evaluation or on `run.py` (the whole chain). The run
writes into `build/whatif/<tag>/` (gitignored, a copy of `sim/` and the CSVs), never into the committed data, and prints the
committed result beside the new one, the changed rows only (`--all` prints every row). A name that no evaluation reads is an
error before anything is written. Names:

| name | changes |
| --- | --- |
| `ambient=85`, `ambient_cold=-10`, `ambient_goal=95` | the hot, cold and goal ambient (limit ids `ambient_hot_c`, `ambient_cold_c`, `ambient_hot_c@goal`) |
| `h=7` | the film coefficient of the plate in W/m2K (the JEDEC condition does not move) |
| `load.U14=+20%` (or `*1.2`, `-10%`) | the typical and maximum current, and the floor, of a consumer row |
| `L5..L7=4.7u` (or `L5,L6=...`) | a netlist value by refdes; the model takes the APS0650 row of that value (no row: it stops) |
| any limit id or target key | `tx_power_dbm=20` and the like |

`./run python3 analysis/31_power/run.py --help` lists them. Three worked examples (outputs trimmed to the rows that matter):

1. Ambient 85 C, thermal only (the powers do not depend on the ambient except through the loop, so `run.py --set ambient=85`
   is the full answer; this is the quick one):

   ```
   ./run python3 analysis/31_power/thermal.py --set ambient=85
   ```

   16 of 88 thermal results change (the ambient-dependent rows: highest ambient in still air, margins to each junction limit).

2. The PA current up 20 % (U14, the QPA9501 floor row):

   ```
   ./run python3 analysis/31_power/run.py --set load.U14=+20%
   ```

   The loop reaches its fixed point after 3 passes. 12 V input, maximum: current at 12 V 1063.3 -> 1134.8 mA; U14
   dissipation 3.2982 -> 3.9895 W; the thermal, audit and rail-voltage tables follow.

3. L5 to L7 at 4.7 uH instead of the fitted 33 uH:

   ```
   ./run python3 analysis/31_power/run.py --set L5..L7=4.7u
   ```

   Output (quoted; columns are the committed value, the what-if value, the change):

   > loop pass 3: ... changed in pass 3: nothing: fixed point<br>
   > loads: peak limit, 60 % of Isat 2.118 -> 6.06 A (+186.1 %)<br>
   > loads: 1V0 inductor ripple, 1.1 MHz 0.031795 -> 0.22324 A pp (+602.1 %)<br>
   > loads: 5V6 inductor ripple, 1.1 MHz 0.10285 -> 0.72211 A pp (+602.1 %)<br>
   > loads: 12 V input, max: power 12.76 -> 12.283 W (-3.7 %)<br>
   > bucks: 5V6 ripple ratio K, max 0.063 -> 0.439 (+596.8 %)<br>
   > bucks: 5V6 K inside 0.2 to 0.6: no -> yes<br>
   > bucks: 5V6 output ripple, worst 1.22 -> 8.55 mV (+600.8 %)<br>
   > thermal: board dissipation, worst 12.602 -> 12.125 W (-3.8 %)

   The smaller inductor has 6 times the ripple and moves the 5V6 buck into the 0.2 to 0.6 ripple-ratio window the datasheet
   asks for; less ripple loss, so the board dissipates 0.48 W less at the worst corner. Its output ripple rises to 8.55 mV.

Other commands of this step: `./run python3 tools/where.py analysis/31_power 12.76` traces a printed number to the key that
holds it, the model line that writes it and the inputs it reads (`--slide N` does the same for a slide; `--build` writes
`build/sources.csv`, which `figures.py` refreshes with the deck). The thermal solve is cached in `build/cache/` (keyed by its
input files and the overrides). The hot-plug circuits run in LTspice with `./run --sim-batch python3 -u
analysis/31_power/hotplug_ltspice.py ltspice analysis/31_power/build/hotplug_ltspice`, and open with `./run --sim-gui ltspice
analysis/31_power/sim/hotplug_input.asc`. `tools/build_report.py` reads `freshness.yaml` and stops (or, with `--allow-stale`,
stamps STALE) when an input's sha256 differs from `freshness.sha256.json` (written by `run.py`) or `run.py --check` fails.

## Inputs and sources

- `kicad/fmcw3.kicad_sch`, read headless (nothing is written under `kicad/`).
- `analysis/targets/limits.yaml` through `tools/limits.py`: the 12 V input range (`supply_min_v`, `supply_max_v`) and
  the TX power (`tx_power_min_dbm`).
- `sim/fw_power_routed.rpt`: copy of FMCW3.runs/impl_1/top_module_power_routed.rpt of the firmware repo
  `davidmhunt/fmcw3-ckflight-fw` (read only).
- Datasheets by manifest id and page, per row in `currents.py`, and for the model `ti-lmr51420-datasheet`,
  `coilank-aps-series-datasheet`, `st-ld39200-datasheet`, `ti-lp5907-datasheet`, `ti-tps7a49-datasheet`,
  `ti-tps3808-datasheet`, `tdk-mpz2012s101a-datasheet`. The figures the models and tests share are defined once in
  `datasheet.py` (name, value, manifest id, PDF page, what the sheet says); the models import them and so do
  `tests/test_power.py` and `tests/test_power_constants.py`. The APS series sheet's manifest id is
  `coilank-aps-series-datasheet` (renamed by ana-12 step 6: the file is the series sheet and holds the APS0650 rows on p6).

## Outputs

- `sim/` (committed): `consumers.json`, `currents.json`, `vccint.json`, `loads.json`, `bucks.json`,
  `regulators.json`, `thermal.json`, `thermal_geom.json`, `input12v.json`, `fw_power_routed.rpt`, `sim/hotplug_jack.cir`, `sim/hotplug_jack.asc`, `sim/hotplug_input.cir`, `sim/hotplug_input.asc`, `sim/hotplug_ltspice.json`; `dcbias_cl21a106.csv` (the DC-bias curve read from the vendor plot).
- `temperature_audit.csv`, `local_temperature.csv`, `figures.py`, `writeup.md`, `deck.yaml` (committed).
- `build/` (generated): `*.png`, the tables, `facts.json`; `reports/31_power.pdf`, `.pptx`, `_ppt.pdf` (built, not committed).
- Findings: `analysis/30_requirements/findings_register.yaml` (P1, P2, P4, P6, P9 answered; P10 to P12, T1 to T6 added by
  ana-01; P14 to P17 (rails outside a load's range) and P18 to P22 (what the analysis cannot show) added by ana-12; the
  numbers of P4, P9 to P12 and T1 restated by ana-12 step 9), rendered to `docs/findings.md`
  (`./run uv run python analysis/30_requirements/render_findings.py`); parameter sheet rows BP-27 and BP-28 of
  `docs/board-parameters.md` (`figures.py` writes the two values it quotes as `bp27_value` and `bp28_value` in
  `build/facts.json`, and `tests/test_power_report.py` compares them).

## Tests

`./run uv run pytest tests/test_power.py -q`:

- The netlist dependency: the refdes, values, nets and part numbers the model depends on, and that the model's own
  check fails when one differs (`test_netlist_has_the_parts_the_model_depends_on`,
  `test_model_expectations_hold_and_fail_when_the_netlist_differs`).
- Each load row has a datasheet page, typical and maximum; the rows are the parts of today's netlist; the QPA9501 is
  unknown with its 22 dBm floor.
- Rail sums and ripple against hand calculations written in the test (`test_5v6_rail_hand_sum`,
  `test_12v_direct_loads_hand_sum`, `test_ripple_hand_worked_5v6_500khz`).
- The bucks (`test_p1_*`, `test_p2_*`, `test_peak_current_*`, `test_output_capacitance_*`, `test_stability_*`,
  `test_option_*`): on-time, foldback voltage, ripple ratio, peak, Irms, derated capacitance and output ripple each
  worked in the test from datasheet figures and the plot, and the netlist dependency of the buck model.
- The regulators (`test_regulator_*`, `test_headroom_*`, `test_dissipation_*`, `test_output_capacitance_*`): output
  corners, headroom, load, dissipation and the derated capacitance each worked in the test from datasheet figures and
  the DC-bias CSV, and the netlist dependency of the regulator model.
- The thermal model (`test_thermal_*`, `test_plate_resistance_*`, `test_ep_path_hand`, `test_corr_path_hand`,
  `test_junction_temperature_*`, `test_the_requirement_is_not_met_*`, `test_pa_current_limit_*`): the plate resistance and
  coupling against a second method (RK4 on the fin equation) written in the test, the board average rise and the part
  powers worked from datasheet figures, the via and JEDEC corrections by hand, Tj re-added from its pieces and re-solved,
  the film coefficient that meets U22's limit solved again, the PA current limit from the linear slope.
- The 12 V input (`test_input_*`, `test_buck_input_ripple_hand`, `test_hot_plug_*`, `test_faults_*`, `test_options_hand`): the
  derated capacitance and the rating worked in the test from the vendor-plot CSV; the ring against the closed form of the
  series RLC step, the R = 0 bound against the energy balance written in the test, and the DC-bias ring against a second
  integrator (voltage and current as states, semi-implicit Euler); the Middlebrook damper and the fault limits by hand.
- Each script's own checks: the `--check` commands above.

`./run uv run pytest tests/test_temperature_audit.py tests/test_power_report.py -q`: every fitted BOM line of the 2-RX has
a row, a part per class hand-checked from its datasheet; the report facts and deck against the models; BP-27 and BP-28
against the model.

## What the analysis cannot show

Each is a row of `docs/findings.md` that names what settles it (ana-12 step 5): P18 buck loop stability with the 33 uH (a
bench load step or Bode measurement; on lay-03's bring-up list), P19 the load step when the PA is enabled (ana-05 simulates the
5V6 and 5 V response), P20 a buck's output over-voltage on a fault, P21 the input capacitors' RMS current against their rating
(a ripple-current rating of the part and a bench measurement), P22 the assumed cable of the hot-plug estimate (the LTspice sweep
above shows the peak runs from 12.6 to 47.7 V over the assumed cables: a measurement of the real adapter lead settles it).

## Known gaps

- The QPA9501 supply current at the required TX power is not on file; the 5V6 rail, the 12 V current and the U22 load
  are lower bounds until it is (vendor data or a bench measurement). Raised as a finding at the end of ana-01.
- Typical and maximum are nominal-voltage figures with the datasheet maximum where one exists; the worst case over
  the 12 V range, the temperature and component tolerance is done per check in the later steps.
- Buck checks: tON_MIN has a typical value only (70 ns, no min or max in the sheet); Isat is a typical value with no
  tolerance and no temperature curve; the inductance against current and temperature is not on file (only the -40 %
  point at Isat); only the 10 uF 0805 capacitors have a DC-bias curve, so the capacitance minimum of the 1V0 rail
  (about 15 uF of 180 uF fitted) is a bound; the part temperatures are the ambient until step 5; loop stability is
  not demonstrated (no loop model for the Y variant, the XF model is encrypted).
- Regulator checks: the LD39200, LP5907 and TPS7A49 sheets give a maximum dropout at one rated current only, so that figure
  is used at every load (a bound for a light load; the typical curves of the TPS7A49 and LD39200 are read from plots, about 5 mV,
  and only the 125 C point is used); the ranges `LOAD_RANGES` holds for the dropout case are the same sheet figures as the rows of `rail_voltage.py` (a test compares them; ana-12 step 6 makes them one list); the LD39200 stability area (Figure 20) is read from the plot (about
  10 % reading error) and its 22 uF right edge is the plot's edge, not a stated maximum; the TPS7A49 has no maximum
  ground current at 100 mA (the typical is used); only the 10 uF 0805 part has a DC-bias curve, so U39's 1 uF and 100 nF
  capacitors are not counted in the capacitance that can be shown; the junction temperature is a bound from the sheet's
  RthJA until step 4.
- Thermal: still air with no enclosure or airflow (the requirement states neither); h = 10 W/m^2 K is the central value and
  h = 7 to 15 the spread (the board's own rise scales as 1/h, 115 C at the worst case); the plate is a circle of the board's
  area with every part's coupling taken from the centre (the board's real shape and the parts' off-centre positions are in
  the stated uncertainty); the heat leaves only through the copper and the two faces (no heat sink, connectors or cables);
  the QPA9501 current at the required power is the 22 dBm floor, so the PA, U22 and the 5V6 buck are lower bounds; the
  maximum column has every consumer at its maximum at once; theta JA values of the `corr` parts are taken as JEDEC
  four-layer figures (the LTC2292 and LD39200 sheets do not name the board); the vias reach L2 only (L5 and the outer
  layers are not counted in the path, so the `ep` parts are conservative).
- 12 V input: the adapter's cable inductance and resistance are not on file (assumed ranges, stated in the output); the
  hot-plug peak uses the small-signal DC-bias curve for the charge and holds it flat above 25 V; the bead FB11 is ignored in the
  lumped node (the two nodes bracket it); which capacitor serves which converter is read from the board positions (8 mm), the
  netlist does not say; only the 10 uF part has a curve, so C89 (1 uF 50 V, at U21) counts nothing in the minimum that can be shown;
  the survivable reverse current of the ICs is in no sheet.
- The buck efficiency is read from graphs for 3.3 V and 5 V outputs; 3.8 V, 5.6 V and 1 V are estimates.
- The FPGA core current rests on a Vivado report made without an activity file (confidence Low); the worst case is a
  stated bound (K_TOGGLE = 4), not a datasheet number.
- `bound` rows have no datasheet number (each states its reason in `currents.py`).
- The ferrite bead and the rows of parts with no maximum in their datasheet (U10, U6, U8 OVDD, Y2) use the nearest
  datasheet figure or a computed bound, stated in each row's note.
