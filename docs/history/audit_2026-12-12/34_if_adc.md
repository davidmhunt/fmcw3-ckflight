# Audit: analysis/34_if_adc (ana-04), 2026-12-12

Auditor: independent agent, read-only. Sources: the folder's README, writeup.md, review.yaml, deck.yaml, the models, `sim/*.json`,
`build/cases.json`, `tests/test_if_adc.py`, `docs/directives/ana-04.md` (Log), `docs/goals/analysis.md` (Rules), `docs/findings.md`,
`git log -- analysis/34_if_adc`, and a fresh netlist export of `kicad/fmcw3.kicad_sch` (scratchpad, not committed).

## Summary

1. The small-signal work is thorough and right. Both channels are netlist-checked part by part. Channel A runs in LTspice with the vendor op-amp model at 7 corners, and channel B at the typical corner. The headline numbers reproduce by hand from their inputs: headroom -7.8 dB, leakage +18.3 dBFS, range 529/329 m, noise figure 9.7 dB.
2. Large-signal behaviour is not simulated at all. The "3x full scale" transient never clips: the pins swing exactly CM +-1.5 V (`sim/if_chain.json` swing.x3_*). The analysis's own worst cases put +18 to +32 dBFS on the converter, yet nothing shows what the amplifier and the ADC do then: clipping, recovery, or pins above the ADC's VDD + 0.3 V.
3. The leakage result credits the 15.5 kHz high-pass with steady-state rejection of a 0.1 to 3 kHz beat. With the 1 ms sawtooth chirp, that beat makes only 0.1 to 3 cycles per chirp and its phase jumps at every restart. The step passes the high-pass at full passband gain. My estimate of the peak is about +32 dBFS worst for every delay, not +18.3. So the 58 dB isolation figure may be about 14 dB too low.
4. Headroom, leakage and range swing mostly on inputs from ana-03, not on this chain. TX power spans 15.4 to 32.9 dBm and RX gain spans 16.7 to 26.8 dB. In headroom, the IF chain gives 0.9 of the 15.8 dB typical-to-worst spread. These extremes are stacked without saying so, and none of these three headlines states an uncertainty.
5. Within this directive the numbers barely moved between review rounds: 0.2 dB and 4 m, from computing the third case instead of copying it. The order fails the user's rule: there is no whole-board coverage table. The deck goes from a findings map of 6 blocks straight into 30 method slides, and the clock, reference, ADC supply, overflow pins and test pads appear nowhere.

## A. Whole-board coverage

Netlist (sheets `/mixer/`, `/opamp_amp/`, `/fpga/adc/`, `/clock/`). Channel A = RX2 = U29 OP2 -> AINA; channel B = RX1 = U29 OP1 -> AINB.

### A1/A2. Every circuit from the mixer outputs to the FPGA pins

