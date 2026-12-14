---
title: "RF chain of the FMCW3 2-RX radar board: TX, LO and receive levels to the mixer output, with corners"
---

# Survey

The survey comes first (`docs/goals/analysis.md`, "Survey first, then deep dives"): every part, rail and net of the RF
chain, read from the netlist, in one row of `coverage.yaml`, each with its method, its typical and worst result with the
corner, its limit or reference and its status. The subject is the TX, RX and mixer sheets with the RF, LO, bias and supply
nets of their parts: the VCO, the star splitter and the PLL input, the TX pad, the PA with its supplies, enable and detector,
the coupler Z1 with its load, the TX port, the LO pad, route and balun, both receive chains (connector, LNA with its supply
and enable, DC blocks, gain block with its choke and supply, balun) and the mixer with its supply, bias pin and IF outputs.
{{fact:survey_parts}} parts and {{fact:survey_nets}} nets are in {{fact:survey_rows}} rows; {{fact:survey_excluded}} items
are excluded (the PLL loop, which the phase-noise analysis owns). {{fact:survey_simulated}} rows are simulated,
{{fact:survey_behavioural}} behavioural, {{fact:survey_calculated}} calculated, {{fact:survey_datasheet}} judged from the
datasheet and {{fact:survey_not_evaluated}} not evaluated; {{fact:survey_flagged}} rows are flagged.

The survey's models: `survey_cascade.py`, the whole chain as one S-parameter network across 5.4 to 6.0 GHz (vendor files
for the PA, the gain blocks and the baluns; Z1 from the openEMS run; every route as its segments of analysis 18; the VCO,
the pads, the LNAs, the mixer ports and the PLL pin behavioural from their sheets), so the mismatch between stages is in it
and the unknown reflections are searched over every phase; `bias_dc.py` with `bias_dc_sim.py`, every bias network as a DC
operating point in LTspice and by hand; `coupler_lines.py`, Z1 by a second method (a 2D field solve of its cross-section
and a coupled-line model). Their varied factors are the rows of the one corner table, `data/corners.yaml`. The survey
cascade is the model of record for the TX power, the LO drive, the PLL input and the receive front end; the older evaluations
below are the second method (the matched dB cascade and the single-purpose models): they keep the corner breakdowns and fill
the rows where their result is the row's.

{{table:coverage_counts.csv}}

{{table:coverage_excluded.csv}}

{{table:coverage.csv}}

## What the survey flags

{{table:coverage_flags.csv}}

# 1. Summary

