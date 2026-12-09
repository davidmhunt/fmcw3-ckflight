---
title: "RF level plan of the FMCW radar boards: power, noise figure and margin from the VCO to the ADC (rf-01)"
---

# 1. Answer first

This report traces the RF chain of both boards from the netlist, puts a power level at every node at 5.8 GHz, cascades the noise figure and finds the margin of every stage to its limit. **Target set used: `{{fact:target_set}}`** ({{fact:target_desc}}); the report rebuilds for another set with `--targets NAME`. Nothing under `kicad/` or `kicad-1rx/` was changed, and every finding applies to **both boards** unless it says otherwise (the TX, LO and PLL feed are shared; the 1-RX has one receive path, TDK baluns, AD9237 and LT6231).

- **Typical levels work.** TX {{fact:tx_typ}} dBm at the SMA ({{fact:tx_short}} dB under the {{fact:tx_target}} dBm target), LO {{fact:lo_typ}} dBm at the ADL5802 pins (allowed {{fact:lo_min}} to +{{fact:lo_max}} dBm), ADF4158 RFIN {{fact:pll_typ}} dBm (allowed {{fact:pll_min}} to {{fact:pll_max}} dBm). No stage is past its 1 dB point at the typical corner.
- **{{fact:n_fail}} checks fail:** {{fact:fail_list}}. The ADF4158 phase detector runs at {{fact:pfd_mhz}} MHz against a {{fact:pfd_limit}} MHz datasheet maximum ({{fact:pfd_over}} MHz over); and with the PA off the LO falls to at most {{fact:lo_off}} dBm, {{fact:lo_off_short}} dB under the mixer minimum. The **LO-drive check is {{fact:lo_status}}** overall (PA on: typical {{fact:lo_typ_status}}, high corner {{fact:lo_high_status}}; PA off: {{fact:lo_off_status}}).
- **The RX compression check is {{fact:leak_status}}.** On TX leakage at {{fact:iso}} dB isolation the gain block U9 (U13) has {{fact:leak_margin}} dB to its 1 dB point; {{fact:iso_need}} dB of isolation gives 3 dB. The ADC has {{fact:adc_strong_margin}} dB to full scale on a strong target.
- **Range.** The IF band supports about {{fact:r_nyq}} m (output Nyquist {{fact:nyq}} MHz), not the {{fact:range_target}} m performance target (an assumed value). The range for 1 m2 at {{fact:snr_detect}} dB SNR is {{fact:range_as_built}} m as built on the 2-RX and {{fact:range_as_built_1}} m on the 1-RX, and {{fact:range_ideal_filter}} m and {{fact:range_ideal_filter_1}} m with an ideal decimation filter.
- **{{fact:n_findings}} findings** ({{fact:n_high}} high, {{fact:n_medium}} medium, {{fact:n_low}} low risk) are in section 6, kept apart from **{{fact:n_decisions}} decisions with recommendations** in section 8.

**What you do next:** decide the seven items of section 8 (the PLL reference divider and the maximum-range target first) and fetch the vendor files named in decision 7. Nothing here is a schematic or layout change.

# 2. Target set, assumptions and rules

{{targets}}

{{table:assumptions.csv}}

Level conventions (`level_plan.py`, checked by hand-worked tests): levels are small-signal running power; the margin to compression is the stage's input 1 dB point minus its input level (the output 1 dB point minus its gain plus 1 dB); a margin below 0 dB is a **fail**, below {{fact:margin_ok}} dB **marginal**, otherwise **pass**; a check with corners takes the worst corner and reports the typical one. The noise figure is the Friis cascade; a matched passive at 290 K has a noise figure equal to its loss. **Risk rule for the findings:** high is a datasheet limit exceeded in an ordinary operating mode; medium is a margin under 3 dB or a result that rests on an assumed target or an unconfirmed firmware fact; low is a model gap or a labelling difference.

# 3. The chain traced from the netlist, with levels

