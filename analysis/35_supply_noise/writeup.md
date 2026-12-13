---
title: "Supply noise of the FMCW3 2-RX radar board: from the bucks to the VCO, tune line, mixer, IF amplifier, ADC and clock"
---

# Survey

The survey comes first (`docs/goals/analysis.md`, "Survey first, then deep dives"). Every rail, regulator, bead and
sensitive supply pin of the 2-RX board (`kicad/`) is read from the netlist into one row of `coverage.yaml`. Each row
gives its method, its typical and worst result with the corner, its limit or reference, and its status. The subject is:

- the 12 V input with the jack, FB11 and the node's capacitors;
- the three bucks;
- the regulators U20 to U25 and U39, with their beads and capacitors;
- the supervisors;
- the sensitive pins: the tune line, the VCO, the PA, the PLL, the gain blocks, the LNAs, the mixer, the IF amplifier,
  the converter, the clock and the USB PHY.

{{fact:survey_parts}} parts and {{fact:survey_nets}} nets are in {{fact:survey_rows}} rows, and {{fact:survey_excluded}}
items are excluded (parts not fitted). {{fact:survey_simulated}} rows are simulated, {{fact:survey_behavioural}}
behavioural, {{fact:survey_calculated}} calculated and {{fact:survey_not_evaluated}} not evaluated.
{{fact:survey_flagged}} rows are flagged, and each flagged row names a deep dive or a finding.

The system's spur limit is not set yet (`limits.yaml`). Each spur is therefore compared with a **reference floor** of
{{fact:floor}} dBm at the antenna port. The floor is built from three figures:

- the thermal density, {{fact:kt0}} dBm per hertz;
- the lowest receive noise figure of the IF analysis, {{fact:nf_ref}} dB;
- the as-built ramp of {{fact:ramp_us}} microseconds.

The floor is a reference, not a limit. A result is "at the reference floor" when its margin is inside its uncertainty.

The survey's own models are:

- `survey.py`, which computes every row's number from the methods below;
- `if_supply_sim.py`, U45 in LTspice with the vendor model;
- `fmcw_td.py`, a time-domain FMCW beat. It is the second method for the FM and AM spurs and agrees with the closed
  forms within a hundredth of a decibel.

All factors are rows of one corner table, `data/corners.yaml`. Each assumption in that table is named as one, with its
source. The TX leakage level and delay come from analysis 34's corner table. The 40 dB isolation is the headline, with
30 dB shown beside it. Every leakage spur below is conditional on that isolation.

{{table:coverage_counts.csv}}

{{table:coverage.csv}}

## What the survey flags

{{table:coverage_flags.csv}}

Not evaluated, each with the reason and the reading that would close it:

- **PLL analog, digital and charge-pump supplies.** The ADF4158 sheet gives no supply rejection. The levels at its pins
  are handed to the phase-noise analysis. Closed by the reference spurs with a tone injected on 3V3A and on the 5 V rail
  behind FB2.
- **Clock.** The TCXO's and the buffer's dynamic supply sensitivity is unpublished. Closed by the reference phase noise
  with the clock rail modulated.
- **The adapter's own ripple.** No adapter is specified. Closed by the adapter's output spectrum.
- **The FT2232H's internal regulator.** Its noise is unpublished. Closed by the USB link's error count with the board
  running.

# 1. Summary

**The answer.** The survey's statuses are the bottom line: {{fact:survey_gap}} gaps, {{fact:survey_above_reference_floor}}
above the reference floor, {{fact:survey_marginal}} marginal, {{fact:survey_not_checked_yet}} not checked yet,
{{fact:survey_at_reference_floor}} at the floor and {{fact:survey_below_reference_floor}} below it (section 4 lists them).

- Above the floor: the tune line, {{fact:dd_tune_m}} dB above it at the 40 dB placeholder isolation, and the PA keying
  tone, {{fact:dd_pa_m}} dB above it.
- At the floor, inside the uncertainty: the IF amplifier supply, the ADC supply and the gain blocks' AM (the gain
  blocks at 30 dB isolation are above it).
- Gaps: VCCAUX sits over the FPGA's maximum because of U23's set point, not because of noise; the supply pins at the PA
  step (U22 input, the PA supply, the mixer supply) leave their recommended ranges.
