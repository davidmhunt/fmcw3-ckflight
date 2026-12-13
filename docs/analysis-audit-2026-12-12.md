# Audit of analyses 31 to 35, 2026-12-12

Record of the audit the user asked for on 2026-12-12: why the numbers move between reviews, whether
every core circuit was simulated, whether each analysis looks at the whole board first, and whether a
person can review the work. Six independent read-only audits ran against one rubric. Their full
reports are kept untracked in `reports/temp/audit_2026-12-12/` (`31_power.md`, `32_sequencing.md`,
`33_rf_chain.md`, `34_if_adc.md`, `35_supply_noise.md`, `organization.md`, `SUMMARY.md`). The rules
that follow from it are in `docs/goals/analysis.md` ("Survey first, then deep dives") and
`docs/analysis-review-checklist.md` section 0.

## What the audit found

1. **Why the numbers moved.** The typical numbers did not move and were reproduced by hand in all
   five analyses. The worst cases moved because they were stacked from separate offsets in code with
   no single corner table; the corner search maximised an intermediate quantity, not the effect
   judged; "by hand" tests called the model's own functions; and placeholder inputs carrying most of
   the spread were in no corner table.
2. **Simulation coverage.** Only the 12 V hot plug (31), the power tree transient (32), the coupler
   and passives (33), the small-signal IF chain (34) and the passive supply filters (35) were
   simulated. Every converter, regulator and active RF part was judged from datasheet numbers.
3. **Whole board first.** No analysis opened with a coverage table from the netlist; each went to its
   named paths. Parts and interfaces never examined are listed in the per-analysis reports.
4. **Reviewability.** Decks carry a methods group per evaluation and every circuit has a netlist and
   schematic pair with an agreement test. Against that: 31 and 32 did not rebuild at HEAD, 19 of 22
   LTspice schematics have no wires, there was no index of current and superseded analyses, and
   `tools/where.py` guesses.

## Results that may be wrong (highest first)

| # | Analysis | What | Possible error |
|---|---|---|---|
| 1 | 31 | Regulators U22 to U25 "Meets" on output capacitance; the stability plot excludes ceramic ESR | status should read "Not shown" |
| 2 | 31 | Bucks at 33 uH, 4 to 10 times the validated range, no loop model | stability unshown |
| 3 | 31 | Board rise 72 C on a fixed film coefficient of 10 W/m2K | rise may halve; 32 and 34 depend on it |
| 4 | 34 | Chirp-start leakage step passes the high-pass | isolation needed may be about 14 dB higher |
| 5 | 34 | Overdrive check used 3V3A for U8, which is on 3V0 | limit 0.3 V lower |
| 6 | 33 | TX typical 0.5 to 1.0 dB below the graph and S-parameter file | 24.4 dBm overstated |
| 7 | 33 | LO level with an open TX port through Z1's 5 dB directivity | +4 / -6 dB, not evaluated |
| 8 | 31 | 12 V ripple 217 mV and hot-plug 42 V are single-capacitor figures | about 43 mV and 31 V on the whole node |
| 9 | 32 | Finding P26 exists only at 145 to 155 C divider temperatures | ambient margin +17.8 mV |
| 10 | 35 | Gain-block and LNA supply modulation not evaluated | about 6 dB above the floor (estimate) |
| 11 | 31 | U25 headroom gap (-7 mV) missing from the summary and deck | reporting |

## How the fixes are made

For each analysis, in the order 31, 33, 32, 34, 35 (the user, 2026-12-12): the survey is done
completely first (`coverage.yaml`, every core circuit simulated or modelled behaviourally); what it
flags is then reconciled with the original findings and the audit above; what is left is fixed; an
independent reviewer checks the result against the rules. Commits carry `Directive: <id>-audit`.
ana-06 to ana-08 are paused until this is done.

## Record of fixes

**31_power.** The survey (`analysis/31_power/coverage.yaml`, `survey: normal`) covers the power sheet, every supply rail net on
every sheet with its bead branches, and every part with a pin on one: 225 parts and 53 nets in 77 rows, none missing (16 items
excluded with a stated reason). Rows by method: simulated 7, behavioural 17, calculated 47, datasheet 1, not evaluated 5. By
status: Gap 28, Marginal 13, Meets 23, Information 8, Not checked yet 5; 46 rows are flagged. New survey models (24 LTspice
circuits, each a netlist and a wired schematic that LTspice reads back as the same circuit):
- a behavioural buck loop (averaged peak-current-mode model fitted to the sheet's Figure 9-6, checked first on the sheet's own
  designs; LTspice agrees with its analytic loop gain to under 0.04 deg) and its deep dive `buck_loop.py` (both loop models,
  typical and worst, what moves the margin, the inductor and feed-forward options evaluated and not applied);
- the linear regulators with their output networks (the LD39200 loop fitted to Figure 20, the LP5907 and TPS7A4901 loops, load
  steps), the fixed maximum dropout of the record for headroom;
