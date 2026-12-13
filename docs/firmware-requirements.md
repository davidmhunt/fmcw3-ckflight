# Firmware requirements: what the 2-RX board needs from the FPGA firmware

Written by the analyses of goal `analysis`; this file is the list handed to the firmware repo
(`davidmhunt/fmcw3-ckflight-fw`, read only here). Each row names the firmware file, line and commit it
replaces: all line numbers are those of the checkout `runs/fnd-01/fw` at commit
`cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5` (the commit of `docs/firmware-asbuilt.md`). Nothing here is
applied; the user decides. Source of the numbers: `analysis/34_if_adc/decimator.py` (file
`analysis/34_if_adc/sim/decimator.json`; `./run --native python3 analysis/34_if_adc/decimator.py --show`).

## 1. The decimation filter (REQ-10, finding I1; ana-04 step 4)

### What it must do

The ADC runs at 40 MSPS and the FIR core decimates by an integer. Everything between the output
band and 20 MHz folds into 0 to `if_max_hz` unless the filter removes it.

| Quantity | Value | Source |
| --- | --- | --- |
| Pass band | 20 kHz to `if_max_hz` = 2 MHz (goal 3 MHz), flat within the filter's share of the limit: +-0.25 dB of the +-1 dB `if_flatness_db` | limits `if_flatness_db`; the analog response takes the rest (step 5) |
| Output rate | 5 MSPS (decimation 8); goal 8 MSPS (decimation 5) | limits `adc_sample_rate_min_hz`, `decimation_ratio_max` |
| Stop-band edge | 3 MHz at 5 MSPS (5 MHz at 8 MSPS): output rate less `if_max_hz` | limit `alias_stopband_edge_hz` |
| Stop-band rejection, as the limit is set (flat, no credit for the analog roll-off) | at least 17.6 dB at 5 MSPS (15.2 dB at 8 MSPS) from the edge to 20 MHz | limit `alias_rejection_db`: the 7 (4) image strips cost at most 0.5 dB of noise figure |
| Stop-band rejection with credit for the analog roll-off | 9.9 dB typical, 6.6 dB at the worst tolerance corner at 5 MSPS (7.9 and 4.9 dB at 8 MSPS) | the image bands carry 6 to 12 dB less noise density than the band (the analog gain falls 7.6 dB by 2 MHz and keeps falling); the ADC's flat noise is kept in |
| Design margin used here | 3 dB over the limit, i.e. at least 20.6 dB at 5 MSPS | `decimator.py` `MARGIN_DB` |

The requirement to put in the firmware is the **limit's** figure (17.6 dB flat), not the credited one:
the credit rests on the analog gain corners and on the ADC noise being flat, and the margin of the
limit is small cost.

### The as-built filter fails it