- Marginal: U51 and OVDD are inside their limits but under the survey's 10 % rule.
- Not checked yet: the clock and the two PLL supplies (PLL analog and digital, and the charge pump), which cannot be
  judged on published data.
- Below the floor: the VCO supply, the PA's own supply, the LNAs, the mixer's gain change and the mixer pull-ups.

Nothing under `kicad/` was changed. A change a check wants is a row of `docs/findings.md`, with its options.

**Tune line (P33).** This is the largest result, and the audit moved it. The ripple at U21's pin now comes from
analysis 31's 12 V switching circuit, run in LTspice. With the converters in phase the {{fact:tb_pp2}} mV peak to peak is
mostly the fundamental, {{fact:tb_h1_2}} mV peak. The 12 V ladder resonates at {{fact:dd_ladder_res}} MHz and the
switching tones sit on the skirt of that resonance, which adds {{fact:tb_gain_db}} dB over one node. An independent nodal solve of the same ladder agrees within
{{fact:tb_agree}} dB.

The PLL loop amplifies tune-line ripple near its crossover: by {{fact:dd_loop_s_typ}} dB at the 1.1 MHz fundamental
({{fact:dd_loop_s_hi}} dB at most) and by {{fact:dd_loop_s_22}} dB at the 2.2 MHz harmonic, which sets the typical result. The crossover is {{fact:dd_loop_fc}} kHz with a phase margin of {{fact:dd_loop_pm}}
degrees, so "the loop is not credited" was not conservative.

The spur is {{fact:dd_tune_w}} dBm at the worst case at the 40 dB placeholder isolation ({{fact:dd_tune_iso30}} dBm at
30 dB), and {{fact:dd_tune_typ}} dBm typical. This is the headline at analysis 31's assumed trace inductance of
{{fact:dd_ktr}} nH/mm, with the converters at their maximum load. The uncertainty is +-{{fact:dd_tune_unc}} dB without the
trace-inductance term and -{{fact:dd_tune_unc_down}} / +{{fact:dd_tune_unc_up}} dB with it. The earlier figures were:

- {{fact:dd_tune_old_w}} dBm from the nodal model with no trace inductance;
- {{fact:dd_tune_pp}} dBm from the peak to peak taken as one sine.

Both understated, and so did the first deep-dive figure of {{fact:dd_tune_load_old}} dBm, which held the converters at
their typical load. Over 0.10 to 0.90 nH/mm of trace the worst case runs from {{fact:dd_trace_lo}} to
{{fact:dd_trace_hi}} dBm, above the floor in every case. The inductance must come from the layout review or from a bench
reading of the ripple at U21's input pin before the number is firm.

Two options were evaluated and not applied:

- an RC on U7's 10 V pin takes {{fact:dd_opt_rc}} dB off the worst tone;
- a damping capacitor at U21's input takes {{fact:dd_opt_damp}} dB off.

**PA keying.** The firmware keys the PA with the ramp ({{fact:pa_f0}} kHz). The tone is {{fact:dd_pa_w}} dBm at the
worst case, at {{fact:dd_pa_f_w}} kHz, and {{fact:dd_pa_typ}} dBm typical. The LTspice FFT agrees with the model within
{{fact:dd_pa_ltdiff}} dB.

Analysis 31's buck loop could raise the tone by up to {{fact:dd_pa_unc}} dB at its worst settled corner (at the worst loop corner the 5.6 V buck does not settle, finding P18, so no figure is given there). That figure is a first estimate, because
the merged circuit is not simulated.

The supply pins also leave their recommended ranges:

| Pin | Reaches | Recommended range |
|---|---|---|
| U22 input | {{fact:rail_hi_wt}} V | top {{fact:rail_rmax}} V |
| PA | {{fact:pa_hi_wt}} V | top {{fact:pa_rmax}} V |
| Mixer | {{fact:mixer_lo_wt}} to {{fact:mixer_hi_max}} V | {{fact:mixer_rmin}} to {{fact:mixer_rmax}} V |

**At the floor (P34, P42).** Each of these three is within its uncertainty of the floor:

| Supply | Worst | Over the floor | Uncertainty |
|---|---|---|---|
| IF amplifier | {{fact:dd_if_w}} dBm | {{fact:dd_if_m}} dB | {{fact:dd_if_unc}} dB |
| ADC | {{fact:dd_adc_w}} dBm | {{fact:dd_adc_m}} dB | {{fact:dd_adc_unc}} dB |
| Gain blocks' AM | {{fact:dd_gb_w}} dBm | {{fact:dd_gb_m}} dB | {{fact:dd_gb_unc}} dB |

