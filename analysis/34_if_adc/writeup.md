---
title: "IF chain and ADC of the FMCW3 2-RX radar board: response, noise, aliasing, headroom and range"
---

# Survey

The survey comes first (`docs/goals/analysis.md`, "Survey first, then deep dives"): every part, rail and net of the IF
amplifier and converter sheets, with their supplies, reference, clock, control and data nets up to the FPGA pins, read from
the netlist, in one row of `coverage.yaml`, each with its method, its typical and worst result with the corner, its limit or
reference and its status. The subject: the mixer's IF outputs into the network, the IF filter, DC blocks and gain network of
both channels, the amplifier U45 with its supply and bias, the anti-alias network and the converter's input pins, the
converter U8 with its supply U39, OVDD, references, SENSE and MODE straps, the clock and its MUX link, the enables and
shutdowns, the data bus and the overflow outputs, and the bridged jumpers with their probe pads. The clock source and its
jitter (ana-06) and the FPGA's timing (ana-07) are outside it; the levels at the converter's pins are in.
{{fact:survey_parts}} parts and {{fact:survey_nets}} nets are in {{fact:survey_rows}} rows; {{fact:survey_excluded}} items
are excluded. {{fact:survey_simulated}} rows are simulated, {{fact:survey_behavioural}} behavioural,
{{fact:survey_calculated}} calculated, {{fact:survey_datasheet}} judged from the datasheet and
{{fact:survey_not_evaluated}} not evaluated; {{fact:survey_flagged}} rows are flagged.

The survey's models: `large_signal.py`, the IF chain in LTspice with the vendor LT6232 model at large signal (a +18 and a
+32 dBFS tone with U45 at its highest rail, the converter's inputs judged against VDD + 0.3 V on the 3V0 rail U8 is on),
at the start of every ramp of the as-built chirp (the TX leakage restarts with a step that the 15 kHz high-pass passes at
the full passband gain: {{fact:sv_restart_dbfs}} dBFS at the worst case and the 40 dB placeholder isolation, and only
{{fact:sv_restart_typ}} of {{fact:sv_restart_n}} samples of a ramp free of it even at the typical case), and both channels
with every part drawn inside its tolerance (phase difference up to {{fact:sv_match2}} degrees at 2 MHz, bound
{{fact:sv_match_bound}}); `survey.py`, the rails at each part from the power analysis, U39's dropout, the straps, the logic
levels into and out of the converter, U45's input range and its local temperature ({{fact:sv_u45_t}} C typical,
{{fact:sv_u45_tw}} C worst, against its 0 to 70 C grade), and the probe pads; and the evaluations below where their result is
the row's. Their factors are the rows of the one corner table, `data/corners.yaml`. The receive and TX figures are the RF
analysis's survey cascade of record (`rf_inputs.py`); {{fact:sv_hr_inh}} of the {{fact:sv_hr_spread}} dB headroom spread is
inherited from it. The worst noise figure with the lowest-gain corner's own IF noise is {{fact:sv_nf_lo}} dB (stage 2).

{{table:coverage_counts.csv}}

{{table:coverage.csv}}

## What the survey flags

{{table:coverage_flags.csv}}

# 1. Summary

This report checks the receive path of the 2-RX board (`kicad/`) from the mixer output to the decimated samples: the IF
response, the noise of the IF amplifier and the converter against the mixer's, what aliases into the output band, the
headroom at the converter, the range the thermal floor allows for the required chirp, and every part, rail and pin level of
the survey. Every check gives its typical value and its worst case over tolerance, supply and the ambient of
{{fact:t_cold}} to {{fact:t_hot}} C, and is judged at the worst case. The passives of the network take their own local
temperature, clamped at their ratings, in the third case. U45's figures are its sheet's inside its 0 to 70 C grade: the
third case holds them at 70 C, and U45's own temperature, far above that, is the thermal item below, not a corner. The 1-RX
board is shelved and is not covered. Nothing under `kicad/` was changed: a change a check wants is a row of
`docs/findings.md` with its options, and the choice is yours.

**The answer.** The survey's {{fact:survey_rows}} rows give {{fact:survey_gap}} Gap and {{fact:survey_marginal}} Marginal
(the bottom line of the deck has one item per row, in the same count). The decimator, the output rate and the folded floor
miss the requirements; the leakage step at each ramp start, the near-target headroom, the overdrive of the converter's
inputs and the clock and enable levels exceed the converter's limits; U45, U8 and U39 run above their grades. The headroom
and leakage verdicts are conditional on two placeholders of the target set (the {{fact:iso_ph}} dB isolation and a one
square metre target at {{fact:hr_range}} m); the range rests on three more and on a range requirement that is not set.