`fir_hpf_400khz_gain16.coe` (121 taps, a high-pass, flat 1 to 20 MHz) has **no stop band**: its
rejection against the limit is -3.2 dB (the image bands are 3 dB louder than the band's mean).
Referred to the ADC input, the noise it folds into 20 kHz to 1 MHz costs **17.5 dB (typical) and
14.9 dB (worst tolerance case)** over an ideal band-limited decimator at the same 2 MSPS, 25 to 28 dB at
20 kHz (it also attenuates the wanted band: its gain at 100 kHz is 19 dB below its pass band). The
number agrees with `analysis/34_if_adc/sim/noise.json` (step 2) to 0.1 dB. Finding I1 is confirmed.

### Candidates checked

All at the worst case; "excess noise" is the integrated folded noise over an ideal band-limited
decimator (20 kHz to `if_max_hz`); the allowance is 0.5 dB.

| Filter | Rate | Taps | Stop band (min, edge to 20 MHz) | Pass band | Excess noise, typ / worst | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| `fir_hpf_400khz_gain16.coe` (as built) | 2 MSPS | 121 | -3.2 dB | high-pass, 3 dB up at 1 MHz | 17.5 / 14.9 dB | fails |
| firmware repo `fir20.coe` (low-pass, 120 taps), at the rate it was made for | 2 MSPS | 120 | 40.5 dB beyond 2 MHz; 8.4 dB at the 1 MHz edge | 9 dB down at 1 MHz (-3 dB near 0.9 MHz) | 0.12 / 0.12 dB (2.5 dB at 990 kHz) | alias-free but not flat; right for 2 MSPS, not for the required band |
| `fir20.coe` at the required 5 MSPS (decimation 8) | 5 MSPS | 120 | 37.5 dB | 62 dB down at 2 MHz (-3 dB near 0.9 MHz) | 14.1 / 11.0 dB (referred to the input; the band is in its stop band) | fails: its pass band ends near 0.9 MHz, short of the 2 MHz band |
| candidate, `analysis/34_if_adc/data/fir_lp_5msps_x8.coe` | 5 MSPS | 59 | 21.0 dB (50.7 to 60.1 dB in bands 2 to 4) | +-0.23 dB, 0.34 dB down at 2 MHz | 0.0006 / 0.0003 dB | meets |
| candidate, `analysis/34_if_adc/data/fir_lp_8msps_x5.coe` | 8 MSPS | 31 | 20.7 dB (42.7 dB in band 2) | +-0.25 dB, 0.37 dB down at 3 MHz | 0.0007 / 0.0004 dB | meets |

The candidate is a symmetric least-squares low-pass (linear phase), unit gain at DC, designed at the
40 MHz input rate with its coefficients rounded to 16 bits as the core holds them
(`Coefficient_Width` 16); the quoted rejection is that of the rounded set. It is a design to show the
requirement is reachable with a short filter (59 taps is 8 multipliers per path at decimation 8), not a
proposal: the firmware owner may use `fir_generator.py` (the same Hamming-window design as the file it
made, with `FILTER_TYPE = "lowpass"`) if it meets the table above. A stop band deeper than 21 dB costs only taps,
since the noise cost at 21 dB is already under 0.001 dB with the analog credit.

The candidate has **no high-pass**. The as-built 400 kHz corner shapes the range response and removes
close-in leakage and the DC offset; whether any high-pass is wanted, and where, is the usable-window
question of step 3 and of the headroom check of step 5 (the strongest close-in return and the TX leakage
against full scale). A band-pass is the same low-pass cascaded with the high-pass of
`fir_generator.py` `FILTER_TYPE = "highpass"`; its corner is the user's choice.

### What changes in the firmware (files at `cb7f097`)

| File and line | As built | Needed |
| --- | --- | --- |
| `FMCW3.srcs/sources_1/ip/fir_compiler_0/fir_compiler_0.xci` line 15 | `Coefficient_File` `fir_hpf_400khz_gain16.coe` | a coefficient file meeting the table above (candidate `fir_lp_5msps_x8.coe`) |
| same, line 21 | `Decimation_Rate` 20 | 8 (5 for the 8 MSPS goal) |
| same, lines 31 and 32 | `Sample_Frequency` 40.0, `Clock_Frequency` 40 | unchanged |
| same, line 35 | `Coefficient_Width` 16 | unchanged (the stop band above is for 16-bit coefficients) |
| `FMCW3.srcs/sources_1/new/adc.vhd` lines 123 to 138 (count to 19 at line 130) | the FIR-off valid pulse every 20 clocks | every 8 clocks (count to 7), so the bypass keeps the same rate as the filter |
| `adc.vhd` lines 103 to 121 | two instances, one per channel | unchanged |
| `fir_generator.py` lines 9 to 22 | `highpass`, 121 taps, 400 kHz, gain 16 | the design of the new file |
| `FMCW3_record.py` lines 32 and 33 (host) | 2 MHz, 200 samples per chirp | the new rate (5 MHz, 500 samples for a 100 us ramp); the stream rate is ana-07's |

With the FIR switched off (`FIR_ENABLE = 0`) the output is the raw sample every 20 clocks: no anti-alias
filtering at any rate, so the filter must stay enabled in use.

## 2. Where the buck switching tone lands

The three bucks (U17 to U19, LMR51420 Y variant) switch at 1.1 MHz typical, 0.95 to 1.25 MHz over the
part's spread (ti-lmr51420 p5). The ADC samples whatever of it reaches the IF input; the amplitude is
ana-05's (supply-borne spurs). Here: where the tone lands, how much analog gain it sees, and what the
decimator does to it. "Rel." is the filter's gain at the tone against its gain at the frequency it lands
on, i.e. how much louder or quieter than a signal of equal amplitude there.

| Tone | Analog gain (re 100 kHz, highest corner) | 2 MSPS as built: lands, rel. | 5 MSPS candidate: lands, rel. | 8 MSPS candidate: lands, rel. |
| --- | --- | --- | --- | --- |
| 1.10 MHz (typ) | -0.7 dB | 0.90 MHz, 0 dB | 1.10 MHz, 0 dB | 1.10 MHz, 0 dB |
| 0.95 MHz (fsw min) | -0.2 dB | 0.95 MHz, 0 dB | 0.95 MHz, 0 dB | 0.95 MHz, 0 dB |
| 1.25 MHz (fsw max) | -1.3 dB | 0.75 MHz, +1 dB | 1.25 MHz, 0 dB | 1.25 MHz, 0 dB |
| 2nd harmonic 2.2 MHz | -7.3 dB | 0.20 MHz, +14 dB | 2.20 MHz (above the 2 MHz band), 0 dB | 2.20 MHz, 0 dB |
| 3rd harmonic 3.3 MHz | -14.6 dB | 0.70 MHz, +1 dB | 1.70 MHz in band, -52 dB | 3.30 MHz (above the 3 MHz band), 0 dB |
| 4th harmonic 4.4 MHz | -20.9 dB | 0.40 MHz, +6 dB | 0.60 MHz in band, -45 dB | 3.60 MHz, -11 dB |

- **As built (finding I1):** the fundamental folds to 0.90 MHz, and the harmonics land at 0.2 to 0.7 MHz
  with the as-built high-pass passing them 1 to 14 dB louder than a signal at those frequencies, since
  the filter is a high-pass and the landing frequencies are in its attenuated region.
- **At 5 and 8 MSPS the fundamental is inside the band and no decimator can remove it.** It is at
  0.95 to 1.25 MHz, inside 20 kHz to 2 MHz, with the analog gain within 1.3 dB of the pass band: only
  the supply (ana-05: where the tone enters), the layout, or a notch in the analog response can lower it. The
  2nd harmonic (1.9 to 2.5 MHz) sits at the band top. The candidate removes the 3rd and 4th
  harmonics that fold in, by 41 to 71 dB.
- **Fold-back case (ana-01, finding P1):** U17 (1.0 V, on-time 62 to 76 ns against the sheet's 70 ns
  typical minimum) folds back above 11.1 V (worst case) to 13.1 V (typical): a unit whose frequency is
  high (up to 1.25 MHz) cannot keep its on-time and its frequency drops to Vout / (Vin tON_MIN). At 12.6 V
  that is 1.113 to 1.174 MHz (1.143 MHz at the typical output), inside the sheet's own 0.95 to 1.25 MHz
  range: the tone is not at a new place, it is at 1.11 to 1.17 MHz instead of up to 1.25 MHz, and moves
  with the input voltage (1.143 MHz falls 23 kHz for a 2 % rise of Vin). At 5 MSPS it lands where it is, 1.11 to
  1.17 MHz, its 3rd harmonic at 1.66 to 1.48 MHz: both in band. As built at 2 MSPS the fundamental lands at
  0.83 to 0.89 MHz and the 3rd harmonic at 0.48 to 0.66 MHz. The deepest fold-back of the sheet (down to
  133 kHz at a low input voltage, p13, a minimum-off-time effect) is not reached at an input of 11.4 to 12.6 V.
- The tone amplitude is not computed here: a level against the range-bin noise floor needs the
  supply-to-input transfer (ana-05) and the spur criterion (limits `spur_limit_dbm`, open).

## 2a. The TX-leakage step at each ramp start and the FIR's output word (ana-04 audit; findings I9, I14)

Proposals, none applied; the user decides. Source: `analysis/34_if_adc/restart_options.py`
(`sim/restart_options.json`; `./run --native python3 analysis/34_if_adc/restart_options.py --show`) and
`analysis/34_if_adc/survey.py` (`sim/survey.json`, `fir_words`).

The PA is off in the 10 us gap (PA mode 1), so the leakage restarts with a step at every ramp; the 15 kHz
DC blocks pass it at the full gain. At the placeholder isolation of 40 dB it reaches +32 dBFS at the worst
case (+16.5 typical) and no sample of the 200 of a ramp is clean; at the 72.5 dB that keeps it under full
scale the transient still spans 73 (typical) to 110 (worst) output samples after the FIR.

| File and line | As built | Proposed | What it buys and costs |
| --- | --- | --- | --- |
| `FMCW3.srcs/sources_1/new/control.vhd` lines 273 to 306 (samples stored while the ramp runs) | every output sample of the ramp stored | discard the first N samples of each ramp (a counter from the ramp start), N set by the host | at 72.5 dB isolation: N = 73 typical, 110 worst (after the FIR); SNR 2.0 and 3.5 dB lower (fewer samples integrated) and the as-built range resolution 0.30 and 0.42 m instead of 0.19 m (less of the 800 MHz sweep kept); at 40 dB nothing usable is left (150 and 187) |
| `control.vhd` lines 248 to 259 (`CTRL_IGNORE_FIRST_RAMP`) | the first ramp after configuration discarded | unchanged | it does not cover the step of every later ramp |
| `FMCW3_record.py` line 41 (host) and `control.vhd` lines 313 to 317 | PA mode 1: PA on during the ramp, off in the gap | not proposed: the PA on through the gap moves the step to the frequency return (+26 to +35 dBFS linear at the worst case under both readings of the ADF4158 ramp delay) | no gain |
| `fir_compiler_0.xci` line 43 (`Output_Width` 16; `C_ACCUM_PATH_WIDTHS` 32) | the top 16 of 32 accumulator bits: an output step of 32 input codes, 2 converter LSBs | `Output_Width` 20 (or a lower output tap of the accumulator) | the rounding noise raises the as-built output floor by 4.2 dB typical and 2.7 dB worst (finding I14); the 16-bit word has 30 dB of unused headroom at full scale |

## 3. What this analysis cannot show

- The effect of removing the high-pass on the strongest returns and on the TX leakage at the ADC
  (headroom, step 5), and the corner the user wants (step 3).
- The 16-bit coefficient and data-width effects of the new rate in the FIR core (rounding noise, word growth,
  resources of the XC7A100T): the figures above are the filter's response, not a synthesis result.
  A Vivado compile of the candidate settles it.
- The sheet's minimum on-time has no spread (70 ns typical only), so the fold-back frequency has the
  uncertainty of that figure.