**DC rows.** VCCAUX reaches {{fact:dd_u23_total}} V against {{fact:dd_u23_lim}} V (P16). U51 keeps {{fact:dd_u51_m}} mV
over its threshold, and OVDD keeps {{fact:dd_ovdd_m}} mV under its maximum (I13). In all three the set point is most of
the number.

![The supply paths and their findings](build/supply_tree.png)

# 2. Deep dives

The deep dives take each flagged row deeper. Each gives a second method, the uncertainty and options, and none of the
options is applied. They are listed in the order of the survey: `deep_dives.py` (`sim/deep_dives.json`) and
`tune_board.py` (`sim/tune_board.json`, LTspice).

## 2.1 DC levels (ldo_u23, sup_u51, adc_ovdd)

{{table:dd_dc.csv}}

Each row splits its total into three parts:

- the power analysis's DC at the worst temperature;
- the ripple from the paths model, {{fact:dd_ripple_uv}} microvolts;
- a load-step bound, the largest current step through the regulator's output resistance.

For U23 the step is VCCAUX's {{fact:dd_u23_iaux}} mA maximum, taken as one step; for U25 it is the assumed FPGA I/O step
of the corner table.

The results:

- **VCCAUX** is {{fact:dd_u23_over}} mV over its maximum. The set point of U23 is the cause, a decision for the power
  analysis (P16).
- **U51** keeps {{fact:dd_u51_m}} mV over its highest falling threshold, of which {{fact:dd_u51_mdc}} mV is the DC alone
  (P26 is its release level).
- **OVDD** keeps {{fact:dd_ovdd_m}} mV ({{fact:dd_ovdd_pct}} %). Its step term rests on the assumed current (I13).

## 2.2 Tune line (tune)

![The board circuit and the PLL loop](build/m_tuneline.png)

{{table:dd_tune.csv}}

**Which earlier figure was right.** The two figures differed by 12.8 dB, and the physics says why.

The 12 V ripple is not a spike train. At U21's pin it is the switching fundamental, raised by the resonance of the trace
inductance with the node's capacitors. The three cases of analysis 31's circuit compare as follows:

| Case of analysis 31's circuit | Fundamental, LTspice | Fundamental, nodal | Peak to peak |
|---|---|---|---|
| Case 1: one node, no trace | {{fact:tb_h1_1}} mV | {{fact:tb_n1_1}} mV | {{fact:tb_pp1}} mV |
| Case 2: trace, in phase | {{fact:tb_h1_2}} mV | {{fact:tb_n1_2}} mV | {{fact:tb_pp2}} mV |
| Case 3: trace, a third apart | {{fact:tb_h1_3}} mV | {{fact:tb_n1_3}} mV | {{fact:tb_pp3}} mV |

The nodal model of the first pass had no trace inductance, so it understated. Its {{fact:dd_tune_old_w}} dBm sits close
to case 1's level. The more complete circuit is the record.

**The chain.** Each harmonic passes, in order:

1. U21 (Figure 18, 3 dB less at the worst case);
2. U7's supply rejection (Figure 6, 7 dB less);
3. U7's gain of 2 (R5, R6);
4. the PLL loop's disturbance transfer.

The loop is built from the netlist and the firmware:

- the loop filter is C14 parallel to R4 plus C10;
- the charge pump is {{fact:dd_loop_icp}} mA, set by the firmware's code and R1;
- the PFD is 40 MHz and N is 145.

The loop crosses over at {{fact:dd_loop_fc}} kHz with {{fact:dd_loop_pm}} degrees of phase margin at the typical tuning
gain, and at {{fact:dd_loop_fc_hi}} kHz with {{fact:dd_loop_pm_hi}} degrees at the high one. So the buck tones sit just
above the crossover, where |S| peaks.

The deviation then meets the TX leakage at the delay of analysis 34's corner table, which turns it into a beat spur.

**Where the harmonics land.** The second harmonic (2.2 MHz) is above the 2 MHz IF band and inside the 2.5 MHz Nyquist
edge. The third harmonic folds to 1.7 MHz, inside the band. No credit is taken for the IF roll-off or the decimator.