- **Decimator (REQ-10, I1).** The firmware's {{fact:asb_taps}}-tap filter (decimate {{fact:asb_dec}}) rejects
  {{fact:asb_rej}} dB over its image bands where {{fact:need_nc}} dB is needed at {{fact:fs_req}} MSPS. Its integrated floor
  is {{fact:excess_typ}} dB (typical) to {{fact:excess_wt}} dB (worst) above a band-limited decimator at the same rate. A
  {{fact:cand_taps}}-tap low-pass gives {{fact:cand_rej}} dB with {{fact:cand_ripple}} dB ripple. Gap.
- **Output rate (REQ-03, N3).** {{fact:fs_asb}} MSPS as built, {{fact:fs_req}} required. Gap.
- **IF flatness (REQ-02).** The spread over the band is {{fact:flat_typ}} dB typical and {{fact:flat_lo}} dB at the low
  corner against {{fact:flat_lim}} dB peak to peak. Gap; the shape can be equalised in firmware, the corner spread cannot.
- **Ramp-start step (I9).** At the {{fact:iso_ph}} dB placeholder the TX leakage restarts each ramp with a step that passes
  the high-pass at full gain: {{fact:sv_restart_typ_dbfs}} dBFS typical, {{fact:sv_restart_dbfs}} dBFS worst, and only
  {{fact:sv_restart_typ}} of {{fact:sv_restart_n}} samples of a ramp are clean typical (none at the worst). The step needs
  {{fact:iso_step}} dB of isolation to stay under full scale; the firmware would still discard {{fact:disc_typ}} to
  {{fact:disc_w}} samples. The steady tone is the smaller case: {{fact:leak_typ}} dBFS at the corner table's typical delay of
  {{fact:leak_dly_typ}} ns, {{fact:leak10_typ}} dBFS at the {{fact:leak_dly_w}} ns case and {{fact:leak_wt}} dBFS worst (the
  search lands on {{fact:leak_dly_w}} ns), needing {{fact:isoneed_typ}} to {{fact:isoneed_wt}} dB. Two Gaps.
