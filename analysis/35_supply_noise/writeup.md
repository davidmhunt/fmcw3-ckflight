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

**The answer.** The VCO supply and the mixer pull-ups are far under the floor. Three effects are above it at the worst case, and the
supply pins of the PA step are outside their recommended ranges; the clock supply cannot be judged on published data.

- **Tune line.** The buck tones on the 12 V node ({{fact:tune_vnode_w}} mV at the worst tone, every capacitor of the netlist on the net)
  pass U21 ({{fact:tune_u21_w}} dB) and reach the tune-line amplifier U7, whose own supply rejection is only {{fact:tune_u7_w}} dB at the
  worst tone: {{fact:tune_v_mv}} mV of ripple on the 10 V rail, a modulation index of {{fact:tune_beta}} and a spur of
  {{fact:tune_dbm_w}} dBm at the antenna port, {{fact:margin_tune_w}} dB above the floor ({{fact:margin_tune_typ}} dB typical), with
  an uncertainty of {{fact:unc_tune}} dB. If the layout isolates the converters' local capacitors from the rest of the node the spur is
  {{fact:tune_bound_dbm_w}} dBm ({{fact:tune_bound_above}} dB higher; an upper bound, index {{fact:tune_bound_beta}}). Gap. A
  filter on the 10 V pin of U7 is the real option; the LP2985A-10 is {{fact:lp_delta}} dB worse.
- **ADC supply.** {{fact:adc_dbm_w}} dBm worst, {{fact:adc_dbm_typ}} dBm typical, with {{fact:adc_credit}} dB of supply rejection credited
  (the converter's sheet gives none): a bound. Gap at the worst case.
- **IF amplifier supply.** {{fact:ifamp_dbm_w}} dBm worst, {{fact:ifamp_dbm_typ}} dBm typical: {{fact:margin_ifamp_w}} dB under the floor at the worst case.
- **PA keying.** The firmware keys the PA with the ramp ({{fact:pa_f0}} kHz). The harmonics land in the IF band: {{fact:pa_step_dbm_w}} dBm
  worst at {{fact:pa_f_w_khz}} kHz. The supply pins swing past their recommended ranges: U22's input to {{fact:rail_hi_wt}} V (top
  {{fact:rail_rmax}} V), the PA to {{fact:pa_hi_wt}} V (top {{fact:pa_rmax}} V), the mixer {{fact:mixer_lo_wt}} to {{fact:mixer_hi_wt}} V (range
  {{fact:mixer_rmin}} to {{fact:mixer_rmax}} V). Typical, every node is inside.
- **Clock.** The bead FB1 is worth {{fact:clk_nobead_db}} dB; {{fact:clk_asb_uv}} microvolts reach Y2 and U6. How the oscillator responds to
  supply noise is unpublished: not checked yet.
- **FB4.** The bead resonates with its capacitors ({{fact:fb4_peak}} dB at {{fact:fb4_f}} kHz) but not in the tone band
  ({{fact:fb4_band}} dB); the schematic's original part does the same. No swap gains.
- **VCO supply and mixer pull-ups.** {{fact:vco_dbm_w}} and {{fact:mixer_dbm_w}} dBm worst: they meet.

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
{{fact:pp_1V0_w}} mV; the three tones add to {{fact:pp12_w}} mV at the 12 V input. The fold-back of the 1.0 V buck moves its tone to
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