**Worst case and uncertainty.** The worst case searches, at analysis 31's trace inductance:

- the clock frequency, the ESR and the capacitance;
- the converters in phase;
- Kv high, the longest delay and TX high.

The search also covers the converters' load (typical and maximum, from analysis 31's rail table) and harmonics 1 to 6.
The result is {{fact:dd_tune_vin_w}} mV at {{fact:dd_tune_f_w}} MHz at U21's pin, {{fact:dd_tune_vt_w}} mV on the tune
line, an index of {{fact:dd_tune_beta_w}}, and {{fact:dd_tune_w}} dBm. LTspice through the same chain gives
{{fact:dd_tune_lt2}} dBm (its case with typical loads) and {{fact:dd_tune_lt4}} dBm (maximum loads). The uncertainty
without the trace-inductance term, +-{{fact:dd_tune_unc}} dB, is the root-sum-square of four terms: the two curve
readings, the tuning gain and the loop model. The trace-inductance term is separate: the sweep puts the worst case
{{fact:dd_trace_below}} dB below to {{fact:dd_trace_above}} dB above the headline, so the uncertainty with it is
-{{fact:dd_tune_unc_down}} and +{{fact:dd_tune_unc_up}} dB.

The typical value is the largest single converter at analysis 31's values. It is the second harmonic,
{{fact:dd_tune_typ}} dBm ({{fact:dd_tune_10ns}} dBm at the 10 ns delay).

The trace inductance is analysis 31's one assumed value, {{fact:dd_ktr}} nH/mm, and probably high because the 12 V net is
mostly copper zones. The 12 V ladder resonates at {{fact:dd_ladder_res}} MHz at that value, and the switching tones sit
on the skirt of the resonance. The sweep from 0.10 to 0.90 nH/mm (every 0.05 nH/mm; figure and table below) runs from
{{fact:dd_trace_lo}} dBm at {{fact:dd_trace_lo_at}} nH/mm to {{fact:dd_trace_hi}} dBm at {{fact:dd_trace_hi_at}} nH/mm.
The typical result runs from {{fact:dd_trace_typ_lo}} to {{fact:dd_trace_typ_hi}} dBm, {{fact:dd_trace_typ_over_min}} dB
above the floor at its lowest. The layout review or a bench reading sets the real inductance.

![The tune-line spur against the trace inductance](build/m_tune_trace.png)

{{table:dd_trace.csv}}

**The PLL as the firmware programs it.** The firmware turns cycle-slip reduction on with charge-pump code
{{fact:dd_icp_code}}, no reference divide-by-2 and a {{fact:dd_pfd_mhz}} MHz phase detector. The ADF4158 sheet gives
{{fact:dd_pfd_max_mhz}} MHz as the maximum and asks cycle-slip reduction for the minimum charge-pump current and a duty
cycle of 45 to 55 %. The loop numbers above are conditional on the firmware as built; this is handed to ana-06 and is
to be confirmed there.

**Options (not applied).** Each is a schematic change and the user's choice:

- An RC on U7's 10 V pin (100 ohm, 1 microfarad) takes {{fact:dd_opt_rc}} dB off the worst tone, at a DC drop of about
  50 mV.
- A 47 microfarad, 0.1 ohm bulk capacitor at U21's input takes {{fact:dd_opt_damp}} dB off at the worst corner and damps
  the resonance.
- The LP2985A-10 is no gain: it puts {{fact:lp_delta}} dB more ripple on the 10 V rail.

## 2.3 PA keying (pa_step)

The second method is the FFT of the LTspice transient at the mixer's supply, taken through the IF model. It equals the
averaged model within {{fact:dd_pa_ltdiff}} dB. The worst case is {{fact:dd_pa_w}} dBm with U22 in dropout, and
{{fact:dd_pa_reg}} dBm with U22 regulated (dropout adds {{fact:dd_pa_drop}} dB).

Analysis 31's loop model of U19 dips {{fact:dd_pa_unc_typ}} to {{fact:dd_pa_unc}} dB more per ampere than this
analysis's eight-cycle lag (the dip is the typical corner's and the worst settled corner's). Scaled by that ratio, the tone is {{fact:dd_pa_typloop}} dBm typical and
{{fact:dd_pa_wloop}} dBm worst settled. At analysis 31's worst loop corner the 5.6 V buck does not settle (a limit cycle, finding P18), so no figure is given there; the worst is the worst settled corner. The merged circuit is not simulated, so the ratio is carried as a one-sided uncertainty.