The chain was traced from `kicad-cli sch export netlist` of both boards (`chain.yaml` for the 2-RX board, `chain_1rx.yaml` for the 1-RX board); `tests/test_level_plan.py` checks every refdes, value, MPN, pin and net, and that each path hands its output net to the next stage. Parts: VCO U10, splitter R9 R11 R12, pad U12 (YAT-3A+), DC block C300, PA U14 (QPA9501TR13), coupler Z1, SMA U15, LO pad U3 (PAT1220-C-6DB), baluns U26 U27 U28, LNAs U11 U16, gain blocks U9 U13, mixer U29 (ADL5802), IF amplifier U45 (LT6232 on the 2-RX, LT6231 on the 1-RX), ADC U8 (AD9238BSTZ-65 on the 2-RX as applied by par-16, AD9237BCPZ-40 on the 1-RX).

![The 2-RX chain with the typical level at each node](build/block_diagram.png)

The sheets analysed (exported with `kicad-cli sch export pdf` and rendered with Ghostscript, as in analyses 13 and 19; no SVG rasteriser is in the tool image), with the refdes boxed:

![Sheet tx: VCO U10, splitter R9 R11 R12, pad U12, C300, PA U14, coupler Z1, SMA U15, LO pad U3, termination R17. Nets: Net-(U10-RFOUT), Net-(R11-Pad2), Net-(U12-RF-IN), Net-(U12-RF-OUT), Net-(U14-RFIN), Net-(U14-RFOUT), Net-(U15-Pad1), Net-(U3-Pad2), /LO](build/sch_tx_pa.png)

![Sheet tx: ADF4158 U1, DC block C11, bypass C8, splitter arm R12. Nets: Net-(C11-Pad1), Net-(U1-RFINA), Net-(U1-RFINB)](build/sch_tx_pll.png)

![Sheet rx1: antenna P1, shunt C48, LNA U11, DC block C46, gain block U9 with choke L1, DC block C42. Nets: Net-(U11-RF_IN), Net-(U11-RF_OUT), Net-(U9-RFIN), Net-(U9-RFOUT), /RF1](build/sch_rx1.png)

![Sheet mixer, 2-RX: baluns U26 U27 U28, DC blocks C109 to C114, mixer U29. Nets: /LO, /RF1, /RF2, Net-(U26-OUTP), Net-(U29-LOIP), Net-(U29-RF2+)](build/sch_mixer_2rx.png)

![Sheet mixer, 1-RX: TDK baluns U26 U27 (U28 not fitted), DC blocks, mixer U29](build/sch_mixer_1rx.png)

![Sheet opamp_amp: IF filter L12 L13 C13 C9 C16 and amplifier U45 with R26 R28 R29 R30 C33 C34. Nets: /mixer/IF2+, /mixer/IF2-, Net-(C9-Pad1), /ADC2+](build/sch_if.png)

Sheet pages used: {{fact:crop_sheets}}.

# 4. The level table

Every row of `stages.csv` carries its datasheet, page and condition (or S-parameter file) at 5.8 GHz or the nearest frequency stated; the tables below are read from `levels.csv` (the full per-scenario table, all corners, both boards).

**TX, LO and PLL feed (2-RX; the 1-RX differs only by the LO balun loss).**

{{table:levels_txlo.csv}}

At the SMA the typical TX power is {{fact:tx_typ}} dBm ({{fact:tx_low}} dBm at the low corner, {{fact:tx_high}} dBm at the high corner: VCO minimum power and PA gain 29.5 dB, against PA gain 36 dB). The PA drive is {{fact:pa_in}} dBm and its output {{fact:pa_out}} dBm; its margin to the 1 dB point is {{fact:pa_m_typ}} dB typical and {{fact:pa_m_high}} dB at the high corner.

**Receive path 1 (2-RX; chain 2 is identical).**

{{table:levels_rx.csv}}

The leakage is {{fact:leak_ant}} dBm at the antenna port at {{fact:iso}} dB isolation; a {{fact:rcs_strong}} m2 target at {{fact:range_strong}} m gives {{fact:strong_ant}} dBm. The RF noise figure is {{fact:nf_mix_in}} dB to the mixer input and {{fact:nf_mix_out}} dB to the mixer output (RF gain {{fact:rf_gain}} dB before the mixer). The IF stage is derived, not measured: the ADL5802 IF output is open collector and its datasheet figures are into 200 ohm, while the board has 49.9 ohm pull-ups (see Known gaps).