This report checks the RF chain of the 2-RX board (`kicad/`) from the VCO to the mixer output: the TX power at the
antenna port, the LO drive at the mixer, the level at the PLL input, the receive gain and noise figure to the mixer output,
and the margin of every receive stage to the TX leakage. Every check gives its typical value and its worst case over the
datasheets' minimum and maximum and the ambient of {{fact:t_cold}} to {{fact:t_hot}} C, and is judged at the worst case.
Levels are quoted no more finely than their uncertainty (the typical TX power is uncertain by +-{{fact:tx_unc}} dB over the
typicals that are themselves uncertain, and may be up to {{fact:tx_unc_table}} dB higher on the PA's table gain). The 1-RX board is shelved and is not covered. Nothing under `kicad/` was changed: a change a check
wants is a row of `docs/findings.md` with its options, and the choice is yours.

**The answer.** The chain works at the typical case except for TX power, which is short even there, and four of its
quantities rest on something the board does not pin down. The levels below are the full-chain network cascade
(`survey_cascade.py`, the model of record since the audit of 2026-12-12: every mismatch between stages solved, the PA on its
S-parameter file, Z1 the openEMS run with 35 um copper), judged over the requirement band 5.6 to 5.9 GHz; the matched dB
cascade of the stage table is its second method (the corner breakdowns below and the tests).

- **TX power (R16).** {{fact:tx_typ}} dBm typical at 25 C against the {{fact:tx_req}} dBm requirement: a margin of
  {{fact:tx_margin_typ}} dB, uncertain by +-{{fact:tx_unc}} dB. On the PA's table gain it would be {{fact:tx_table}} dBm: that
  {{fact:tx_unc_table}} dB is the one-sided part of the typical's uncertainty. With every stage at its datasheet minimum it is {{fact:tx_min25}} dBm, and hot
  ({{fact:tx_clamp}} C local) {{fact:tx_temp_low}} dBm, {{fact:tx_margin_hot}} dB short (the matched cascade). With every
  extreme at once and every reflection at its worst phase it is {{fact:tx_worst_amb}} dBm at {{fact:t_hot}} C and
  {{fact:tx_worst}} dBm at {{fact:tx_clamp}} C local, {{fact:tx_margin_worst}} dB short. Gap.
- **Overload (R4).** At the {{fact:iso_placeholder}} dB TX-to-RX isolation placeholder the gain block U9 compresses first:
  {{fact:u9_m_typ}} dB inside its 1 dB point typical, {{fact:u9_m_worst}} dB at the worst case. A 3 dB margin needs
  {{fact:iso_typ}} dB of isolation typical and at least {{fact:iso_worst}} dB at the worst case ({{fact:iso_derived}} dB with the
  mixer's lowest derived 1 dB point). The worst case has the splitter bound driving the PA past compression, taken at its
  typical 1 dB output point; the PA's saturated power is unpublished, so it is a lower bound. Gap.
- **Splitter (R5, R10).** The arm into the PLL input has no termination and the PLL's input impedance is unpublished: the TX
  arm spans {{fact:split_tx_lo}} to {{fact:split_tx_hi}} dB (matched {{fact:split_typ}} dB). In the network cascade, with
  every other extreme at once and the VCO, PLL-pin and mixer reflections at every phase, the LO at the mixer spans
  {{fact:lo_worst}} to {{fact:lo_bound_high_cold}} dBm (the top {{fact:lo_high_label}}) and the PLL input {{fact:rfin_worst}}
  to {{fact:rfin_bound_high}} dBm. The PLL input's worst case (the VCO minimum at the
  {{fact:tx_clamp}} C local temperature) is {{fact:rfin_worst_margin}} dB against its {{fact:rfin_min}} dBm minimum
  ({{fact:rfin_worst_amb_margin}} dB at {{fact:t_hot}} C): {{fact:rfin_worst_verdict}} of +-{{fact:lo_unc}} dB. A 51 ohm
  shunt narrows the TX arm only for a high-impedance pin and drops the PLL input to {{fact:rfin_term_typ}} dBm typical, so
  it is no fix: the decision is to measure the pin.
- **LO drive (R6, R18, R19).** The coupler Z1, solved with openEMS with its 35 um copper, couples {{fact:z1_cpl}} dB at
  5.8 GHz ({{fact:z1_second}} dB by the 2D solve; {{fact:z1_thin}} dB with zero-thickness copper), not the
  {{fact:z1_nominal}} dB of its footprint name: the LO is {{fact:lo_typ}} dBm typical (it was {{fact:lo_15db_typ}} dBm with
  15 dB). In the matched cascade it is {{fact:lo_low}} dBm with every stage at its datasheet minimum at 25 C,
  {{fact:lo_low_hot}} dBm at {{fact:t_hot}} C and {{fact:lo_low_local}} dBm at the local temperature clamped at
  {{fact:tx_clamp}} C, under the mixer's {{fact:lo_min}} dBm minimum already at 25 C. With every extreme at once and every
  reflection at its worst phase it is {{fact:lo_worst_amb}} dBm at {{fact:t_hot}} C and {{fact:lo_worst}} dBm at
  {{fact:tx_clamp}} C local: {{fact:lo_worst_margin}} dB at the worst case. At the maximums, cold, the cascade gives
  {{fact:lo_bound_high_cold}} dBm against the +{{fact:lo_max}} dBm maximum: {{fact:lo_high_words}}. The LO also moves with
  the load on the TX port (R18). Gap (the low end).
- **Mixer bias (R8, R11, R12).** The IF outputs are pulled up through 49.9 ohm and sit at {{fact:mix_dc_typ}} V typical
  against the {{fact:mix_dc_min}} V the datasheet asks; the mixer's gain, noise figure and compression are bounds read from
  its curves. Decision needed.
- **PA pin 9 (R1).** Confirmed: no supply feed; both Qorvo evaluation boards feed it. Decision needed.
- **Antenna ports (R14).** No ESD part and no DC return; the LNAs are rated {{fact:esd_lna_v}} V (human body model).
  Decision needed.
- **Harmonics (R9, R17).** The VCO's harmonics reach the TX port at {{fact:h2_dbc}} dBc and {{fact:h3_dbc}} dBc at most; the
  PA's own harmonics are unpublished. Not checked yet.

The receive path has {{fact:rx_gain_typ}} dB of gain to the mixer output ({{fact:rx_gain_lo}} to {{fact:rx_gain_hi}} dB over
the cases) and a noise figure of {{fact:rx_nf_typ}} dB typical with the front-end noise of both sidebands counted (up to
{{fact:rx_nf_hi}} dB); counted once it would be {{fact:rx_nf_single}} dB. The front end to the mixer pins is the network's,
{{fact:rx_fe_gain}} dB with a noise figure of {{fact:rx_fe_nf}} dB ({{fact:rx_fe_nf_worst}} dB at the worst case, the route
ahead of the LNA included); the mixer core is `rx_path.py`'s. These take the mixer's datasheet figures at LO
{{fact:rx_lo_assumed}} dBm: they hold for an LO within its {{fact:lo_min}} to +{{fact:lo_max}} dBm range and are unspecified at
the worst-case LO ({{fact:lo_worst}} dBm; {{fact:rx_lo_worst_nb}} dBm in the matched cascade), the LO Gap above.

# 2. How it was checked

Six evaluations, each a script of `analysis/33_rf_chain` that reads the netlist (through the chain files, which a test holds
against `kicad/fmcw3.kicad_sch`), the stage table of datasheet figures with their pages, and the target set. One command
reruns them in order, the stage-table loop to its fixed point: `./run --native python3 analysis/33_rf_chain/run.py`.

1. **Stage table** (`build_stages.py`, `level_plan.py`): typical, minimum and maximum of every gain, noise figure and 1 dB
   point; a cascade in dB node by node for the TX, LO, PLL and receive paths.
2. **Splitter** (`splitter.py`): a nodal solve of the three-resistor star with a reflection at each port, every phase.
3. **Coupler** (`coupler_geometry.py`, `coupler_sim.py`, `coupler.py`): an openEMS field solve of Z1 as placed on the
   board, four microstrip ports, bare at three mesh steps and with two mask thicknesses.
4. **Receive path** (`rx_path.py`): gain and noise figure to the mixer output with both sidebands; the mixer's DC point.
5. **Overload** (`overload.py`): the TX leakage against every receive stage; ESD and DC return at the antenna ports.
6. **TX** (`tx.py`): power at the antenna port in six cases with the temperature curves, and the five
   non-typical ones again with the splitter bound; harmonics; the PA's pin 9.

**Status rule.** Meets: inside the limit at the worst case. Marginal: inside 3 dB of it. Gap: outside it at the worst
case. Decision needed: the answer is a choice. Not checked yet: a number is missing.

**Corners.** Typical at 25 C; the datasheet minimum and maximum of each stage; the ambient {{fact:t_cold}} to {{fact:t_hot}}
C, and each part's local temperature clamped at its rating ({{fact:tx_clamp}} C for the PA's curves); the splitter bound on
top of each of these. Every extreme is taken at once for each check, so a worst case is a bound, not a distribution. Each
check reports three cases: typical; the worst over tolerance, the splitter bound and the ambient; and the worst with the
local temperature on top. The supply enters the TX worst case only through the PA's compression row (its 1 dB point at the
4.05 V dip of the supply-noise analysis, behavioural: the sheet has no curve against the supply); the levels themselves are
the 5 V figures.