- the whole 12 V node: the three bucks and all six input capacitors switching on one node, with trace inductance;
- the hot plug with the whole input network (FB11 as TDK's model, nine assumed cables);
- the still-air film coefficient computed for the board at its own rise (plate correlations plus radiation) in place of the
  fixed 10 W/m2K, and a bounded derating rule for capacitors with no DC-bias curve.

The survey flags the following; one new finding records it (P36) and P18, P9, T1, P10, P4, P22, P31 and P21 are restated with
the audit's numbers:
- the bucks at 33 uH: phase margin 22 to 25 deg typical against 45, and U17's on-time (P18, P1);
- the LD39200 regulators U22 to U25 at the edge of the datasheet's stable area with ceramics, two of them outside the plot's
  capacitance range (P36);
- the hot plug: 39.2 V at C64 against the 24 V jack and the 25 V capacitors, 48 A through FB11 (P22, P4, P31);
- headroom of U22, U24 and U25 (P10), and four rails outside a load's range (P14 to P17);
- the PA and FPGA junctions over their limits in open air (T1);
- five items not evaluated (C95, the supervisors' enable network, the RF bias feeds, the mixer bias resistors, J2).

What remains for the user:
- which buck fix, if any (the inductor or feed-forward options are evaluated, not applied), or a bench Bode or load step (P18);
- the LD39200 model (ST's model, an FAE statement of the ceramic range, or a bench load step; P36);
- housing and airflow: the thermal headline depends on the film coefficient (`--set h=N` runs it);
- adapter lead and trace inductance data, which set the hot-plug peak and the 12 V node ripple (P22, P21).

**33_rf_chain.** The survey (`analysis/33_rf_chain/coverage.yaml`, `survey: strict`) covers the tx, rx1, rx2 and mixer
sheets and their RF, LO, bias and supply nets: 113 parts and 71 nets in 36 rows, none missing, with 28 PLL-loop items left to
ana-06. Rows by method: simulated 22, behavioural 4, calculated 5, datasheet 3, not evaluated 2. New survey models:
- `survey_cascade.py`: the full-chain S-parameter network, now the model of record, judged over REQ-01 (5.6 to 5.9 GHz)
  with 5.4 to 6.0 GHz shown beside it;
- `bias_dc.py`: every bias network in LTspice, agreeing with the hand solution;
- `coupler_lines.py`: Z1 by a second method.

openEMS was rerun with 35 um copper: Z1 couples 18.1 dB, 2.8 dB stronger than the zero-thickness run (the second method gives
18.6 dB). The run with the pour as drawn showed a resonance from pour pieces cut at the domain wall and was not taken. The
survey flags the following; seven new findings record them (R18 to R24) and R16, R6, R5, R10 and R14 are amended:
- the LO depends on the TX-port load, falling to -11.4 dBm with the SMA open;
- the LNA enable pin is 0.14 V inside its minimum;
- the PA's compression at the 4.05 V supply dip;
- the PA detector's range;
- the balanced legs;
- five RF parts have no S-parameter file.

`tools/coverage.py` now flags a reference row only on its wrong side.

What remains for the user:
- the five vendor files (R24);
- the placeholders in `data/corners.yaml`;
- how the TX requirement is met (R16), since the typical of record is now short of it;
- the bench readings named in R18 to R22.

**32_sequencing.** The survey (`analysis/32_sequencing/coverage.yaml`, `survey: normal`, as 31: the deck is written by
`figures.py`, there is no `review.yaml`) covers the power sheet, every supply rail with its bead branches, every part with a
pin on a rail and every signal net of an integrated part, at power-up, power-down and 12 V removal: 187 parts and 366 nets in
53 rows, none missing; 187 items excluded, each group with the reason nothing happens to it that a limit covers (reviewed:
102 unused FPGA pins and the other no-connects, parts not fitted, ground, the nets of parts with no supply pin, the
AC-coupled RF paths with a hand bound of 0.15 mV for a rail's ramp through the series capacitor). Rows by method: simulated
25, behavioural 12, calculated 11, datasheet 3, not evaluated 2 (the labels follow what produced the number: the behavioural
buck and LD39200 sources, the VCCO absolute maximum). By status: Gap 18, Marginal 3, Meets 25, Information 5, Not checked yet
2. Every rail has a verdict row (5V, 5VF, 3V0, 10V and 3V3A were simulated and never judged
before). The numbers are `survey.py` on the tree model over 62 cases (typical, eight power corners at 0 to 70 C ambient and
at the local temperature typical and worst, U39 both ways, a wall-switched adapter, and the U21 body-diode variant), with
every pair of rails the netlist joins judged at power-up and at removal. One start-up model per part, across 31 and 32 (the
audit review fix of 2026-12-13 added C309, U21's feed-forward capacitor, with R306 and R307 from the netlist to 32's tree and
`sim/tps_u21.cir`: the tree's 10V now ramps 10 % to 90 % in 8.44 ms typical against 8.37 ms for 31's U21 model and 8.4 ms by
hand; before, without C309, 7.36 ms; `test_one_u21_start_up_model_across_31_and_32` passes):
- the bucks' typical soft start is the sheet's typical 4.0 ms (the tree used the minimum, 3.2 ms); it reproduces Figure
  9-4 (3.20 against 3.36 +- 0.24 ms, 10 % to 90 %);
- U21's reference is an exponential fitted to Figure 20 (tau 3.35 ms at 10 nF, 17 mV rms over the digitised points;
  fitted, not validated), in place of equation 1's linear 14 ms (11.2 ms). Figure 20 is drawn with FB on OUT, no divider and
  no feed-forward capacitor, so it is compared with the model at those conditions (7.35 against 7.25 ms); the board's 10V,
  with C309, is compared with 31's model;
- the sheet's TPS7A49 OUT-to-IN +0.3 V (p5) with no stated reverse current or body diode (p12) is a variant of the model
  (an assumed body diode), beside the model of record with none;
- the ADF4158 MUXOUT power-on state is a placeholder of the corner table (no register default on the sheet), judged high.

2026-12-13, evidence-card audit of 32 (A1 to A7): the order table is now the 2-RX one from the survey runs
(`sim/survey.json#orders`; the 1-RX `sequence.csv` and `fixes.csv` are no longer read by any card or listed as data); U51:
the hand value 1.7432 V is the number of record, and the tree's 1.7318 V at 150 ms is a truncated transient (asymptote
1.7411 V, 2.1 mV below hand: the model's reference scale and loop error); U50: release limit 0.8653 -> 0.8739 V
(VIT x 1.015 x VHYS max 1.025, computed in `timing.py`), lowest 1V0 1.000 -> 0.9777 V (analysis 31's lowest U17 set point at the
local typical temperature), margin 0.135 -> 0.104 V, still Meets; usb_parts: 2.33 V (an LTC2292 figure) -> 1.12 mA of USB
back-power, still Information; every corner text comes from the worst case's tag; the case sets are labelled in each
fact's source; `sim/survey_traces.json` stores the worst and typical traces of 33 waveform keys with their measured values.
Status counts unchanged (Gap 18, Marginal 3, Meets 25, Information 5, Not checked yet 2).

31 should adopt the same two start-up models (README "Reads from other analyses"). The survey flags the following; five new
findings record them (P37 to P41) and P3 and P26 are restated with ambient, local typical and local worst side by side:
- the ADF4158's logic inputs and REFIN 1.06 V over AVDD at removal (P37), its VP 0.64 V below AVDD with a wall-switched
  adapter (P38), PA_EN 1.42 V over the PA supply (P41);
- U21's output 6.58 V above its input at removal; with a body diode 113 mA into 12 V (P39, options with a reverse diode);
- MUXOUT into the FPGA up to 3.51 V over VCCO before configuration, if it starts high (P40);
- the 1V8 ramp, 59.2 ms at the local typical temperature (57.3 at the ambient, 43.2 typical; 60.8 only above the dividers'
  rating, not a headline: P3), the U51 margin +5.8 mV at the rated temperature (Marginal; -3.5 mV only above it: P26);
- the CP-over-10V window at power-up is gone with the Figure 20 fit (10V is now up before 5V).

The bottom line is grouped by root cause (ramp times, cross-rail interfaces at removal, regulator pins, ADC pins, other).
The headline tests compute their numbers from netlist values and datasheet constants (the 1V8 ramp, the 10V-over-12V
difference by an RC discharge, the U51 release margin, the 3V3D ramp from Figure 23, U21 against Figure 20, the buck
against Figure 9-4); three assertions that pinned a conclusion were removed. Not in this pass: the `.asc` files keep net
labels until the shared drawing helper in `tools/` exists.

What remains for the user:
- P37, P38, P41: series resistors, a supply order, a vendor question, or accept;
- P39: a reverse diode, a bleed on 10V, a question to TI, or accept;
- P40: a bench reading of MUXOUT at the first power-up;
- whether u10_vtune (steady 10V up to 10.51 V against VTUNE's 11 V, Marginal, a deep dive and not a finding) belongs to
  analysis 31's rail-voltage rows.

**34_if_adc.** The survey (`analysis/34_if_adc/coverage.yaml`, `survey: strict`) covers the IF amplifier and converter sheets
with their supplies, reference, clock, control, data and overflow nets to the FPGA pins and the converter's own strap and input
nets: 89 parts and 45 nets in 23 rows, none excluded, none missing. Rows by method: simulated 7, calculated 15, datasheet 1. By
status: Gap 9, Marginal 2, Meets 8, Information 4; 11 rows are flagged, each naming its finding (I6, I9, I11, I12, I13, N4, N5,
T2) or its deep dive (response, headroom). The RF inputs now come from analysis 33's survey cascade of record through one
module (`rf_inputs.py`), which moved every headline (table). New models:
- `large_signal.py` (LTspice, the vendor LT6232 model; three committed circuits, each a netlist and a wired schematic LTspice
  reads back): overdrive at +18 and +32 dBFS on the real 3V0 rail, the TX-leakage restart at each ramp of the as-built chirp,
  the lowest-gain corner's noise, and both channels with every part drawn inside its tolerance;
- `restart_options.py` (the nodal model's periodic response to the chirp, within 0.1 % of LTspice on the restart peak): the
  isolation needed, the firmware discard count and its cost, the PA on through the gap, smaller DC blocks (none applied;
  `docs/firmware-requirements.md` section 2a);
- `survey.py`: rails, U39's dropout, straps, logic levels, U45's input range, grades at the local temperature, pads, the FIR's
  word (`fir_compiler_0.xci`: the output keeps the top 16 of 32 accumulator bits), and each headline split into this analysis's
  own worst case alone and the RF chain's worst case alone; one corner table, `data/corners.yaml`, tested against the code.
Each headline's test computes it from netlist values and sheet constants (`tests/test_if_adc_survey.py`: headroom by the radar
equation, the restart step by a first-order high-pass, noise figure by Friis, the pin overdrive from the rails, the FIR word from
the core settings). Register: I9, I10, I11 and I3 restated; I12 (analog inputs 0.23 V over VDD + 0.3 V under overdrive), I13
(OVDD margin 6.5 %), I14 (the FIR's output rounding raises the as-built floor 4.2 dB typical) and T7 (U8 119 / 154 C against
85 C, U39 123 / 164 C) added; BP-09, BP-10, BP-12 to BP-15, BP-24 and BP-25 restated. The FIR's output rounding is in the
as-built floors and ranges (noise.py, range_model.py). U45's loop phase margin is simulated in LTspice with the vendor model
(`loop_gain.py`, 85.2 deg typical, 83.8 worst; row u45_loop) and one temperature per case moves the worst headroom by 0.04 dB
(`survey.py` one_temperature).

What remains for the user:
- the TX-to-RX isolation (the step needs 72.5 dB against 58.5 dB for the steady tone) or a firmware discard count (73 to 110 of
  200 samples at that isolation);
- whether a channel phase-match requirement exists (6.2 deg largest of 30 draws at 2 MHz; bound 15.2 deg);
- U45's grade and supply rail (T2, I12), cooling for U8 and U39 (T7), the FIR output width (I14).

**35_supply_noise.** The survey (`analysis/35_supply_noise/coverage.yaml`, `survey: strict`) covers every part with a pin
on a supply rail or a bead-filtered branch of one: 209 parts and 27 nets in 31 rows, five DNP parts excluded (the first text said three), none missing.
Rows by method: simulated 4, behavioural 1, calculated 23, not evaluated 3. By status: Gap 2, Above reference floor 2,
Marginal 2, Not checked yet 3, At reference floor 3, Below reference floor 5, Meets 2, Information 12. Twelve rows are
flagged; each has a deep dive (stage 2, `deep_dives.py`, `tune_board.py`) with a second method, its uncertainty and options
not applied. A rerun on the current data of 31, 33 and 34 moved no model output. The leakage level and delay are now read
from analysis 34's corner table. What the deep dives found:
- tune line (P33): the 12.8 dB gap between the two stage-1 figures is the 12 V trace inductance. In analysis 31's circuit
  the ladder resonates at about 0.68 MHz and the switching tones sit on its skirt (105 mV p-p at U21, mostly the 46.5 mV
  fundamental; an independent nodal solve agrees within 1.4 dB). The PLL loop, rebuilt from the netlist and the firmware's
  charge-pump code, amplifies by +5.0 dB at the 1.1 MHz fundamental (7.5 dB at most) and +1.2 dB at the 2.2 MHz harmonic
  (crossover 701 kHz, 35 deg). Fix of the audit's check: the worst case now searches the converters' load (typical and
  maximum, from analysis 31's rail table) and the trace inductance is swept from 0.10 to 0.90 nH/mm. The headline at the
  assumed 0.7 nH/mm is -38.0 dBm, 91 dB above the floor, at the 40 dB placeholder isolation (-28.0 dBm at 30 dB); the sweep
  runs -38.7 to -28.0 dBm, above the floor in every case; typical -96.0. Uncertainty +-5.4 dB without the trace
  inductance, -5.5 / +11.4 dB with it. The inductance must come from the layout review or a bench reading of the ripple at
  U21's input before the number is firm. The firmware programs the PLL with cycle-slip reduction, charge-pump code 14 and a
  40 MHz phase detector (the sheet's maximum is 32 MHz and asks the minimum charge-pump current): the loop numbers are
  conditional, to be confirmed in ana-06;
- IF amplifier (P34): the datasheet curve is the record (-128.9 dBm worst, at the floor). The vendor model has no element
  fitted to supply rejection; its 14.4 dB difference at 1.1 MHz is the uncertainty;
- ADC supply (P34): 10.2 dB of its level rests on U39's curve held beyond its last reading;
- gain blocks (new, P42): AM at the floor, 0.53 dB/V against the curve's 0.56;
- PA keying (P35): the LTspice FFT equals the model; analysis 31's buck loop could add up to 13.6 dB (first estimate);
- DC rows (P16, P26, I13): set point, ripple (25 uV) and a load-step bound (8.6 to 9 mV) split.

What remains for the user:
- the tune line: an RC on U7's 10 V pin (58 dB) or a damping capacitor at U21 (5.3 dB), or measure first;
- the 12 V trace inductance (layout review, or a bench reading of the ripple at U21's input pin);
- the PA keying with the ramp, the U23 set point (P16), and the 40 dB isolation every leakage spur rests on.

| Analysis | What changed | Old value | New value | Cause | Commit |
|---|---|---|---|---|---|
| 31_power | Buck phase margin, U17 / U18 / U19, typical (deg) | not shown (P18: "cannot be shown", no loop model) | 21.7 / 22.9 / 24.9 (Ridley's simplified model 34.4 / 34.7 / 39.8: the stated uncertainty, 12 to 15 deg); crossover 13 to 17 kHz; rule 45 | new behavioural model: averaged peak-current-mode model fitted to Figure 9-6, checked on the sheet's own designs first (44.8, 61.6, 56.9 deg); LTspice agrees to under 0.04 deg | 2332f20, 01675d4 |
| 31_power | U17 worst phase margin (deg) | -38 (U18 2, U19 -0) | -7.9 (U18 1.5, U19 -0.2); Ridley 22.1 / 22.5 / 24.7 | capacitor rule: the survey counted only the two parts with a DC-bias curve (14.9 uF of 178 uF typical on 1V0); the bounded rule (twice the curve's loss at the same fraction of the rating, at most 80 %) counts all (82.5 uF) | 171f1d6 |
| 31_power | 12 V input ripple (mV p-p) | 38 typical / 57 worst at U17's one local capacitor (U18 144 / 217, U19 134 / 207) | 25 on the node with all six capacitors and the three bucks in phase, typical capacitance; 44 to 105 with 0.7 nH/mm of trace (U19 81, U21 105); 0.6 at the jack behind FB11 | the old figure took one local capacitor per converter; the node holds every capacitor (hand charge balance 24.9); trace inductance is a placeholder that raises the far end | 2332f20, bdd61a6 |
| 31_power | Hot-plug peak, central cable 1 uH, 0.1 ohm (V) | 42.4 at the jack with C64 alone (13 to 48 over the cables) | 39.2 at C64 and 32.6 on the rail; worst cable 47.2 V; 47.7 A / 73.9 A through FB11 (central / worst) | FB11 (TDK model) and the other input capacitors now in the circuit; verdict unchanged (24 V jack, 25 V capacitors); the plug-in current against FB11's 4 A DC rating (no pulse rating) is P31 | 2332f20, bdd61a6 |
| 31_power | LD39200 output capacitors U22 to U25 (status; phase margin, deg) | Meets (1 to 22 uF plot, ESR conflict unresolved) | Gap: -4 / 1 / 0 / 2 to 4 against 45; U23 and U25 outside the plot's range (P36) | loop fitted to Figure 20's lower ESR edge (assumed test condition 3.3 V, 470 nF CBYP, 100 mA): the board's ceramics sit at the edge of ST's stable area; only as good as that fit | 2332f20, 4f5c6de, a2cd1b0 |
| 31_power | U21 headroom, worst board (mV) | +9 | +34 | divider temperatures from the new local temperatures (film coefficient computed, not fixed 10); the dropout stays the sheet's fixed maximum (the survey's first Ron-scaled figures, +600 for U21, +65 for U24, +176 for U25, -144 for U22, were withdrawn) | 171f1d6 |
| 31_power | U24 headroom, worst board (mV) | -179 | -176 (U22 -274 and U25 -7 unchanged) | same | 171f1d6 |
| 31_power | Board average rise, typical / worst, at 70 C (C) | 72.3 / 127.2 at a fixed h = 10 W/m2K | 45.5 / 71.7 at h = 15.9 / 17.75 (hand plate correlation plus radiation agrees to 0.1 %) | film coefficient computed for open still air at the board's own rise, the worse orientation, emissivity 0.9 assumed; the 7 and 15 W/m2K runs and the old 10 kept as sensitivity | 171f1d6 |
| 31_power | Typical board rise printed in the thermal method slide (C) | 72 (P / (2 h A) at h = 10, used for both cases) | 45 (at h typical 15.9) | `methods.py` took the worst-case film coefficient (17.75) for the typical board, which would have printed 41 C against the model's 45.5; it reads the typical coefficient | 171f1d6 |
| 31_power | Junction temperature typical / worst at 70 C: PA U14 (C; limit 170) | 210.7 / 339.9 | 183.6 / 281.1 | the lower board rise; still over its limit | 171f1d6 |
| 31_power | Junction temperature typical / worst at 70 C: FPGA U30 (C; limit 100) | 148.8 / 234.2 | 121.8 / 176.9 | the lower board rise; still over its limit | 171f1d6 |
| 31_power | Hot parts over their junction limit at 70 C, typical / worst (of 13) | 11 / 13 | 3 (U14, U20, U30) / 13 | the lower board rise: the bucks and the other LDOs are inside in the typical case | 171f1d6 |
| 31_power | PA supply current at its 170 C junction limit (mA; floor 650) | 69 | 223 | the lower board rise | 171f1d6 |
| 31_power | P15, 3V3A at the worst-case board (V; over the ADF4158's 3.3 V) | 3.140 to 3.538; 238 mV over (LT6232 margin 140 mV) | 3.142 to 3.535; 235 mV over (142 mV); P14 local-typical 4.729 to 5.285 V; P15 options 2.972 to 3.341 and 3.242 to 3.426 V | register text not rerun on the new local temperatures (review B1) | d982bd0 |
| 31_power | P4 derated 12 V rail capacitance, worst (uF); P1 U18 / U19 worst on-time (ns); P11 U21 minimum (uF) | 7.3; 228 / 333; 1.46 | 7.4; 229 / 336; 1.48 (U39 1.37 uF under the assumed no-curve rule) | register text against the data (review B1) | d982bd0 |
| 31_power | LD39200 output capacitors U22 to U25 (rows caps_5v .. caps_3v3d, checks.csv) | Gap: -4 / 1 / 0 / 2 deg against 45 | Not checked yet (not shown): the fit scores ST's own 10 uF / 5 mohm case at 0.7 deg, so it cannot decide; P36 restated | review S1 | b448589 and the analysis commit |
| 31_power | LD39200 load steps (rows u22_adj, u23_adj, u24_adj; deck "ring" figures) | Information: 511 / 62 / 23 mV (U25 340 mV) | Not checked yet; the numbers are dropped from the headlines | the same fit (review S1) | analysis commit |
| 31_power | Buck loop phase margin (u17/u18/u19_loop, checks.csv, bottom line) | Gap against the 45 deg rule | Below reference minimum (45 deg is design guidance, not a limit; P18 says what is at risk) | review S2 | analysis commit |
| 31_power | Ripple ratio (checks.csv, 3 rows) and 12 V input capacitance (7.4 against 16.3 uF; item slide) | Gap | Below reference minimum (the sheets' recommendations) | review S2 | analysis commit |
| 31_power | caps_3v0 (U20) / caps_adc_3v0 (U39) / caps_10v (U21) | Meets (87 deg) / Meets (70 deg) / Marginal (46.5 deg) | Marginal (9.68 of 10 uF) / Marginal (1.37 uF against 0.7, the minimum on the assumed no-curve rule; checks.csv U39 was Meets) / Gap (1.48 of 2.2 uF): the worse of window and loop | review S4 | analysis commit |
| 31_power | caps_3v8 / caps_5v6 (dip against the headroom) | Gap against "at most -176.3 / -274.0 mV" | Information pointing to P10 (the worst headroom is already negative; at the typical headroom the dip leaves 103 / 204 mV) | review S4 | analysis commit |
| 31_power | caps_1v0 worst (mV) | 3371 (-46343 %) | unstable (oscillates): no amplitude printed; Gap on the typical 33.9 mV against 7.3 | review S4 | analysis commit |
| 31_power | Jack ripple row `jack_node`, corner text (typical 0.57 mV, worst 0.72 mV) | "clocks in phase, trace inductance" | "clocks a third of a period apart, trace inductance"; the numbers did not move | the data had the largest ripple at the jack in case 3 of `sv_board_12v` (0.718 mV, converters a third of a period apart, 0.7 nH/mm), against 0.571 mV for case 1 (one node, in phase) and 0.396 mV for case 2 (trace, in phase); the survey takes the largest of the three, so the search was right and only the label was wrong. The three cases are the only ones run: staggered clocks without trace inductance are not a case (open, the converters are free-running) | analysis commit |
| 31_power | Load-step rows caps_3v8 / caps_5v6, worst dip (mV) | 237.2 / 260.8, shown as the worst dip | no worst dip: the worst corner does not settle (the swing in the last quarter of the 1 ms hold against the first quarter's: 0.39 for 3V8, 1.10 for 5V6; settled is under 0.1); the typical dip stays 164.4 / 90.6 mV; the worst corner that settles (a third step per buck, the weakest one-at-a-time loop corner) gives 179.6 / 100.1 mV | the 1V0 row alone was treated as unsettled (phase margin below 0); 5V6 oscillates (-0.2 deg margin, 0.30 V swing before the step) and 3V8 rings with a time constant near 1 ms (1.5 deg margin: the model's decay agrees with exp(-zeta wn 0.75 ms) within 15 %), so the 237 and 261 mV were the first swing of an unsettled run. Status unchanged (Information: no limit is left to judge against, P10) | analysis commit |
| 31_power | Load-step row caps_5v6 / caps_3v8, "the dip leaves at the typical headroom" (mV) | 204 / 103 | 365 / 161 (U22 / U24 typical headroom 465 / 340 mV less the worst settled dip) | follows the dip above: the worst settled corner replaces the unsettled one | analysis commit |
| 31_power | Load-step row caps_1v0 | worst "unstable (oscillates)", decided by phase margin below 0 | worst "does not settle", decided by the same settling test as the other two (ratio 0.89, and a 3.3 V swing before the step); worst settled dip 37.2 mV; Gap on the typical 33.9 mV unchanged | one test for the three rails; the number shown beside it is the settled corner's | analysis commit |
| 31_power | sim/sv_buck_u17_step, u18, u19 (.cir, .asc) | 2 corners (typical, worst loop) | 3 (adds the weakest one-at-a-time loop corner) | so each rail has a settled worst corner to quote; the first two steps are unchanged (LTspice rerun, same values) | analysis commit |
| 35_supply_noise | P35 buck-loop scaling reads the first two steps of `sv_buck_u19_step` | all steps | the first two (typical, worst loop corner) | keeps its numbers with the third step added; it still scales by the worst corner's 5V6 amplitude, an unsettled run (open for the 35 audit: use the settled corner or the lag alone) | ana-05-audit commit |
| 31_power | U17 on-time item slide | Marginal | Gap (62 ns against the typical-only 70 ns), as the survey row and checks.csv | review S5 | analysis commit |
| 31_power | Junctions above the model's 175 C (checks.csv U14 typ / worst, U22 and U30 worst) | 184 / 281, 178, 177 C | "above 175 C"; sim/survey.json carries all 13 junctions (clamped, flagged, with the cooling needed); coverage keeps tj_u14 only (see the review report) | review S4, S5 | analysis commit |
| 31_power | u17/u18/u19_feedback method | simulated | behavioural (the switching circuit with the behavioural LMR51420) | review S4 | analysis commit |
| 31_power | Junction rows of the survey (coverage.yaml) | 1 (tj_u14) | 13: tj_u17 .. tj_u8 added (each names its part under `also:`, a second aspect not counted for the one-row rule), all Gap and flagged at the worst case (P9); U20 128 against 125 C and U30 122 against 100 C over already at the typical case; survey 89 rows, Gap 32, 61 flagged (was 77, 20, 49) | review: the survey showed one of 13 hot parts' junctions | 4bfe4f0, 058bcd1 |
| 33_rf_chain | TX power at the SMA, typical (dBm) | 24.4 | 23.6 | typical of record on the PA's S-parameter file (30.94 dB; table 32 dB, 24.7 dBm, is the one-sided uncertainty); network cascade with mismatch, Z1 with copper | d807ca5 |
| 33_rf_chain | TX power, worst at 70 C ambient / 85 C local (dBm) | 8.3 / 7.6 | 7.8 / 7.0 | every reflection at its worst phase in the network instead of the splitter bound; band 5.6 to 5.9 GHz; resistor and DC-block inductance | d807ca5 |
| 33_rf_chain | LO at the mixer, typical (dBm) | -3.9 | -3.3 | Z1 18.1 dB with 35 um copper (+2.8 dB), PA on its S-parameter file (-1.06 dB), balun legs, routes and mismatch | d807ca5 |
| 33_rf_chain | LO at the mixer, worst at 70 C / 85 C (dBm) | -21.1 / -21.8 | -22.6 / -23.3 | mixer LO-port return loss at 10 dB (assumed), every phase, Z1 at its weak end | d807ca5 |
| 33_rf_chain | LO at the mixer, high (linear, dBm) | 10.9 | 12.1 | Z1 at its strong end with copper; PA still past its 1 dB point (3.5 to 7.0 dBm at it) | d807ca5 |
| 33_rf_chain | PLL input, typical / worst (dBm) | -4.2 / -10.1 | -3.3 / -8.9 | the TX arm's reflection returning through the star, solved in the network instead of bounded | d807ca5 |
| 33_rf_chain | Receive gain to the mixer pins, typical / worst (dB) | 22.8 / 19.6 | 23.1 / 17.2 | LNA return loss at its bound at the worst phase against the gain block, balun, band | d807ca5 |
| 33_rf_chain | Receive gain to the mixer output, typical (dB) | 20.5 | 20.8 | the network's front end with rx_path's mixer core | d807ca5 |
| 33_rf_chain | Front-end noise figure, typical / worst (dB) | 1.46 | 1.6 / 2.4 | route loss ahead of the LNA (0.14 dB) and the 18 pF block's stand-in loss | d807ca5 |
| 33_rf_chain | Noise figure to the mixer output, both sidebands, typical (dB) | 4.6 | 4.8 | the same front end through rx_path's formula | d807ca5 |
| 33_rf_chain | Z1 coupling at 5.8 GHz (dB) | 20.9 | 18.1 | openEMS with 35 um copper (zero-thickness before); second method 18.6 | 2a959ed |
| 33_rf_chain | Highest local temperature of a stage, VCO / PA-area parts (C) | 213.2 (VCO), 200.3 (gain block), 199.8 (mixer) | 155.5, 144.4, 143.6 | the power analysis's new local temperatures (`analysis/31_power/local_temperature.csv`, 171f1d6) read by the stage table; they set only the rated-range check (every stage still above its rating at the unclamped local temperature) and the 85 C clamp of the worst case, so no headline above moved (TX, LO, PLL input, receive gain, noise figure, Z1: unchanged) | rerun after 171f1d6 |
| 33_rf_chain | TX typical of record read by 30_requirements and BP-01, BP-02, BP-03, BP-11, BP-22 (dBm) | 24.4 (tx.json, the matched dB cascade) | 23.6 (survey cascade) | one number: `analysis/30_requirements/figures.py` and `tests/test_board_parameters.py` now read `sim/survey_cascade.json`; REQ-04 reads Gap (typical 0.8 dB short); BP-01 worst 7.0 (7.8 at 70 C), BP-03 Z1 18.1 dB, BP-11 4.8 typical, 4.1 to 6.8 | rerun after 171f1d6 |
| 33_rf_chain | LO at the mixer, high end: every part high, 0 C (dBm) | 12.1, Gap (linear, the PA 5.2 dB past its 1 dB point) | 7.0, Meets (3.0 dB inside +10) | the high corner holds the PA output at its typical 1 dB point, 33 dBm (review S3); the linear figure is kept as `lo_high_linear_max_dbm` | 57974ec |
| 33_rf_chain | TX at the SMA, high end / PA output, high end (dBm) | 37.7 / 38.2 | 32.5 / 33.0 | the same cap (review S3); linear kept as `tx_high_linear_max_dbm`, `pa_out_high_linear_dbm` | 57974ec |
| 33_rf_chain | TX typical's uncertainty (dB) | +-0.5 (the matched dB cascade's source disagreements) | +-0.35 symmetric, up to +1.06 one-sided (table gain) | computed in the survey cascade (`tx_typ_spread`, review S2) | 57974ec |
| 33_rf_chain | tx_port_power status (coverage) | Marginal (uncertainty read as 32.0 dB, the gain's typical) | Gap (uncertainty 1.06 dB) | wrong data key (review B1) | 57974ec |
| 33_rf_chain | LNA input leakage, typical / worst (dBm), lna row | -15.6 / -7.1, Meets (dB model) | -16.1 / +2.5, Gap; isolation needed 32 dB | the cascade over the isolation placeholder's range, 30 to 50 dB (review S5) | 57974ec |
| 33_rf_chain | RX1 gain, lowest / RX1, RX2 input return loss, worst (dB) | 17.19 / 3.75, 3.43 | 17.18 / 3.39, 3.23 | LNA reflection phases searched at 30 degrees (review M1) | 57974ec |
| 33_rf_chain | mixer_rf_in, lowest of C111 to C114, typ / worst (dB) | 23.1 / 23.4 (the receive gain reused) | -0.42 / -1.00 (the legs alone) | the row evaluates its own capacitors (review S9) | 57974ec |
| 33_rf_chain | pa_u14 row | the PA's 1 dB point against 24.4 (read as REQ-04) | compression headroom 8.6 typical, 3.0 dB worst | wording (review M1) | 57974ec |
| 30_requirements | TX power in the regulatory table (dBm) | 24.4 "rf-01 typical" | 23.64, typical of record | `capability.py` reads `sim/survey_cascade.json`; the range and e.i.r.p. arithmetic stays at REQ-04's 24.4 (review S1) | 57974ec |
| 32_sequencing | 1V8 ramp headline (P3), 1 % to 90 % of nominal (ms) | 60.8 (22 % over), the local-worst board | 59.2 at the local typical temperature (18 % over); 57.3 ambient, 43.2 typical; 60.8 only above the dividers' rating | a result found only above a part's rated temperature is not a headline; columns side by side | 3085428, e1550e9 |
| 32_sequencing | U51 release margin headline (P26, mV; status) | -3.5, Gap (3V3D never up in 4 of 48 cases) | +5.8 at the local typical temperature, Marginal (IADJ unbounded); -3.5 only above the rating | new local temperatures of 31 (f2af701) and the same rule; the 4 cases are all local-worst | f2af701, 3085428, e1550e9 |
| 32_sequencing | Buck typical soft start of the tree (ms); 1V0 typical ramp, 1 % to 90 % (ms) | 3.2 (the sheet's minimum); 2.87 | 4.0 (the sheet's typical, Figure 9-4 drawn at it); 3.59 | one start-up model per part; reproduces Figure 9-4 (3.20 against 3.36 +- 0.24 ms) | 3085428 |
| 32_sequencing | U21 10V ramp, 10 % to 90 %, typical / slow (ms) | 11.2 / 12.3 (linear over equation 1's 14 ms) | 7.36 / 8.10 (Figure 20: 7.25) | exponential reference fitted to Figure 20, tau 3.35 ms at 10 nF | 3085428 |
| 32_sequencing | CP over 10V + 0.5 V at power-up, worst (V) | 1.45 | 0.00 | the faster U21 start brings 10V up before 5V | 3085428 |
| 32_sequencing | U21 OUT over IN at removal (V; status) | 6.58, Gap, owner P25 | 6.58 without a reverse path; 0.63 V and 113 mA into 12 V with an assumed body diode; P39 | the sheet's statement (p5, p12) as a model variant; its own finding with options | 3085428, e1550e9 |
| 32_sequencing | Survey rows owned by "the nearest finding" (ADF4158 inputs, REFIN, VP, MUXOUT, PA_EN) | P25, P30 | P37, P38, P40, P41 | each row its own finding | e1550e9 |
| 32_sequencing | u10_vtune worst (V; owner) | 10.07 (the run's peak), P33 | 10.51 (steady set point at +2.5 % and the divider), deep dive, no finding | the margin is the set point's, not a start-up effect | 3085428 |
| 32_sequencing | 1V8 ramp, report text, every slide and the check table (ms; over 50 ms) | 60.8 (22 %) in the Summary, the ramp slide's body and the decision text; 59.2 (18 %) in its title | 59.2 (18 %), with 60.8 only as the labelled above-rating clause; the by-hand times at the rated temperature 11.3 / 42.9 / 58.7 | one value per quantity (review B1, B2): the figures come from the survey row | this fix |
| 32_sequencing | U51 margin of record, with the typical board (mV) | +5.8 at the rated temperature; the P26 text kept the old -3.5, -1.0, +17.8 | +5.8 at the rated temperature, +96.8 on the typical board at 25 C, +17.8 ambient, -3.5 only above the rating | P26 states the record once (review B2) | this fix |
| 32_sequencing | u10_vtune worst (V; status) | 10.51, deep dive "survey.py" | 10.79 (analysis 31's set point at the rated temperature, 10.69, plus analysis 35's ripple bound, 0.09), Marginal; deep dive: the set point and ripple by hand in the test | the set point of 31, not a second formula; one value per quantity (review S3) | this fix |
| 32_sequencing | i_adc_control worst (V over the limit; current) | 0.31, pulled up, 0.17 mA | 0.60, driven high through an assumed 40 ohm output, 31 mA (0.31 pulled up) | the driven-output case the corner "drv" claims is evaluated (review S4 item 8); Gap, now over the 10 mA proposed criterion when driven | this fix |
| 32_sequencing | u21_softstart status | Below reference floor (a maximum-type reference) | Meets | the 0.6 ms is an agreement criterion (a limit of the model against the figure), not a reference; the word was the tool's for a maximum-type reference above its margin (review M7) | this fix |
| 32_sequencing | Survey rows by method (simulated / behavioural / calculated / datasheet) | 32 / 7 / 10 / 2 | 25 / 12 / 11 / 3 | rail_1v0, rail_1v8, u22 to u24_adj behavioural; u10_vtune calculated; u29_enbl datasheet (review M1, S3) | this fix |
| 32_sequencing | Bottom-line counts and corner slides in the deck | 77 slides committed (no root-cause bottom line, cross-rail or MUXOUT slides), two corner tables | 86 slides, regenerated; one corner table (the survey's, 23 factors over 4 slides) | `build_report.py --check` now compares the committed deck of every analysis whose figures.py writes it (31, 32) (review S1, S5) | this fix |
| 32_sequencing | U21 10V ramp, 10 % to 90 %, typical / slow / fast (ms) | 7.36 / 8.10 / 5.58 (no C309) | 8.44 / 9.28 / 5.61 (31's U21 model 8.37; by hand 8.4) | C309 (10 nF across R306) and the divider R306 / R307 added to the tree and `sim/tps_u21.cir` from the netlist (C95 and C309 at the same end of their range per corner; C309's bounded minimum 1.53 nF in the fast corner); one U21 model across 31 and 32 | 1579744 |
| 32_sequencing | Figure 20 anchor (row u21_softstart): what is compared, difference (ms) | the tree's 10V (7.36) against the figure (7.25): 0.12 | the model at the figure's own conditions (FB on OUT, no divider, no C309: 7.35) against the figure: 0.11; the board's 10V against 31's model: 0.07 | the figure has no divider and no feed-forward capacitor, so the board's 10V cannot be compared with it | 1579744 |
| 32_sequencing | Order of 10V against 5V at power-up; CP (5V) over 10V + 0.5 V, worst at power-up / at removal (V) | 10V first; 0.00 / -0.63 | 10V first (5V never above 10V); 0.00 / -0.61 | 10V reaches 90 % about 2 ms later (U21 alone: 7.97 to 9.73 ms typical) and still well before 5V (about 23 ms); at removal the divider's 59 uA makes 10V fall a little faster | 1579744 |
| 32_sequencing | U21 OUT over IN at removal (P39): worst / typical (V); time over 0.3 V (ms); with the body diode: current over 1 mA (ms), peak (mA), 10V fall (ms) | 6.58 / 6.36; 68; 11.4, 113, 19.8 | 6.57 / 6.36; 65; 11.3, 113, 19.3 | the divider's 59 uA on 10V; 10V's 90 % to 10 % fall 33.0 to 32.0 ms (row fall_10v) | 1579744, 6289f72 |
| 32_sequencing | VTUNE (u10_vtune), worst (V) | 10.79 | 10.79 (unchanged) | the set point of 31 and 35's ripple bound do not depend on the start-up; the run's 10V never overshoots (row over_10v 0.00) | 1579744 |
| 32_sequencing | Other numbers that moved with the rerun (all inside their verdicts) | rail overshoot, worst (mV): 1V0 23, 3V8 315, 5V6 146, 12V 133; 3V0RF monotonic drop 3.45 mV; the LTC2292 analog pins over VDD + 0.3 V, chosen fixes, at power-up 989 us; clock pins at removal 1636 us; BAT54C current at removal 21.85 mA | 19, 321, 148, 141; 3.44 mV; 983 us; 1644 us; 21.91 mA | the rerun changed every tree netlist (C309 and the divider), so the solver's steps moved: differences of a few mV and microseconds, no verdict or headline changed; several worst-case names changed between cases with equal values | 1579744 |
| 32_sequencing | Schematics (`sim/*.asc`): WIRE / FLAG lines, the tree as built; U23 alone | 0 / 380; 0 / 21 (every pin labelled) | 262 / 188 (87 of them ground symbols); 13 / 11 | drawn with wires by `tools/asc_draw.py`, one row per rail (the 1V0 row follows the sequence U17, U50, U23, U51, U25); no `.cir` or `sim/*.json` changed; LTspice 26.1.1 reads all 9 back as their netlists; the drawer gained `series(across=)` and inline `.subckt` directives (additive, tested) | this fix |
| 34_if_adc | Headroom, 1 m2 at 10 m, typical / worst with the local temperature (dB) | +8.0 / -7.8 | +8.4 / -8.0 (own worst alone +7.5, RF worst alone -7.1; 15.5 of the 16.4 dB spread inherited) | RF inputs from 33's survey cascade (TX 24.4 -> 23.6 typical, 32.9 -> 32.5 high; receive gain to the mixer output 20.5 -> 20.8 typical, 26.8 -> 27.4 high) | 9f282dc, 922326a |
| 34_if_adc | Steady TX leakage at 40 dB, target-set chirp, typical / worst (dBFS); isolation for full scale (dB) | 2.4 / 18.3; 58.3 | 1.9 / 18.5; 58.5 | the same RF inputs | 9f282dc |
| 34_if_adc | TX-leakage step at each ramp start, typical / worst (dBFS); clean samples of 200; isolation for full scale (dB) | not evaluated (the steady tone only) | +16.5 / +32.0; 5 / 0; 72.5 (I9 restated; options in restart_options.py) | new: large_signal.py (LTspice) and restart_options.py | ab6e1ad, 922326a |
| 34_if_adc | Noise figure at 100 kHz, typical / worst with the local temperature (dB) | 6.8 / 9.7 | 6.8 / 11.7 (own worst alone 7.2, RF worst alone 11.0) | RF inputs (mixer chain 4.6 / 6.2 -> 4.8 / 6.8); the worst case takes the lowest-gain corner's IF noise (12.4 against 11.35 nV/rtHz, which was below the typical 11.5) | 9f282dc, 922326a |
| 34_if_adc | Range, band-limited, 1 ms, typical / worst with the local temperature (m) | 960 / 530 | 940 / 310 (own worst alone 890, RF worst alone 330) | RF inputs (worst TX 15.3 -> 7.0 dBm, every reflection at its worst phase in 33's cascade) | 9f282dc, 922326a |
| 34_if_adc | Range as built (2 MSPS FIR), typical / worst (m) | 500 / 330 | 500 / none (own worst alone 500; RF worst alone none: no range from the window's bottom, 270 m, reaches 13 dB) | the same RF inputs | 9f282dc, 922326a |
| 34_if_adc | Converter input pins under overdrive (V; limit) | linear x3 run 3.08 against VDD 2.7 + 0.3 on 3V3A | 3.47 against 3.24 (3V0 low + 0.3): 0.23 V over (I12) | LTspice large-signal with U45 saturating at the highest 3V3A; the limit on the rail U8 is on | ab6e1ad |
| 34_if_adc | U45 / U8 / U39 local temperature, typical / worst (C) | U45 135 (T2) | 116 / 142, 119 / 154, 123 / 164 (T2, T7) | analysis 31's local temperatures (171f1d6) read by the survey | a5af0c8, 922326a |
| 34_if_adc | Channel phase match at 2 MHz (deg) | corner bound only | 6.2 largest of 30 draws (std 2.0); tied-leg bound 15.2; Information, decision needed (I11) | new: large_signal.py Monte Carlo | ab6e1ad |
| 34_if_adc | FIR output word | not evaluated | step 2 converter LSBs; as-built floor +4.2 dB typical, +2.7 worst (I14); 30 dB unused headroom | new: survey.py fir_words from fir_compiler_0.xci | 922326a |
| 34_if_adc | Survey | draft | 24 rows, none missing, strict; 11 flagged, each with a finding or deep dive | stage 1 and 2 of the audit | a5af0c8, 9ea7c02, this fix |
| 34_if_adc | As-built floor at 100 kHz, typical / worst with the local temperature (dBFS/Hz) | -111.3 / -108.6 | -107.0 / -105.8 | the FIR's output rounding folded in (I14: the top 16 of 32 accumulator bits) | this fix |
| 34_if_adc | As-built receive noise figure at 100 kHz, BP-09, typical / worst (dB) | 30.4 / 30.5 | 34.5 / 34.7 | the rounding, and ana-03's survey cascade (stage 1) | this fix |
| 34_if_adc | As-built range at 1 ms, typical / worst (m) | 500 / none | 500 / none (unchanged: cut by the band top typical; no range reaches 13 dB at the worst) | the rounding lowers the SNR, not the band top | this fix |
| 34_if_adc | As-built range at 2 ms ramp, typical (m); at 0.5 ms, worst with the local temperature (m) | 884; 146 | 717; none | the rounding | this fix |
| 34_if_adc | BP-12 / BP-15 as built / BP-25 as built (typical; worst) | -143.6; -143.5 dBm/Hz / -113.6; -113.5 dBm / 81.3; 78.9 dB | -139.5; -139.3 / -109.5; -109.3 / 77.0; 75.8 | the rounding and the rerun | this fix |
| 34_if_adc | BP-13 / BP-14 / BP-15 band-limited / BP-24 / BP-25 band-limited, worst | -164.3 and -159.5 / -96.5 / -134.3 / -39.5 / 99.7 | -162.3 and -156.6 / -93.6 / -132.3 / -40.0 / 98.8 | the stage-1 rerun on ana-03's survey cascade and the lowest-gain corner's IF noise | this fix |
| 34_if_adc | U45 loop phase margin, typical / worst (deg) | not shown (fix-list item 11) | 85.2 / 83.8, crossover 49 MHz, gain margin 17.9 dB (row u45_loop, Meets the 45 deg guidance) | new: loop_gain.py, LTspice with the vendor LT6232 model, loop broken at U45B's IN- | this fix |
| 34_if_adc | One temperature per case (fix-list item 7): the worst headroom with the IF envelope at the RF case's 0 C (dB) | -8.0 (IF corners over 0 and 70 C, RF high gain at 0 C) | -7.96 (0.04 dB; the noise figure does not move); the headline keeps the stacked case | survey.py one_temperature (the analytic envelope) | this fix |
| 34_if_adc | Samples per ramp of the as-built chirp; clean samples typical (under 1 LSB) | 201; 5 | 200; 4 | the output grid took one extra sample (a floating-point `arange` over the ramp); figures.py had hidden it with -1 (check fix, gap 6) | check fix |
| 34_if_adc | Steady TX leakage, typical (dBFS); isolation for full scale, typical (dB) | +1.9 at 10 ns; 41.9 | -17.9 at the corner table's 1.0 ns; 22.1 (the 10 ns case kept by name: +1.9, 41.9) | the controller's decision: the corner table is the record; the worst stays the search (+18.5, lands on 10 ns) | check fix |
| 34_if_adc | Steady-leakage split: own alone / inherited share (dB) | +3.0 / 15.5 | -16.8 / 35.3 (15.5 TX and receive gain, 19.8 the delay) | the same | check fix |
| 34_if_adc | Headroom, noise figure and leakage worst in the deck and writeup (dB, dB, dBFS) | -7.9 / 11.6 / 18.4 in places (worst over tolerance) | -8.0 / 11.7 / 18.5 everywhere (worst with the local temperature, the survey's worst) | one value per quantity (gap 6) | check fix |
| 34_if_adc | Leakage check result (bottom line) | the steady tone, 1.9 / 18.5 dBFS, isolation "58 dB" | the ramp-start step, 16.5 / 32.0 dBFS, isolation 72.5 dB; steady 22.1 to 58.5 dB named as the steady case | the step sets the isolation (I9) (gap 1) | check fix |
| 34_if_adc | U45 junction estimate, typical / worst (C) | not given (board-local 116 / 142 only) | 121 / 150 (4 x 3.15 / 4.2 mA at 3V3A through 135 C/W; TJMAX 150) | added (gap 9; T2, T7) | check fix |
| 34_if_adc | u45_supply margin | 1.5 % of the band | 0.142 V, 4.7 % of the 3.0 V minimum (limit type min) | gap 9 | check fix |
| 34_if_adc | Survey | 24 rows; 9 Gap, 2 Marginal; 11 flagged | 30 rows (6 system rows: decimator, rate, folded floor, noise figure, range, buck tone); 12 Gap, 2 Marginal, 1 Decision needed, 1 Not checked yet; 15 flagged, each naming its deep dive (4 new: restart, overdrive, thermal, levels); bottom line 12 gaps, one per Gap row | gap 2 | check fix |
| 34_if_adc | Settling verdict | Information (the switch is assumed) | Gap: 0.55 LSB at an assumed 200 ohm against 0.5 LSB (margin rule, the survey row's verdict) | the bottom line matches the survey (gap 1) | check fix |
| 34_if_adc | Register I3 / I7 / T2 / T7 / I9 / I10 | I3 "9.7 dB, 2.2 / 3.5 dB, option 1.2 dB"; I7 -32.3 / -39.3 dBm, offset counted; T2 "typical local 135 C"; I9 5 of 200, steady at 10 ns | I3 11.7, 2.0 / 4.9, 1.5 dB; I7 -32.6 / -40.0 dBm, the AC coupling blocks a static offset; T2 116 / 142 C board-local, junction 121 / 150; I9 4 of 200, steady at 1.0 ns, conditional on the placeholders, 0.25 dB uncertainty; I10 the range's 1 dB anchor uncertainty 18 m | gaps 6, 8 | check fix |
| 35_supply_noise | Rerun on current 31, 33, 34 data | stage 1 values | unchanged (only corner metadata text moved in sim/survey.json) | 34's later commits change no input 35 reads | 751c8b6 |
| 35_supply_noise | Tune-line spur, worst (dBm; over the floor) | -64.8; 64.5 dB (survey, nodal model, no trace, loop not credited) | -45.3; 84.0 dB (+-5.4); named case -31.8 at a 50 % trace change; -35.3 at 30 dB isolation | analysis 31's 12 V circuit (trace resonance, +12.8 dB over one node) in LTspice with a nodal second method; the PLL loop's peaking (+4 to +7.5 dB); harmonics counted | 751c8b6, this fix |
| 35_supply_noise | Tune-line spur, typical (dBm) | -114.3 | -96.0 (U18 alone, the 2.2 MHz harmonic; -76.0 at the 10 ns delay) | the same | 751c8b6, this fix |
| 35_supply_noise | Tune-line second figure (dBm) | -52.0 (105 mV p-p taken as one sine at 1.25 MHz) | -47.8 (LTspice case 2's harmonics through the worst chain) | the waveform's harmonics read by FFT | 751c8b6 |
| 35_supply_noise | IF amplifier supply, worst / typical (dBm); uncertainty (dB) | -126.0 / -178.5 (vendor LTspice model; typical with 1 % mismatch cancelling); none | -128.9 / -155.1 (datasheet curve, the record, no cancellation credited); 14.4 | the controller's decision: the curve is the record; the vendor model has no element fitted to PSRR | 751c8b6 |
| 35_supply_noise | ADC supply uncertainty (dB) | 1.5 (the curve reading) | 10.2 (U39 held beyond its graph against its last reading held; -138.3 dBm then) | the hold quantified | 751c8b6 |
| 35_supply_noise | VCCAUX worst / U51 sense worst (V) | 1.940 / 1.734 | 1.949 / 1.725 | a load-step bound added (VCCAUX 288 mA through U23's output resistance, 8.6 mV) | 751c8b6 |
| 35_supply_noise | PA keying tone, worst (dBm); uncertainty | -54.3; none | -54.3 (LTspice FFT equal); +13.6 dB one-sided (analysis 31's buck loop; -40.7 scaled) | second method and the buck loop as a scale | 751c8b6 |
| 35_supply_noise | Gain-block AM, worst (dBm); uncertainty; register | -128.8; none; no finding | -128.8; 4.6 dB; P42 | the curve reading; new finding | this fix |
| 35_supply_noise | Bottom line, PA row | "Gap" with a reference-floor number | PA keying tone, Above reference floor; the supply excursions their own row (Gap) | audit wording item | this fix |
| 35_supply_noise | Register P33, P34, P35, P16, P26, I13, I8 | first-pass numbers | restated with the deep dives' record (first pass kept as a labelled clause) | stage 2 | this fix |
| 35_supply_noise | Tune-line spur, worst (dBm; over the floor), ana-05-audit fix of P33 | -45.3; 84.0 dB (+-5.4); named case -31.8 at a 50 % trace change; -35.3 at 30 dB isolation | -38.0; 91.3 dB at 0.7 nH/mm; sweep 0.10 to 0.90 nH/mm -38.7 to -28.0 (0.7 dB below to 10.0 dB above the headline); -28.0 at 30 dB isolation | the converters' maximum load searched (+7.3 dB: 131.0 mV at U21 against 56.3, at 1.25 MHz, in phase); harmonics 1 to 6 and a finer clock grid; the named case replaced by the sweep (the independent check's range -17 to +11 dB used three harmonics and typical loads) | this fix |
| 35_supply_noise | Tune-line uncertainty (dB) | +-5.4 (the whole) | +-5.4 without the trace inductance; -5.5 / +11.4 with it | the sweep's spread added as its own labelled term | this fix |
| 35_supply_noise | Tune-line typical (dBm) | -96.0 | -96.0 (unchanged); sweep -96.1 to -85.2 | the typical is the 2.2 MHz harmonic of U18 at the typical loads | this fix |
| 35_supply_noise | Tune-line LTspice second figure (dBm) | -47.8 (case 2) | -47.8 (case 2, typical loads) and -42.5 (new case 4, maximum loads) | LTspice agrees with the nodal load term (85.2 against 85.5 mV at 1.1 MHz) | this fix |
| 35_supply_noise | PLL loop gain at the buck tones (dB) | +4.0 to +7.5 "at the tones" | +5.0 at 1.1 MHz, +1.2 at 2.2 MHz (typical), 7.5 at most | the typical result is set by the 2.2 MHz harmonic, the loop amplifies 5.0 dB only at the fundamental | this fix |
| 35_supply_noise | ADC supply / IF amplifier / gain blocks, uncertainty wording | "within 10.2 / 14.4 / 4.6 dB" (read as a distance to the floor) | uncertainty -10.2 (lower only), +14.4 (higher only), -4.6 dB; the gain blocks at the 40 dB placeholder isolation -128.8 dBm and at 30 dB -118.8 dBm (above the floor) | wording only; the levels are unchanged | this fix |
| 35_supply_noise | Survey rows / DNP excluded / Gap count | 30 rows, 3 DNP, Gap 1; deck title "2 gaps" (counted from dependents) | 31 rows, 5 DNP (C104, C32, C103, R10, R69), Gap 2 (the PA-step excursions row added to coverage; VCCAUX) | the deck's bottom line is generated from the survey; the row existed only in the deck | this fix |
| 35_supply_noise | Supply picture (supply_tree.png) | drawn from superseded margins, without U17, U23, the gain blocks and the DC rows | redrawn from sim/survey.json and sim/deep_dives.json: 12 V input, U17 to U19, eight regulators, 14 load rows, status marks | audit gap B | this fix |
| 35_supply_noise | PA keying: buck-loop scale uncertainty (dB), typical / worst | 8.0 / 13.6 (worst corner's 260 mV load step, a run that does not settle) | 8.0 / 5.3 (the worst settled corner's 100.1 mV, read from analysis 31's survey.json caps_5v6) | analysis 31 found its worst loop corner does not settle (limit cycle, P18); no figure is given there | this fix |
| 35_supply_noise | PA keying tone scaled by the loop, typical / worst (dBm) | -67.1 / -40.7 | -67.1 / -49.0 (worst settled) | same cause; the tone without the loop (-54.3 worst, -75.1 typical) is unchanged | this fix |