- **Headroom (I9).** A one square metre target at {{fact:hr_range}} m has {{fact:hr10_typ}} dB of headroom typical and
  {{fact:hr10_wt}} dB at the worst case ({{fact:fs_unc}} dB of uncertainty from the converter's full-scale tolerance). Gap,
  conditional on the placeholders.
- **Converter inputs (I12, N4, N5, I13).** Under overdrive U45 drives the analog inputs to {{fact:od_pin}} V against
  {{fact:od_lim}} V (VDD + 0.3 V on 3V0 at its lowest). The clock and the enables, driven at 3V3D, are {{fact:lg_m}} V
  over the same limit at the steady worst. OVDD keeps {{fact:ovdd_m}} V to its maximum (Marginal). Three Gaps and a Marginal.
- **Temperatures (T2, T7).** U45 sits at a board-local {{fact:u45_tl}} C typical and {{fact:u45_tlw}} C worst against its
  {{fact:u45_rate}} C grade; with its own dissipation the junction is about {{fact:u45_tj}} to {{fact:u45_tjw}} C. U8 reaches
  {{fact:u8_tlw}} C and U39 {{fact:u39_tlw}} C at the worst. U45's supply keeps {{fact:va_m}} V over its minimum (Marginal).
  A Gap and a Marginal.
- **Settling (I6).** At an assumed {{fact:ron_high}} ohm sampling switch the residual is {{fact:settle_r200}} LSB against
  {{fact:settle_lim}} LSB. Gap, resting on the assumption.
- **Noise (I3).** The receive noise figure at 100 kHz is {{fact:nf100_typ}} dB typical and {{fact:nf100_wt}} dB worst (the
  mixer chain alone {{fact:nfc_typ}} and {{fact:nfc_wt}} dB); about one decibel of uncertainty. Information.
- **Range (I10).** With the placeholders the band-limited decimator allows {{fact:rg_b5_typ}} m typical and
  {{fact:rg_b5_wt}} m worst (plus or minus {{fact:rg_unc}} m); no range requirement is set. Decision needed.
- **Open.** The buck tone at {{fact:buck_lo}} to {{fact:buck_hi}} MHz is in the output band at both rates (I8); its amplitude
  is the supply-spur analysis's. Not checked yet.

The as-built decimator's stop-band rejection is a property of the firmware's coefficients and its decimation ratio alone, so it is the
same in all three cases (no temperature enters it).

Within the converter's range (the high end with the feedback resistor at its local temperature is {{fact:cm_hi_wt}} V): the common mode is {{fact:cm_lo}} to {{fact:cm_hi}} V against {{fact:cm_lim_lo}} to
{{fact:cm_lim_hi}} V, and the IF band is under the Nyquist frequency at the required rate.

![The receive path with its findings](build/if_chain.png)

# 2. Method

Each evaluation runs alone (README.md): the IF model (LTspice AC and noise of the netlist's parts, a nodal solve as the second
method, every tolerance sign combination searched), the noise sums, the decimator study from the firmware's coefficient file
(commit {{fact:fw_commit}}), the radar equation for the range, the headroom at full scale, and the options. The model is checked
against the nodal solve to {{fact:model_vs_analytic}} dB to 1 MHz and {{fact:model_vs_analytic_max}} dB to the goal band edge.
No anchor is a measurement of this board; the bring-up list names the readings that settle each.

# 3. Results

## 3.1 IF response

{{table:gain.csv}}

![Gain against frequency](build/m_gain.png)

The two right-hand columns put each passive of the network at its own local temperature (the hot end clamped at the part's rated
maximum, as the power analysis's temperature audit gives it) with its temperature coefficient on top of the tolerance; at
100 kHz the gain spans {{fact:g100_wtlo}} to {{fact:g100_wthi}} dB against {{fact:g100_lo}} to {{fact:g100_hi}} dB at the ambient ends.
The amplifier's figures are its sheet's inside its 0 to 70 C grade (held at 70 C here; its own temperature is the thermal item). The headroom, noise and range rows of the third case use these corners as well: the highest-gain curve
for the full-scale level and the mixer's noise at the pins, the lowest-gain curve for the ADC's noise referred to the mixer output, and the
lowest-gain curve for the lower edge of the range window. The analytic shift of each corner against its ambient-end value is added to the
simulated corner curves. The IF stage's own noise density is the simulated worst corner's in both worst cases (its passives' thermal noise at
their local temperature is not recomputed; against the mixer's and the amplifier's noise this is a small term, and it is stated as a limit).

Corners at {{fact:f3lo}} kHz and {{fact:f3hi}} MHz. Over the band the gain stays within two decibels only to
{{fact:within_typ}} MHz typical ({{fact:within_lo}} kHz at the low corner).

## 3.2 Noise

{{table:floors.csv}}

![The floor for each decimator](build/m_floors.png)

The same floors as a density at 100 kHz at the decimator output, by source, in dBFS per hertz (typical
{{fact:dens_typ}} and worst {{fact:dens_w}} dBFS/Hz band-limited at the required rate; {{fact:dens_asb_typ}} and
{{fact:dens_asb_w}} dBFS/Hz with the as-built filter):

{{table:floors_density.csv}}

At the mixer's reference the sources are {{fact:mix_nv}} nV per root hertz (mixer chain, {{fact:mix_nv_lo}} to
{{fact:mix_nv_hi}} over the corners), {{fact:if_nv}} nV (IF stage) and {{fact:adc_nv}} nV (converter). The fold factor of the
as-built filter is {{fact:fold100}} dB at 100 kHz and {{fact:fold900}} dB at 900 kHz.

## 3.3 Range

{{table:ranges.csv}}

![Range against ramp time](build/m_range.png)

Losses: Hann window {{fact:loss_hann}} dB and scalloping {{fact:loss_scal}} dB ({{fact:loss_tot}} dB in all); atmosphere and
polarisation are taken as zero. Phase noise on the leakage is not in the floor: the phase-noise analysis adds it.

## 3.4 Aliasing and the decimator

{{table:filters.csv}}

![Stop band against the requirement](build/m_alias.png)

{{table:tones.csv}}

## 3.5 Headroom

{{table:headroom.csv}}

![Headroom against range](build/m_headroom.png)

## 3.6 Options (evaluated, not applied)

{{table:options.csv}}

![The options against the as-built row](build/m_options.png)

Scaling the IF network impedance to {{fact:k_imp}} lowers the worst noise figure at 100 kHz by {{fact:imp_nf_w}} dB, costs
{{fact:imp_gain}} dB of gain and moves full scale at the antenna port by {{fact:imp_fs}} dB. Doubling the gain costs
{{fact:g2_fs}} dB of headroom for {{fact:g2_nf_w}} dB of noise figure. The alias capacitors and inductors steepen the roll-off
({{fact:cf2_ro}} dB against {{fact:ob_ro}} dB at the band edge) and worsen the flatness; the decimator is the place for alias
rejection.

# 4. What this analysis cannot show

The converter's sampling switch and its charge state (bench or vendor); the mixer's DC offset and LO self-mixing product
(bench); compression ahead of the converter (the RF chain analysis); channel gain mismatch beyond the corner spread;
the buck tone's amplitude (supply-spur analysis); the amplifier's gain-bandwidth at 3.3 V and the inductors' value against
temperature and current (not on their sheets). Each is a row of `docs/findings.md`.

# 5. Reproducing

`./run tools/build_report.py analysis/34_if_adc` builds this report and the deck from the stored results; README.md
(step nine of the directive) names the command that reruns the models.