There are three options:

- leave the PA on through the frame (firmware);
- add capacitance on the PA supply;
- measure first.

## 2.4 Gain blocks (gain_blocks)

The ripple at U9 and U13 is {{fact:dd_gb_v}} microvolts at the worst case. The gain-against-VCC curve gives
{{fact:dd_gb_sens}} dB per volt at its steepest. Together they put an AM sideband on the TX leakage of {{fact:dd_gb_w}} dBm
worst and {{fact:dd_gb_typ}} dBm typical.

AM is not range-correlated, so the delay does not enter. A sensitivity of {{fact:dd_gb_sens_floor}} dB per volt puts the
sideband on the floor. The uncertainty, {{fact:dd_gb_unc}} dB, is the curve reading. At 30 dB isolation the worst case is
{{fact:dd_gb_iso30}} dBm. This is a new finding, P42.

## 2.5 IF amplifier (ifamp)

{{table:dd_post.csv}}

The datasheet curve is the record. The worst case lowers it by {{fact:dd_if_shift}} dB for the reading error and the
gain-bandwidth spread, and credits no cancellation between the two sections (conservative). That gives {{fact:dd_if_w}} dBm
at {{fact:dd_if_f_w}} MHz and {{fact:dd_if_typ}} dBm typical. The {{fact:dd_if_f_w}} MHz tone is the output's Nyquist edge,
outside the IF band, so the figure is an upper bound.

The vendor LTspice model gives {{fact:dd_if_lt_w}} dBm. Inside it, the supply enters only through the mid-supply node and
the output stage. No element is fitted to the supply rejection. Its leg is {{fact:dd_if_unc}} dB above the curve's at
1.1 MHz, and {{fact:dd_if_diff_w}} dB above it at the worst tone. That difference is the uncertainty, and it keeps the row
flagged.

## 2.6 ADC supply (adc_supply)

The fifth harmonic at {{fact:dd_adc_f}} MHz folds to {{fact:dd_adc_fout}} MHz. The level is {{fact:dd_adc_w}} dBm worst
and {{fact:dd_adc_typ}} dBm typical, with no rejection credited for the converter. It rests on U39's rejection, held 1.25
times past the last reading of its graph.

With the last reading ({{fact:dd_adc_hold_db}} dB at {{fact:dd_adc_hold_f}} MHz) held instead, the level is
{{fact:dd_adc_held}} dBm, {{fact:dd_adc_held_m}} dB under the floor. The difference is the uncertainty,
-{{fact:dd_adc_unc}} dB (the level could be that much lower).

# 3. Method

Each evaluation runs alone (README.md):

- the sources (the buck ripple);
- the paths (a nodal solve of each network at every corner, with LTspice as the second method);
- the effects;
- the PA load step;
- the options;
- the survey and the deep dives above.

Capacitors are derated for DC bias from their vendor curves, and beads use their vendor models. Regulators use their
datasheet rejection curves. The output impedance of U20, U21, U24, U25 and U39 is unpublished, so each is an ideal
source; U22's is fitted to one scope picture for the load step. {{fact:ncorner_total}} corners were solved over six
paths. No anchor is a measurement of this board. The bring-up list names the readings that settle each.

The sections below are the screening methods. Where a deep dive covers the same row, the deep dive is the record:

| Row | Screening value (effects chart) | Record (deep dive) |
|---|---|---|
| Tune line | {{fact:tune_dbm_w}} dBm | {{fact:dd_tune_w}} dBm |
| IF amplifier | {{fact:ifamp_dbm_w}} dBm | {{fact:dd_if_w}} dBm |

## 3.1 Sources

![Ripple at the bucks](build/m_sources.png)

The bucks give the following ripple at the worst case:

- the 5.6 V buck, {{fact:pp_5V6_w}} mV peak to peak;
- the 3.8 V buck, {{fact:pp_3V8_w}} mV;
- the 1.0 V buck, {{fact:pp_1V0_w}} mV.

The fold-back of the 1.0 V buck moves its tone to {{fact:fold_f_lo}} to {{fact:fold_f_hi}} MHz.

## 3.2 Paths

![Transfer to each tap](build/m_paths.png)