| Circuit (refdes, both channels) | Evaluated? | Method | Second method | In report |
|---|---|---|---|---|
| Mixer IF port as source (U29 OP1+/-, OP2+/-; internal leg R 100 to 137.5 ohm) | yes | Norton model from the sheet (127.5 ohm/leg), corners 100 / 137.5 | none independent (LTspice and nodal share the same source model) | yes (Method 1) |
| Pull-ups R51, R52, R53, R54 (49.9 to 5VF) | yes | LTspice AC/noise + nodal; tolerance group "pull" | nodal | yes |
| 0 ohm links R55 to R58 (in), R41, R42, R63, R64 (out) | yes | modelled as 50 mohm | nodal | crop only |
| LC filter L12 to L15 (2.2 uH), C13, C36 (2.2 nF diff) | yes | LTspice AC/noise, 2^11 x 2 corner search | nodal | yes |
| DC blocks C9, C16, C37, C38 (10 nF) | yes, small-signal | LTspice AC from 1 kHz; analytic below 1 kHz (leakage beats 100 Hz to 3 kHz) | analytic only below 1 kHz | yes |
| U45 LT6232 (quad), Rin R26, R28, R31, R38, Rf R29, R30, R39, R40, Cf C33, C34, C39, C40 | yes | LTspice with the LT6231 model (same die, dual) for AC, noise, .op, transient; nodal with a single-pole amplifier | nodal (gain within 0.08 dB to 1 MHz, 0.44 dB at 3 MHz); nodal noise 10.2 against LTspice 11.5 nV | yes |
| U45 bias: + inputs on /ADC_VCMB (A) and /ADC_VCMA (B, upstream cross), C30, C31, C41, C216, C219, C63 | yes | LTspice .op at VCM 1.475/1.5/1.525 V (ideal source + 4 ohm); hand calculation | hand (`common_mode.hand_pin_cm_v`) | yes (CM 1.48 to 1.63 V); the cross-wiring appears only in code |
| U45 supply 3V3A, C15 (C32 DNP) | partly | supply value in transients (3.185 to 3.487 V); ripple is ana-05 (P34) | - | no |
| U45 stability / phase margin | partly | transient settling only (stated) | none | named as a gap |
| U45 large-signal: clipping, recovery | **no** | the x3 run is linear (pins 0.02 to 3.08 V = CM +-1.5 V, diff peak 3.009 V) | - | wording says "clip level" |
| ADC driver RC: R97 to R100 (49.9), C163, C165, C166, C168 (100 pF to GND), C164, C167 (100 pF diff) | yes | LTspice AC/noise/transient | nodal | yes |
| ADC input sampling network (sheet Fig. 2: 15 ohm, 1 pF, switch, 4 pF) | yes, with an assumed switch R | LTspice switched-load transient, R_on 10/50/200 ohm, keep/reset | none | yes (settling 0.03 to 0.55 LSB, I6) |
| ADC full scale (SENSEA/SENSEB via R93, R20 0 ohm to 3V0: 2 Vpp) | yes | datasheet | - | yes |
| ADC reference REFHA/REFLA/REFHB/REFLB, C217 to C221, C19, C20, C22, C23 | **no** | - (full-scale tolerance of the internal reference not in headroom) | - | no |
| ADC VCM outputs (VCMA, VCMB) | yes | sheet 1.475 to 1.525 V, 4 ohm | - | yes |
| ADC noise | yes | from the sheet's SNR (71.4 typ, 69.6 min) | none | yes |
| ADC supply 3V0 from U39 LP5907-3.0 (C222 to C224, C24, C27, C249) | **wrongly used** | abs max computed with VDD = 2.7 V (sheet min) and with 3V3A min (3.185 V, a rail U8 is not on); the real VDD is 3V0, 2.94 to 3.06 V (`analysis/31_power/rail_voltage.csv` row "ADC 3V0,U39,U8") | - | no (facts computed, not shown) |
| ADC MODE (R91 4.7k / R92 10k from 3V0: 0.68 VDD = two's complement, clock duty stabiliser on) | **no** | - | - | no |
| ADC clock: Y2 40 MHz, U6 PL133-37, R15 33 ohm, CLKA/CLKB; R21 33 ohm to MUX | rate only | 40 MSPS used; jitter left to ana-06 (32_sequencing writeup), timing to ana-07 | - | no |
| ADC multiplexed bus (DB0 to DB11 unconnected, MUX = clock) and data pins to U30 | out of scope (ana-07) | - | - | scope line |
| OFA, OFB overflow pins to U30 C2, M1 | **no** | - | - | no |
| OEA/OEB, SHDNA/SHDNB from U30 | out of scope (ana-07) | - | - | no |
| Test pads via bridged solder jumpers: JP9 to JP12 + U46 to U49 at the mixer outputs, JP5 to JP8 + U2, U5, U31, U34 at the ADC-side outputs | **no** | stubs not modelled (negligible at MHz, but never mentioned) | - | no |
| FPGA decimator (as-built 121-tap FIR, decimate 20) | yes | direct DFT of the coefficient file; fold factor; candidates designed | direct DFT in tests | yes |
| FIR word headroom (12-bit sign-extended to 16 bits, gain 16, 16-bit output, `docs/firmware-asbuilt.md` l.62 to 64) | **no** | - (a full-scale input fills the 16-bit output exactly; worst-case sum of abs(h) is 5.5 dB over the passband gain, my DFT of the .coe) | - | no |
| Noise referred to the output, floors | yes | LTspice IF noise + sheet ADC noise + ana-03 mixer noise, folded at 40 MSPS | nodal noise for the IF stage (1 dB apart) | yes |
| Range | yes | radar equation, analytic | hand radar equation in the test | yes |
| Headroom and leakage | yes, small-signal only | analytic nodal gain x ana-03 gains and TX | LTspice peak gain in a test | yes |
| Channel-to-channel phase mismatch (2-RX) | **no** | - | - | no |

Both channels: every refdes of both channels is netlist-checked (`if_model.CH`, `check_netlist`). The 7 AC corners, the noise corner and all transients run on channel A only. Channel B runs once (typical AC and noise) and agrees to 0.000 dB (`sim/if_chain.json` channel_b_minus_a_db_max = 0.0). That is acceptable, because the two channels have identical values.

### A3. Feasible but not simulated

1. **Large-signal chirp transient (high).** No such run exists. It would use the existing netlists and runner, with a behavioural source for the leakage beat of the sawtooth chirp (`docs/firmware-asbuilt.md` l.88: continuous sawtooth) and the flyback, a compression limit on the mixer output, and clamp diodes to VDD = 3V0 on the ADC pins. It would show the chirp-start peak, U45's saturation and recovery, the DC-block recharge (tau = 1.036 k x 10 nF = 10.4 us), the pin voltage against VDD + 0.3 V, and the part of each chirp that is lost. Effort: medium.
2. **Real overdrive of U45 (high, part of 1).** Rerun `tran_x3_*` at 10x and 40x full scale (the analysis's own +18 and +32 dBFS) at VA max 3.487 V. Then read the pin maximum against 3V0 + 0.3 = 3.24 V (min) and the current through R97/R99 into the ADC clamp, for which P24 notes there is no rating. Effort: small.
3. **Noise of the lowest-gain corner (low).** Only the typical corner and the highest-gain corner (c3) get a `.noise` run. The worst noise figure is the low-gain case, but it takes c3's IF noise, 11.35 nV, which is lower than the typical 11.48 nV (`sim/noise.json` nf_analog). Adding one netlist would fix this. Effort: small.
4. **Loop stability (low).** No AC loop-gain run (Tian or Middlebrook probe) of the inverting stage with Cf 5 pF and the ADC RC load exists. Stability is inferred from settling only. Effort: small.
5. **Options in LTspice (low).** The k = 0.25 impedance option rests on the nodal model, which is 1 dB under LTspice (stated). Effort: small.
6. **Bit-true decimator (low).** Fixed-point FIR with 16-bit output and rounding (FIR rounding noise is stated as not added). Effort: small.
7. **Mixer IF port.** ADI publishes no SPICE model of the ADL5802, so the Norton model is fine. A behavioural compression stage is part of item 1.

### A4. Things on the board in this subject that the analysis never mentions

- The ADC reference pins and their decoupling, and the internal-reference full-scale tolerance in the headroom.
- MODE strap R91/R92: two's complement with the duty-cycle stabiliser. This matches the firmware's "12 bit two's complement" but is not stated.
- Clock jitter: Y2, U6 PL133-37, R15. It is negligible at a 2 MHz IF unless above about 30 ps, but it is never mentioned (32_sequencing gives it to ana-06).
- The OFA/OFB overflow outputs, the board's own clipping detector, wired to the FPGA.
- The bridged solder jumpers JP5 to JP12 and the test pads at the mixer outputs and the amplifier outputs.
- The ADC's real supply, 3V0 from U39. The pin absolute maximum is quoted against VDD = 2.7 V ("exceeded by 0.03 to 0.08 V", directive Log step 5) and against 3V3A min (3.485 V). Both are the wrong reference. With 3V0 (2.94 to 3.06 V) the limit is 3.24 to 3.36 V, and the linear 3.08 V of the x3 run is inside it by 0.16 V.
- Channel-to-channel phase mismatch. By my quick sweep of `if_model.gain` over the 2^11 group corners at 25 C, the phase spread is 2.1 deg at 100 kHz, 10 deg at 1 MHz and 15 deg at 2 MHz. That is a stacked bound with the legs tied. No requirement asks for it, but a 2-RX board should state it.
- U45's local temperature is 142 C typical and 198 C worst (`analysis/31_power/local_temperature.csv`), against its 0 to 70 C grade (finding T2). The writeup says U45 "is clamped at the ambient maximum", so the "worst with the local temperature" case is the ambient case by construction. The report never says that this hides an out-of-rating part, nor does it cite T2.
- The cross-wiring (channel A amplifiers on VCMB, channel B on VCMA) is noted only in a code docstring.

## B. Order of the report

Writeup headings, in order: "1. Summary" (opens with "The answer": Decimator, Output rate, IF flatness, Headroom, Noise, Range, Open; the system figure sits at the end of the summary), "2. Method", "3. Results" (3.1 IF response, 3.2 Noise, 3.3 Range, 3.4 Aliasing and the decimator, 3.5 Headroom, 3.6 Options), "4. What this analysis cannot show", "5. Reproducing". The writeup has no coverage table. It goes straight to the chosen concerns.

Deck slide titles, in order: "Purpose and scope of the IF chain and ADC review", "How it was checked", "System picture: the receive path and its findings", "Corners: what varies and the worst case", "Corners: the anchor each model was compared with", "Methods", then 6 method groups of about 5 slides each ("IF response: what was done" ... "Options: how to run it and view the results"), "Results and decisions", "Bottom line: 4 gaps, 2 decisions, 2 not checked yet", "Bottom line (2 of 2)", "Decisions: options, cost and consequence", item slides, "The rest meets its limits", "Risks and actions", "Backup".

Verdict: partial.
- What is right: a system picture comes early (slide 4).
- What is wrong: the picture is a findings map of 6 blocks (Mixer, IF filter, IF amplifier, ADC, Decimator, Output; `build/if_chain.png`), not a coverage table. It shows no method per block and no status for blocks with no finding. The clock, reference, VCM network, ADC input RC, ADC supply, overflow pins and test pads are absent.
- The status of every check (Bottom line) arrives only after about 34 slides. The bullet on slide 4 points forward to "slide 40".

What to add:
1. A "Coverage" slide and writeup section right after the system picture, with the table of A1/A2 above: block, refdes, method (LTspice / nodal / datasheet / not evaluated), result, status.
2. A one-line status on every block of the system picture, including "not evaluated: large-signal".
3. Keep Methods ahead of the decisions, as the user's rule requires, but put the coverage table and a one-slide verdict before Methods.

## C. Correctness and stability of the numbers

### C1. Headline numbers by hand

| Headline | Inputs | Hand result | Verdict |
|---|---|---|---|
| Headroom -7.8 dB, 1 m^2 at 10 m, worst with local temperature | beat 2 x 10 x 3e11 / c = 20.0 kHz. Pr = 32.86 + 36 + 10log(lambda^2 / ((4pi)^3 R^4)) = 32.86 + 36 - 98.70 = -29.84 dBm. Pfs = 10log(1/(2 x 200)) + 30 - 26.84 - G_IF,hi_wt(20 kHz) = 3.98 - 26.84 - 14.8 = -37.6 dBm (`headroom.json`) | -7.8 dB | reproduces |
| Leakage +18.3 dBFS at 40 dB isolation | leak = 32.86 - 40 = -7.14 dBm. Beat = 3e11 x 10 ns = 3.0 kHz. Pfs(3 kHz) = 3.98 - 26.84 - 2.6 = -25.5 dBm | +18.3 dBFS | reproduces (small-signal steady-state tone; see C2) |
| Range 529 m band-limited, worst with local temperature, 1 ms | TX 15.35 dBm. Pr(529 m) = 51.35 - 98.70 - 40log(52.9) = -116.3 dBm. Floor near 1.06 MHz -162.7 dBm/Hz (`range_model.py --show`). SNR = -116.3 + 162.7 - 30 - 3.18 = 13.2 dB against 13 | 529 m | reproduces |
| Range 329 m as built, worst with local temperature | floor about -153.3 dBm/Hz interpolated at 658 kHz. Pr(329) = -108.0. SNR = 12.1 dB (interpolation error) | about 320 to 330 m | reproduces to within the interpolation |
| Noise figure 9.7 dB at 100 kHz, worst with local temperature | mixer chain 6.185 dB (`rx_path.csv` temp_low, both sidebands). Mixer 12.49, IF 11.35, ADC 8.20 nV at V200 (`noise.json`). 6.185 + 10log(1 + (11.35^2 + 8.20^2)/12.49^2) | 9.72 dB | reproduces |

### C2. Worst-case construction: the known fault patterns

- **Small-signal bound presented where the large-signal case governs (new pattern, the worst one here).** The leakage beat with the target-set chirp is 100 Hz to 3 kHz, which is 0.1 to 3 cycles per 1 ms chirp. Its phase advances 2 pi B tau per chirp and jumps back at each sawtooth restart, so the IF signal steps every chirp. A step passes the 15.5 kHz high-pass at the passband gain. At the worst case the tone level at the passband is -7.14 - (-39.5) = +32.4 dBFS; it is +16.7 dBFS typical (`headroom.json` p_full_scale_dbm at 151953 Hz). A full phase reversal doubles that, adding up to 6 dB. The peak decays with tau about 10.4 us, so it takes about 100 us to fall from +32 dBFS to an LSB. That is roughly 10 % of a 1 ms chirp, and all of the 100 us as-built chirp.
  - The quoted "-11 dBFS at 100 Hz, isolation 29 dB" and "+18.3 dBFS, isolation 58 dB" are therefore steady-state numbers. The chirp-start peak is near the as-built-chirp figure, +32 dBFS, needing about 72 dB.
  - This is my estimate, not a simulation. A transient settles it (A3 item 1).
- **Stacked independent extremes, not stated.** Headroom worst = TX at the PA's typical OP1dB, 32.86 dBm, with the PA driven 6.8 dB past P1dB (`analysis/33_rf_chain/tx.json` bound_tol_high; +8.4 dB over the typical 24.43), + RX gain tol_high (+6.3 dB, 26.84 against 20.50) + IF highest corner (+0.7 to 0.9 dB).
  - Of the 15.8 dB spread between typical (+8.0) and worst (-7.8), 14.7 dB comes from ana-03 inputs.
  - Range worst stacks TX tol_low (15.35 dBm, -9.1 dB), RX low gain and the IF low corner.
  - Neither the deck nor the writeup says these are stacked independent extremes, and neither gives an RSS or a sensitivity.
- **No stated uncertainty on headroom, leakage or range** (Rules: "A headline number states its uncertainty"). Headroom is quoted to 0.1 dB while its own TX input is called "a lower bound on the highest power" (`overload.json` tx_basis). Only the noise figure carries an uncertainty (about 1 dB).
- **"Worst" better than typical.** In both worst cases the IF stage's input-referred noise is 11.35 nV, against 11.48 nV typical (`noise.json` nf_analog). The value comes from the highest-gain corner c3 (`if_cases.py`: noise runs on typ and `hi`), and it uses the low internal leg of 100 ohm, while the noise figure is judged at the low-gain case. The effect is small (about 0.05 dB on the 9.7 dB) but goes in the wrong direction. The writeup calls it "the simulated worst corner".
- **Factors of one chain at different temperatures.** All 7 IF corners are at 70 C (`build/cases.json`), including the highest-gain corner used for headroom. The TX high is taken at 0 C (`overload.json`: "at 0 C"), and the RX "temp_high" case is the cold mixer. The headroom worst therefore mixes the IF at 70 C with TX and RX at 0 C. Impact under 0.2 dB (C0G 30 ppm/C, resistors 100 ppm/C), but it is not stated.
- **"Local temperature" case copied by construction for U45.** The amplifier is clamped at 70 C while its local temperature is 142 to 198 C (A4). The rule-compliant reading is that the third case does not exist for U45, and the report should say so beside the number.
- **Wrong reference for a limit.** The ADC pin absolute maximum uses VDD = 2.7 V or 3V3A instead of the 3V0 rail (A4). As a result the Log's "exceeded by 0.03 to 0.08 V" is wrong. Also, the x3 run never reaches the amplifier's rail, so the real overdrive maximum is unknown.
- **Number in records that does not hold for this topology.** Finding I7 says a mixer DC offset "takes part of the 1 V peak". The chain is AC-coupled (C9, C16, C37, C38 into a virtual ground), so a static offset cannot reach the ADC. Only offset changes, such as the chirp-start step above, can. The finding points at the wrong mechanism.
- **Checked and found right:**
  - Worst-case direction is correct for every check: high gain and high TX for headroom; low gain, low TX and high noise figure for range and noise.
  - The ADC minimum SNR (69.6 dBc at 20 MHz input) applied at 100 kHz errs on the safe side.
  - The decimator result is temperature-independent, as stated.
  - LTspice against the nodal model agrees to 0.08 dB at 1 MHz and 0.44 dB at 3 MHz.

### C3. Movement between review rounds

From git and the headroom.json history (commits d8b0d09, e7d876f, 179585c):

| Number | Before | After |
|---|---|---|
| headroom, worst with local temperature | -7.62 dB | -7.79 dB |
| leakage | 18.17 dBFS | 18.31 dBFS |
| noise figure | 9.68 dB | 9.72 dB |
| range, band-limited | 533 m | 529 m |
| range, as built | 333 m | 329 m |
| BP-14 | -96.8 | -96.5 |

The cause each time was worst-case construction: the "worst with the local temperature" row was a copy of the ambient worst case (review round 2). Round 1 found a missing table and an uncommitted module (process, not numbers). Round 3 found leftovers in the records (BP-09 still 14.9 against 14.8).

Larger moves happened against the earlier analyses, and all of them came from a reference or concept error in the old models:
- BP-18 19.4 dB (old, referred to the mixer EMF) became 15.7 dB (referred to V200).
- I3's "24 to 28 dB" noise figure became 6.8 to 9.7 dB. The old figure was the decimator's fold, not the analog chain.

What would have caught the movement earlier:
- A test that each "worst with the local temperature" value is computed from its own corner curve. This test was added in e7d876f.
- A lint that every row labelled worst is at least as bad as the typical. It would also have caught the IF-noise row above.

None of the review rounds looked at the large-signal or chirp-boundary behaviour. The numbers are stable, but they may be stably wrong for leakage.

### C4. Second methods

| Headline | Second method | Verdict |
|---|---|---|
| IF gain and corners | nodal solve, a hand corner calculation in the tests | real second method |
| IF noise | nodal noise solve, 1 dB apart, stated | real second method |
| Noise figure | `test_noise_figure_sum_at_100_kHz_by_hand` re-sums the model's own stored terms | arithmetic, not independent |
| Range | `test_quoted_range_solves_the_radar_equation_by_hand` uses the same noise-figure inputs, to 4 % | arithmetic |
| Headroom | `test_full_scale_power_by_hand_from_the_ltspice_peak_gain` uses the LTspice gain in place of the nodal one | partly independent |
| Leakage | no separate test of the level; leakage tests check consistency | none |

Every second method checks arithmetic or the solver. None checks the inputs that dominate: the ana-03 TX and RX gain span, the 10 ns delay assumption, the 40 dB placeholder, and the mixer source model, which LTspice and the nodal solve share. No measurement anchors anything; this is stated.

### What each headline hangs on

- **Headroom -7.8 dB.** TX 32.86 dBm (PA typical OP1dB, "lower bound"), RX gain tol_high 26.84 dB (ana-03), the 1 m^2 target at 10 m (placeholders), and the IF highest corner. The last is the only input from this chain, at 0.9 dB.
- **Leakage +18.3 dBFS.** The 40 dB isolation (placeholder, dB for dB), the 10 ns delay (assumed "3 m cable"; 20 dB per decade on the high-pass slope, so 1 ns gives -1.5 dBFS), TX 32.86 dBm, and RX tol_high. All of it is steady-state small-signal; see C2 for the chirp-boundary peak.
- **Range 530 / 330 m.** TX 15.35 dBm (ana-03 tol_low, about 9 dB under typical), antenna gain 18 dBi each, 1 m^2, detection SNR 13 dB, a Hann window, one chirp with no integration, and the both-sideband noise count. Phase noise and the buck tone are excluded (stated). The 330 m also depends on the as-built FIR fold.
- **Noise figure 9.7 dB.** The ana-03 mixer-chain noise figure at its low-gain case (6.185 dB) carries 6.2 of the 9.7 dB. The IF stage is dominated by Rin thermal noise, which is robust. The ADC term uses the minimum SNR.

## Recommended fixes

1. **High.** Simulate the large-signal chirp in LTspice: the sawtooth leakage beat with flyback, a mixer compression limit, U45 into saturation, and ADC clamps to 3V0. Report three things: the chirp-start peak against full scale, the recovery time of U45 and the DC blocks, and the part of each chirp that is lost. Restate the isolation needed (58 dB now; possibly about 72 dB) and finding I9 from it. Effort: medium.
2. **High.** Rerun the overdrive transient at the analysis's own +18 and +32 dBFS, at VA max. Judge the pin voltage against 3V0 + 0.3 V (3.24 V min, from `rail_voltage.csv`), not against 2.7 V or 3V3A. Report the clamp current through R97 to R100. Fix the "clip level" wording, because the x3 run is linear. Effort: small.
3. **Medium.** Add the coverage table (A1/A2) to the writeup and the deck before Methods. Give the system picture a status on every block. Add the missing blocks: reference, clock, MODE, ADC supply, overflow pins, test pads. Effort: small.
4. **Medium.** For headroom, leakage and range, show the contribution of each factor (TX, RX gain, IF corner, placeholders) and say that the worst case stacks independent extremes. State an uncertainty beside each headline, as the Rules require. The worst headroom TX is itself labelled a lower bound. Effort: small.
5. **Medium.** Say in the writeup that U45's local temperature (142 C typical) is outside its 0 to 70 C grade (T2), so its "worst with the local temperature" case is not an evaluation. Effort: small.
6. **Low.** Run LTspice `.noise` on the lowest-gain corner and use it for the worst noise figure, so that no "worst" term is better than the typical. Effort: small.
7. **Low.** Evaluate the corners at one temperature per case across TX, RX and IF, or state the mix. Effort: small.
8. **Low.** Correct I7: a static mixer offset is blocked by the AC coupling, and only steps reach the ADC. Effort: small.
9. **Low.** State the channel-to-channel phase spread: about 10 deg at 1 MHz and 15 deg at 2 MHz, stacked, from the nodal model. Effort: small.
10. **Low.** Add the FIR's digital headroom: gain 16 on a 12-bit word into a 16-bit output. Mention OFA/OFB as the clipping monitor. Effort: small.
11. **Low.** Add an LTspice loop-gain run for the phase margin of U45 with its ADC load. Effort: small.

## What the next analyses should do differently

1. Any level quoted above full scale, or past a compression point, must have a large-signal simulation behind it, or be labelled "small-signal bound, behaviour not evaluated" on the slide itself.
2. Any filter credit given to a chirp-synchronous signal (leakage, DC, LO feed-through) must be evaluated in the time domain over the real ramp shape, sawtooth with flyback, not as a steady tone.
3. Every limit tied to a supply must name the rail from the netlist (`rail_voltage.csv` row), never the datasheet minimum or a neighbouring rail.
4. Worst-case rows: add a check that "worst" is at least as bad as "typical" for every term, and that all factors of one case share one temperature.
5. For every headline, show its sensitivity to each input, and say which inputs come from another analysis or a placeholder. If more than half the typical-to-worst spread comes from upstream inputs, say so in the headline.
6. Open with a coverage table built from the netlist (every refdes in the subject, method, status) before any concern. A block with no finding still gets a row.
7. Name a "stress" or "clip" run by the condition it actually reaches: check that the waveform does clip.