# 5. Margins and checks

![Margin of every check, both boards](build/margins.png)

{{table:checks.csv}}

**LO drive at the ADL5802** is {{fact:lo_status}}: {{fact:lo_typ}} dBm typical ({{fact:lo_typ_status}}), {{fact:lo_low}} dBm at the low corner ({{fact:lo_low_status}}), {{fact:lo_high}} dBm at the high corner ({{fact:lo_high_status}}, {{fact:lo_high_margin}} dB under +{{fact:lo_max}} dBm), against the datasheet range {{fact:lo_min}} to +{{fact:lo_max}} dBm (`adi-adl5802-datasheet` p3). The 1-RX board gets {{fact:lo_typ_1}} dBm typical and {{fact:lo_high_1}} dBm at the high corner (the TDK balun loss is the 0.8 dB maximum). With the PA off the bound is {{fact:lo_off}} dBm ({{fact:lo_off_status}}): the PA through gain is taken as 0 dB, the best case, because the QPA9501 off-state isolation is not in its datasheet.

**RX compression** is {{fact:leak_status}} on leakage: U9 has {{fact:leak_margin}} dB (the LNA U11 has more), the mixer input is {{fact:leak_mixer}} dBm. On a strong target the stage margin is {{fact:strong_margin}} dB ({{fact:strong_status}}). The 1-RX board has the same margin ({{fact:leak_margin_1}} dB): the gain block and the LNA are the same parts.

**ADF4158.** RFIN is {{fact:pll_typ}} dBm typical and {{fact:pll_low}} dBm at the low corner ({{fact:pll_low_margin}} dB over the {{fact:pll_min}} dBm minimum), so the check is {{fact:pll_status}} overall. The phase detector: the datasheet maximum is {{fact:pfd_limit}} MHz (`adi-adf4158-datasheet` p4 Table 1; p25 says the phase detector cannot run above it because of the speed of the sigma-delta circuit). The firmware (`FMCW3_App/src/helloworld.c`, `FREQ_REF` {{fact:pfd_ref}} MHz, R counter 1, comment "max pfd is 32mhz") runs {{fact:pfd_mhz}} MHz: {{fact:pfd_status}}, {{fact:pfd_over}} MHz over. **Option for the open decision:** R counter {{fact:pfd_r_new}} gives {{fact:pfd_new}} MHz with N {{fact:pfd_n_now}} to {{fact:pfd_n_new}}; the in-band phase noise rises by {{fact:pfd_pn}} dB and the loop gain falls to {{fact:pfd_loop}} at the same charge pump current ({{fact:pfd_icp_now}} mA now, {{fact:pfd_icp_max}} mA maximum, so {{fact:pfd_icp_need}} mA would be needed: the loop filter changes, for sim-03); the firmware must change `FREQ_PFD` and the R field of R2 together.

**IF beat frequency.** The chirp slope is {{fact:slope}} GHz/s ({{fact:chirp_bw}} MHz in {{fact:chirp_ms}} ms). A {{fact:range_target}} m target beats at {{fact:beat_target}} MHz. The firmware runs the ADC at 40 MSPS and decimates by 20 to 2 MSPS, so the output carries {{fact:nyq}} MHz ({{fact:r_nyq}} m); the analog IF falls 3 dB at {{fact:if_hi}} kHz ({{fact:r_analog}} m) with a passband gain of {{fact:if_gain}} dB (low corner {{fact:if_lo}} kHz); the 400 kHz firmware high-pass puts its edge at {{fact:r_hpf}} m and its 3 dB corner (computed from the coefficient file) at {{fact:fir_corner}} kHz ({{fact:r_fir}} m); the ADC Nyquist (20 MHz) is far above all of these. The check is **{{fact:beat_status}}** against the target of {{fact:range_target}} m (the target is assumed).

![IF response and firmware filter against beat frequency and range](build/ifband.png)