![The RF chain with its levels and the rows of the bottom line](build/rf_chain.png){width=100%}

# 3. TX power at the antenna port

{{table:tx_cases.csv}}

The typical {{fact:tx_typ}} dBm is the network on the PA's S-parameter file; the table gain gives {{fact:tx_table}} dBm, a
one-sided uncertainty of {{fact:tx_unc_table}} dB beside the +-{{fact:tx_unc}} dB of the uncertain typicals. The table below
is the matched cascade (the second method, on the table gain; on the PA's graph gain it gives {{fact:tx_graph}} dBm). On the datasheet's typical curve the PA's gain falls from {{fact:pa_gain_graph}} dB at
25 C to {{fact:pa_gain_curve_hot}} dB at {{fact:tx_clamp}} C (R16), so a hot unit is short even with typical parts; a minimum unit
({{fact:pa_gain_min}} dB at 25 C) falls the same way to {{fact:pa_gain_hot}} dB at {{fact:tx_clamp}} C. At the maximum corner the PA
reaches its 1 dB point and the port sees {{fact:tx_tol_high}} dBm ({{fact:tx_max_w}} W). With the splitter bound on the
maximum the cascade gives a linear {{fact:tx_bound_high_lin}} dBm, but the PA is then {{fact:tx_bound_high_past}} dB past its 1 dB
input point and compresses first. A compressed PA still delivers at least its 1 dB output power, so the port gets at least
{{fact:tx_at_pa_p1db_lo}} dBm ({{fact:tx_at_pa_p1db_lo}} to {{fact:tx_at_pa_p1db_hi}} dBm at the PA's minimum and typical 1 dB
point): those rows meet the minimum requirement, with the exact level unsettled, and the low end sets the result. The PA input is at
most {{fact:pa_in_worst}} dBm (the maximum corner with the splitter bound; the pad ahead of the PA is linear, so this level holds
even where the PA compresses), {{fact:pa_abs_margin}} dB under its +5 dBm maximum.

![Power at the TX antenna port in each case](build/tx_cases.png){width=70%}

# 4. LO drive, the coupler Z1 and the PLL input

{{table:coupler_spots.csv}}

Z1 couples {{fact:z1_band_lo}} to {{fact:z1_band_hi}} dB over 5.6 to 5.9 GHz with its 35 um copper (bare, as built: the
board opens the solder mask over all of it), with {{fact:z1_mesh}} dB of mesh spread; its directivity is about
{{fact:z1_dir}} dB. The second method, a 2D solve of the cross-section with a coupled-line model, gives {{fact:z1_second}}
dB. The table below is the zero-thickness run of the first analysis (its mask cases: under 30 um of mask
{{fact:z1_mask_thick}} dB); the copper strengthens the coupling by about 2.8 dB. The run with the ground pour as drawn put a
resonance on the coupled port and is not taken (R19). In the zero-thickness run the coupled power reaches the LO pad
{{fact:z1_drop}} dB below the PA output (coupling with {{fact:line_loss}} dB of line loss, then {{fact:lo_route}} dB of route
and vias), {{fact:z1_vs_name}} dB lower than the 15 dB the plan assumed.

{{table:levels_deck.csv}}

![LO at the mixer at each corner](build/lo.png){width=70%}

The PLL input is {{fact:rfin_typ}} dBm typical, {{fact:rfin_low}} dBm at the VCO minimum at 25 C, {{fact:rfin_low_hot}} dBm at
{{fact:t_hot}} C and {{fact:rfin_low_local}} dBm at {{fact:tx_clamp}} C (the VCO's power falls with temperature) against
{{fact:rfin_min}} to {{fact:rfin_max}} dBm (the matched cascade; the splitter bound takes it to {{fact:rfin_bound_low}} dBm at
25 C). In the network with every reflection at its worst phase it is {{fact:rfin_worst_amb}} dBm at {{fact:t_hot}} C and
{{fact:rfin_worst}} dBm at {{fact:tx_clamp}} C: {{fact:rfin_worst_margin}}
dB at the worst case, {{fact:rfin_worst_verdict}} (+-{{fact:lo_unc}} dB). With the PA off the LO is at most
{{fact:lo_off}} dBm (the PA's off-state gain is unpublished), so the mixer has no LO between ramps.

![TX arm and PLL input with and without a 51 ohm shunt](build/split_options.png){width=70%}

# 5. Receive path to the mixer output

{{table:rx_cases.csv}}

The noise figure counts the front end's noise at both the signal and the image sideband of the mixer
(F = 2 F_fe + (F_mixer - 2) / G_fe), {{fact:rx_bsb_add}} dB above the single count at the typical case. The gain blocks run at
{{fact:gb_pin_lo}} to {{fact:gb_pin_hi}} V, below their 3.0 V minimum at the low end; the sheet's curves give
{{fact:gb_dgain}} dB of gain there (R13). The mixer outputs sit at {{fact:mix_dc_typ}} V typical ({{fact:mix_dc_lo}} V at the
lowest 5 V) against {{fact:mix_dc_min}} V; the pull-ups dissipate at most {{fact:pullup_mw}} mW against {{fact:pullup_rating_mw}} mW.
Both figures count the mixer's own 100 ohm loads to the supply (its datasheet, p24), which share the {{fact:leg_ma}} mA leg current; the
model's pull-up-alone rows leave those loads out, a case the datasheet rules out, and are not used. The IF
network sees a {{fact:thev_ohm}} ohm differential source. Every gain and noise figure here, and in the handover, is at the
mixer's LO of {{fact:rx_lo_assumed}} dBm (its Table 1); below its {{fact:lo_min}} dBm minimum, where the worst-case LO lies,
the datasheet gives none and none is assumed (`rx_path.json` handover `lo_assumption`).

![DC at the mixer IF outputs](build/mixer_dc.png){width=70%}

# 6. Overload and the antenna ports

The leakage at the antenna port is {{fact:leak_typ}} dBm typical and at least {{fact:leak_high}} dBm at the worst case. That
worst case takes the highest TX power over the ambient, the maxima at {{fact:ov_tx_max_t}} C, with the splitter bound of R5:
the PA is then {{fact:ov_bound_pa_past}} dB past its 1 dB input point, and a compressed PA delivers at least its 1 dB output
power. Its saturated power, the true maximum, is unpublished, so the PA output is taken at its typical 1 dB output point
({{fact:ov_pa_out_high}} dBm, the highest the datasheet supports; {{fact:ov_tx_high}} dBm at the port, against
{{fact:ov_tx_nb}} dBm without the bound). The worst leakage, the isolation it asks for and the attenuation below are therefore
lower bounds; the PA's saturated power, or the TX power measured with the PLL arm open on the bench, settles them. The LNA's
absolute maximum (+{{fact:lna_absmax}} dBm) is reached at {{fact:att_absmax}} dB of attenuation between the TX port and a
receive port at the highest TX power: the bring-up rule is a rated 50 ohm load (at least {{fact:tx_load_w}} W) on the TX port
before the PA is enabled, and no antenna with less than {{fact:att_absmax_m}} dB of attenuation (that point with the
{{fact:ov_margin}} dB margin) on a powered board.

![Isolation for a 3 dB margin](build/iso.png){width=70%}

The antenna ports hold no DC return and no ESD part. As what-ifs (the project sets no ESD level), a {{fact:esd_kv}} kV contact
discharge is {{fact:esd_ratio}} times the LNA's {{fact:esd_lna_v}} V rating. A shorted quarter-wave stub of
{{fact:stub_mm}} mm costs {{fact:stub_loss}} dB, a 22 nH shunt inductor {{fact:l22_loss}} dB, a 0.1 pF diode
{{fact:c01_loss}} dB.

![Loss of the shunt options at the antenna ports](build/esd_options.png){width=70%}

# 7. Harmonics and pin 9

Through the PA's published roll-off the VCO's second and third harmonics ({{fact:h2_vco}} and {{fact:h3_vco}} dBc at the VCO)
reach the TX port at {{fact:h2_dbc}} and {{fact:h3_dbc}} dBc at most. The PA's own harmonics, its gain above 7.8 GHz and the
passives' loss above the band are unpublished. A filter footprint belongs between Z1 and the TX port, where the LO is not
affected; each dB of its passband loss comes off a TX power with {{fact:filter_budget}} dB to spare.

![Filter rejection for candidate limits](build/harm_filter.png){width=70%}

Pin 9 of the PA sits on its own net (`{{fact:pin9_net}}`) with its decoupling only; both evaluation schematics wire it to the
third-stage supply.

# 8. Handover to the IF and phase-noise analyses

{{table:handover.csv}}

The data files are the `handover` blocks of `rx_path.json` (gain and noise figure to the mixer output and the Thevenin source)
and `overload.json` (leakage level and delay, with their bounds: the lowest and highest TX power over {{fact:t_cold}} to
{{fact:t_hot}} C, {{fact:ho_tx_low}} and {{fact:ho_tx_high}} dBm, with the receive gains of the same direction). The high end
includes the splitter bound with the PA at its typical 1 dB output point (a lower bound, as in section 6). The low end is over
the ambient and without the splitter bound: the PA at its clamped local temperature ({{fact:tx_temp_low}} dBm) and the bound
(down to {{fact:tx_worst}} dBm) would take it lower. The delay is assumed ({{fact:delay_lo}} to {{fact:delay_hi}}
ns, {{fact:delay_typ}} ns typical).

# 9. Findings

{{table:findings.csv}}

# 10. The simulated passive parts

Six LTspice benches model the passive parts at 5.8 GHz (`sim/passives.net` and `sim/passives.asc`, the same circuit; a test
compares them). Each is a 1 V AC source behind 50 ohm, the part and 50 ohm loads. The bench names stand for these parts of
the schematic: `dc18` the 18 pF DC blocks C42 and C46 (C52 and C55 on receive sheet 2), `dc10` the 10 pF DC blocks C300, C11
and C109 to C112 (C113 and C114), `sh05` the 0.5 pF shunt C48 (C57), `chk99` the choke L1 (L3), `split` the star R9, R11 and
R12, `pad3` the pad U12 and `pad6` the LO pad U3. L2 (L4) is listed for the record and is not simulated.

![TX sheet: the splitter, pads and DC blocks the benches stand for](build/m_sch_p1.png){width=100%}

![Receive sheet 1: the shunt, choke and DC blocks](build/m_sch_p2.png){width=100%}

![Mixer sheet: the 10 pF DC blocks of the RF and LO inputs](build/m_sch_p3.png){width=100%}

{{table:passives_deck.csv}}

# 11. What this report does not cover

The IF stage, the ADC and the range figure; phase noise; trace impedance and the solder mask openings; any change to the
schematic or the layout. No quantity here is measured on the board: the bring-up list names the readings that settle each
open item.

# 12. How to reproduce

```
./run --native python3 analysis/33_rf_chain/run.py          # every model, to the loop's fixed point
./run --native python3 analysis/33_rf_chain/run.py --check  # the committed data against the models, nothing written
./run tools/build_report.py analysis/33_rf_chain            # this report and the deck
```

The runbook (`analysis/33_rf_chain/README.md`) gives the command of each evaluation, the what-if runs (`run.py --set`) and
where the outputs land.