{{table:taps.csv}}

{{table:beads.csv}}

## 3.3 Effects (the screen)

![Margin under the reference floor](build/m_effects.png)

{{table:effects.csv}}

## 3.4 Load step

![Voltage at each node](build/m_loadstep.png)

{{table:loadstep.csv}}

## 3.5 Options (evaluated, not applied)

![The options](build/m_options.png)

{{table:clock.csv}}

The bead FB1 is worth {{fact:clk_nobead_db}} dB at the clock. FB4 resonates at {{fact:fb4_f}} kHz ({{fact:fb4_peak}} dB),
far from the buck tones, and the schematic's original part does the same.

# 4. Bottom line, decisions and risks

This list agrees with `coverage.yaml`, the survey's statuses (the deck's bottom line is built from the same rows).

**Gap ({{fact:survey_gap}})**

- The supply pins at the PA step: U22 input, the PA supply and the mixer supply (P35).
- VCCAUX at {{fact:dd_u23_total}} V, from the set point (P16).

**Above the reference floor ({{fact:survey_above_reference_floor}})**

- Tune line: {{fact:dd_tune_w}} dBm at the 40 dB placeholder isolation ({{fact:dd_tune_iso30}} dBm at 30 dB), and
  {{fact:dd_trace_lo}} to {{fact:dd_trace_hi}} dBm over 0.10 to 0.90 nH/mm of trace (P33).
- PA keying tone: {{fact:dd_pa_w}} dBm (P35).

**Marginal ({{fact:survey_marginal}})**

- U51 sense, {{fact:dd_u51_m}} mV (P26).
- OVDD, {{fact:dd_ovdd_m}} mV (I13).

**Not checked yet ({{fact:survey_not_checked_yet}})**

- The PLL analog and digital supply, the PLL charge-pump supply and the clock (P35, P5).

**At the floor ({{fact:survey_at_reference_floor}})**

- IF amplifier supply, uncertainty +{{fact:dd_if_unc}} dB (P34).
- ADC supply, uncertainty -{{fact:dd_adc_unc}} dB (P34).
- Gain blocks' AM at the 40 dB placeholder isolation, uncertainty -{{fact:dd_gb_unc}} dB; at 30 dB isolation
  {{fact:dd_gb_iso30}} dBm, {{fact:dd_gb_iso30_over}} dB above the floor (P42).

**Below the reference floor ({{fact:survey_below_reference_floor}})**

- The VCO supply, the PA's own supply, the LNAs, the mixer's gain change and the mixer pull-ups.

**Decisions (yours)**

- Whether to filter U7's supply now or measure first. The RC takes {{fact:dd_opt_rc}} dB off.
- Whether the PA is keyed with the ramp.
- The U23 set point (with the power analysis).
- The 12 V trace inductance (layout review).

**Risks**

- The tune-line headline rests on analysis 31's assumed trace inductance. Over 0.10 to 0.90 nH/mm it moves
  {{fact:dd_trace_below}} dB down to {{fact:dd_trace_above}} dB up and stays above the floor, but the number is not firm
  until the layout review or a bench reading of the ripple at U21's input pin gives the real inductance.
- The loop numbers of the tune line rest on the firmware's PLL programming (cycle-slip reduction, charge-pump code
  {{fact:dd_icp_code}}, {{fact:dd_pfd_mhz}} MHz phase detector against the sheet's {{fact:dd_pfd_max_mhz}} MHz maximum): to
  be confirmed in ana-06.
- Every leakage spur rests on the 40 dB isolation.
- Two sensitivities are assumed: the gain blocks' (one curve reading) and the LNAs'.
- The PA keying tone may rise by up to {{fact:dd_pa_unc}} dB with the buck's real loop.

# 5. What this analysis cannot show

- the buck loop stability and the real step response;
- the oscillator's and the buffer's dynamic supply sensitivity;
- the converter's supply rejection;
- the PA's current at the required power and its edge time;
- the bead's impedance at load current;
- the 12 V reflection of the PA step;
- the real trace inductance of the 12 V node.

Each is a row of `docs/findings.md` that names the bench reading or the layout question.

# 6. Reproducing

`./run tools/build_report.py analysis/35_supply_noise` builds this report and the deck from the stored results. README.md
names the commands that rerun the models: `run.py` natively, and the LTspice stage through `./run --sim-batch`.