**Sensitivity and range** (radar equation at {{fact:tx_typ}} dBm, antenna gain {{fact:ant_gain}} dBi each, {{fact:rcs}} m2, {{fact:snr_detect}} dB SNR, 1 kHz bin): the noise floor is {{fact:floor_rf_only}} dBm for the RF chain alone (range {{fact:range_rf_only}} m), {{fact:floor_ideal_filter}} dBm with the IF amplifier and ADC and an ideal decimation filter ({{fact:range_ideal_filter}} m), and {{fact:floor_as_built}} dBm if the 121-tap FIR is the only filter ({{fact:range_as_built}} m). The noise figure is {{fact:nf_ideal}} dB (ideal filter) and {{fact:nf_built}} dB as built on the 2-RX; the FIR is a high-pass with no anti-alias action, so it folds the ADC noise {{fact:fold_adc}} times into the 1 MHz output band. This rests on the survey showing no other filter in the FPGA design.

# 6. Findings ranked by risk

Findings only: what the level plan found, with where and the evidence. Recommendations are in section 8.

{{table:findings.csv}}

{{fact:findings_md}}

# 7. The 1-RX board against the 2-RX board

{{table:compare.csv}}

The 1-RX board changes the receive side only: one chain (P1, U11, U9, U27), the TDK HHM1907B1 balun in place of the Johanson part (datasheet numbers only: insertion loss 0.8 dB maximum, `tdk-hhm1907b1-datasheet` p3), the AD9237BCPZ-40 and the LT6231. TX, LO and PLL feed are shared, so decisions 1, 2 and 6 apply to both without change. The AD9237 is the noisier ADC, so the as-built noise figure and range are worse ({{fact:nf_built_1}} dB, {{fact:range_as_built_1}} m).

# 8. Open decisions and recommendations

{{fact:decisions_md}}

**Your next actions:** decide items 1 to 6; fetch the vendor files of item 7 (`docs/user-fetch.md`), after which `./run uv run python analysis/33_rf_chain/build_stages.py` and the rebuild below pick them up.

# 9. Passive checks (step 4)

{{table:passives_deck.csv}}

The 18 pF blocks are {{fact:dc18_loss}} dB and the 10 pF blocks {{fact:dc10_loss}} dB at 5.8 GHz in the conservative stand-in model (a series resonance at {{fact:dc18_srf}} GHz, so inductive above it); against the 0.1 dB assumed in `stages.csv` the extra loss moves the receive noise figure by 0.003 dB. The 0.5 pF shunt C48 (C57) is {{fact:c_eff}} pF effective at 5.8 GHz. The 9.9 nH choke costs {{fact:chk_loss}} dB, the splitter is {{fact:split_s21}} dB per arm at S11 {{fact:split_s11}} dB, the pads {{fact:pad3_s21}} dB and {{fact:pad6_s21}} dB. The six benches are committed as an LTspice netlist and schematic (`sim/passives.net`, `sim/passives.asc`) with a test that both describe the same circuit; open the schematic with `./run --sim-gui ltspice analysis/33_rf_chain/sim/passives.asc`.

# 10. Checks run, how to reproduce, known gaps

- Level model and chain: `./run uv run pytest tests/test_level_plan.py -q`; passive checks: `./run uv run pytest tests/test_passives.py -q`; this report's numbers against the model: `./run uv run pytest tests/test_rf_report.py -q`.
- Rebuild: `./run tools/build_report.py analysis/33_rf_chain` (add `--targets NAME` for another set; the level model is rerun for it and its files go to `build/NAME/`). The runbook with every step, command and input is `analysis/33_rf_chain/README.md`.
- Known gaps: the DC-block loss (0.1 dB each), the 15 dB coupling and 0.5 dB output loss of Z1, the QPA9501 off-state isolation and the VCO maximum power are assumed or unpublished; the TRF37A73 noise figure and OP1dB and the PAT1220 attenuation are read from graphs (+-0.2 to 0.5 dB); the ADL5802 figures are at 5.5 GHz and VSET 4.8 V (the board's VSET bias is R49 2 k, R50 not fitted), and their gain includes a balun and a transformer the board does not have; the IF stage and the ADC noise are derived; the SKY65404, ADL5802 and PAT1220 S-parameter files and the TDK HHM1907B1 file are not on file. The sheet note for U9 on rx1 says IP1dB -3 dBm against the -0.5 dBm read here (finding {{fact:compress_rank}}). The Murata 18 pF file would replace the stand-in model of the DC blocks.
