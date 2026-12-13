---
title: "Supply noise of the FMCW3 2-RX radar board: from the bucks to the VCO, tune line, mixer, IF amplifier, ADC and clock"
---

# 1. Summary

This report follows the ripple and noise of the 2-RX board (`kicad/`) from the three bucks and the 12 V input to each sensitive supply
pin, and says what each does to the radar. Every check gives its typical value, its worst case over tolerance, supply and the ambient of
{{fact:t_cold}} to {{fact:t_hot}} C, and its worst case with the local temperature of each part. The system's spur limit is not set
yet (`limits.yaml`), so each effect is compared with a **reference floor** of {{fact:floor}} dBm at the antenna port: the thermal density
({{fact:kt0}} dBm per hertz), the lowest receive noise figure of the IF analysis ({{fact:nf_ref}} dB) and the as-built
{{fact:ramp_us}} microsecond ramp. It is a reference, not a limit; the spur criterion you set replaces it. The 1-RX board is shelved and
is not covered. Nothing under `kicad/` was changed: a change a check wants is a row of `docs/findings.md` with its options.

**The answer.** The VCO supply and the mixer pull-ups are far under the reference floor. Two effects (tune line, PA keying tone) are above it at the worst case, the IF amplifier supply and the ADC supply are at it (their margins,
{{fact:margin_ifamp_w}} dB above and {{fact:margin_adc_w}} dB under, are inside the model's uncertainty, so the sign is not known), and the
supply pins of the PA step are outside their recommended ranges; the clock supply cannot be judged on published data. A comparison with the
reference floor is neither a Gap nor a Meets (no spur criterion is set): the deck calls it Above or Below reference floor; Gap and Meets are kept
for the checks against a real limit, the rail ranges of the load step.

- **Tune line.** The buck tones on the 12 V node ({{fact:tune_vnode_w}} mV at the worst tone, every capacitor of the netlist on the net)
  pass U21 ({{fact:tune_u21_w}} dB) and reach the tune-line amplifier U7, whose own supply rejection is only {{fact:tune_u7_w}} dB at the
  worst tone: {{fact:tune_v_mv}} mV of ripple on the 10 V rail, a modulation index of {{fact:tune_beta}} and a spur of
  {{fact:tune_dbm_w}} dBm at the antenna port, {{fact:margin_tune_w}} dB above the floor ({{fact:margin_tune_typ}} dB typical), with
  an uncertainty of {{fact:unc_tune}} dB. If the layout isolates the converters' local capacitors from the rest of the node the spur is
  {{fact:tune_bound_dbm_w}} dBm ({{fact:tune_bound_above}} dB higher; an upper bound, index {{fact:tune_bound_beta}}). Above the reference
  floor. A filter on the 10 V pin of U7 is the real option; the LP2985A-10 puts {{fact:lp_delta}} dB more ripple on the 10 V rail ({{fact:lp_v_mv}} mV against {{fact:tps_v_mv}} mV), and its
  margin is {{fact:lp_m_delta}} dB worse (the two worst tones are at different frequencies, {{fact:lp_f_w}} and {{fact:tps_f_w}} MHz).
- **ADC supply.** {{fact:adc_dbm_w}} dBm worst, {{fact:adc_dbm_typ}} dBm typical, with {{fact:adc_credit}} dB of supply rejection credited
  (the converter's sheet gives none): a bound. {{fact:margin_adc_w}} dB under the reference floor at the worst case, inside the model's
  uncertainty of {{fact:unc_adc}} dB (the reading error of U39's rejection curve) and of the floor itself: at the floor, the sign not known; it was
  above the floor before the selection of the worst was corrected.
- **IF amplifier supply.** {{fact:ifamp_dbm_w}} dBm worst ({{fact:lt_match}} dB of opposite-sign match between the two amplifiers included),
  {{fact:ifamp_dbm_typ}} dBm typical: {{fact:margin_ifamp_w}} dB above the reference floor at the worst case (it was under it before the
  selection of the worst was corrected and the 6 dB match term added). That is the worst over all tones at the {{fact:out_rate_msps}} MSPS output,
  the tone at {{fact:ifamp_f_w}} MHz, the output's Nyquist edge, outside the IF band and referred with the IF gain at that frequency
  ({{fact:ifamp_gain_w}} dB at the low gain): an upper bound. The worst tone inside the band is at {{fact:ifamp_in_f_w}} MHz,
  {{fact:ifamp_in_dbm_w}} dBm worst and {{fact:ifamp_in_dbm_wt}} dBm with the local temperature, margins {{fact:ifamp_in_m_w}} and
  {{fact:ifamp_in_m_wt}} dB. Both are inside the uncertainty of {{fact:unc_ifamp}} dB, so the IF amplifier supply is at the floor too. The
  {{fact:if_stretch_mhz}} MHz goal at 8 MSPS is not evaluated by this model (it folds at {{fact:out_rate_msps}} MSPS only).
- **PA keying.** The firmware keys the PA with the ramp ({{fact:pa_f0}} kHz). The harmonics land in the IF band: {{fact:pa_step_dbm_w}} dBm
  worst at {{fact:pa_f_w_khz}} kHz. The supply pins swing past their recommended ranges: U22's input to {{fact:rail_hi_wt}} V (top
  {{fact:rail_rmax}} V), the PA to {{fact:pa_hi_wt}} V (top {{fact:pa_rmax}} V), the mixer {{fact:mixer_lo_wt}} to {{fact:mixer_hi_max}} V (the worst of the three cases: {{fact:mixer_hi_max_case}}; range
  {{fact:mixer_rmin}} to {{fact:mixer_rmax}} V). Typical, every node is inside.
- **Clock.** The bead FB1 is worth {{fact:clk_nobead_db}} dB; {{fact:clk_asb_uv}} microvolts reach Y2 and U6. How the oscillator responds to
  supply noise is unpublished: not checked yet.
- **FB4.** The bead resonates with its capacitors ({{fact:fb4_peak}} dB at {{fact:fb4_f}} kHz) but not in the tone band
  ({{fact:fb4_band}} dB); the schematic's original part does the same. No swap gains.
- **VCO supply and mixer pull-ups.** {{fact:vco_dbm_w}} and {{fact:mixer_dbm_w}} dBm worst: both below the reference floor.

![The supply paths and their findings](build/supply_tree.png)

# 2. Method

Each evaluation runs alone (README.md): the sources (the buck ripple), the paths (a nodal solve of each network at every corner, with
LTspice as the second method), the effects, the PA load step and the options. Capacitors are derated for DC bias from their vendor curves,
beads use their vendor models, regulators their datasheet curves. {{fact:ncorner_total}} corners were solved over six paths. No anchor is a
measurement of this board; the bring-up list names the readings that settle each.

# 3. Results

## 3.1 Sources

![Ripple at the bucks](build/m_sources.png)

The 5.6 V buck gives {{fact:pp_5V6_w}} mV peak to peak at the worst case, the 3.8 V buck {{fact:pp_3V8_w}} mV and the 1.0 V buck
{{fact:pp_1V0_w}} mV; the three tones add to {{fact:pp12_w}} mV peak to peak at the 12 V input. That figure is ana-01's: it counts the
converters' local capacitors only, so it is a bound, and the node model of this analysis (every capacitor the netlist puts on the 12 V net)
gives {{fact:tune_vnode_w}} mV at its worst tone. The fold-back of the 1.0 V buck moves its tone to
{{fact:fold_f_lo}} to {{fact:fold_f_hi}} MHz.

## 3.2 Paths

![Transfer to each tap](build/m_paths.png)

{{table:taps.csv}}

{{table:beads.csv}}

## 3.3 Effects

![Margin under the reference floor](build/m_effects.png)

{{table:effects.csv}}

## 3.4 Load step

![Voltage at each node](build/m_loadstep.png)

{{table:loadstep.csv}}

Why a local-temperature figure can equal or sit below the worst-over-tolerance figure, and what was fixed. For the static rails the worst case puts every
part at the ends of the ambient range and the local case puts each at its own self-heated temperature, inside that range: the mixer supply top is
{{fact:mixer_hi_w}} V worst (U22 in dropout) and {{fact:mixer_hi_wt}} V with the local temperature (U22 regulating), so the local value is the lower
there; where the corner is the same the two are equal. For the levels in dBm the cause was the choice of the worst, a defect now fixed: a ripple that
enters after the mixer (the mixer pull-ups, the ADC and IF amplifier supplies) is a fixed voltage at the ADC, which refers to the antenna port largest at the
LOW gain, but the first version took the HIGH gain and chose the worst tone by dBFS, so the pull-ups' "worst" in dBm fell below their typical
({{fact:mixer_dbm_typ}} dBm). The worst cases now evaluate both ends of the gain, choose the tone by dBm (the level the checks compare) and refer the full
scale at the folded output frequency; the worst is never below the typical in dBm (`check` of effects.py).

## 3.5 Options (evaluated, not applied)

![The options](build/m_options.png)

{{table:clock.csv}}

# 4. What this analysis cannot show

The buck loop stability and the real step response; the oscillator's and the buffer's dynamic supply sensitivity; the converter's supply
rejection; the PA's current at the required power and its edge time; the bead's impedance at load current; the 12 V reflection of the
PA step. Each is a row of `docs/findings.md` that names the bench reading.

# 5. Reproducing

`./run tools/build_report.py analysis/35_supply_noise` builds this report and the deck from the stored results; README.md names the
command that reruns the models.
