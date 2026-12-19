# brd-05: if_adc, mixer output to the decimated samples
Status: done
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers if_adc && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/if_adc/tests -q
Hardware: none

## Goal
`analysis/if_adc/`, built from an empty folder, screens the IF network, the IF amplifier U45, the converter U8 and
the as-built decimator, from the mixer output to the samples the FPGA sends. It holds when the nine evaluations
below each have a result in `coverage.yaml`, `if_adc.yaml` publishes IF gain, the as-built decimator's
response and the board noise figure per case, and the ten findings named below rest on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`, `thermal`, `clocks`, `rf_chain`. Requirements: REQ-02, REQ-03, REQ-10. Creates: `spec/firmware/decimator.yaml`.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| IFA-01 | IF gain, corners and flatness, 20 kHz to 3 MHz | SPICE AC | simulation | N3 |
| IFA-02 | Board noise figure and noise floor, antenna port to the decimated output, clock jitter included | noise cascade on the `rf_chain` and `clocks` results | calculation | I3 |
| IFA-03 | As-built decimator: alias rejection, rate and output width against the limits | filter response | calculation | I1, I14 |
| IFA-04 | Leakage step at the ramp start, headroom, overdrive at the ADC pins | compact SPICE transient | simulation | I7, I9†, I12 |
| IFA-05 | U45 loop margin, common mode and settling into the ADC | SPICE, datasheet | simulation | I6 |
| IFA-06 | ADC supply, references and straps | datasheet check | datasheet | - |
| IFA-07 | Thermal-noise range for the planning chirp | range equation on placeholders | calculation | I10 |
| IFA-08 | Harmonics of the leakage beat in U45 and the ADC, which look like targets | datasheet, level plan | calculation | - |
| IFA-09 | RX1-RX2 gain and phase match, and crosstalk in U45 and the ADC | tolerances, datasheet | calculation | I11 |

† A finding `PLAN.md` names as mandatory depth: it is screened here, stays flagged and cannot be closed in this step.
<!-- evaluations:end -->

## Steps
1. Inputs. Read the `power`, `thermal`, `clocks` and `rf_chain` hand-overs: rail voltage at each pin, local
   temperature, ADC clock and chirp timing at the 40 MHz PFD (20 MHz where its value differs), front-end gain and
   noise figure, TX leakage, mixer IF source impedance and level. New files: `analysis/_shared/parts/lt6232.py` and
   `ltc2292.py` (constants with their PDF page and `source_kind`), and `spec/firmware/decimator.yaml`: decimation
   rate, data, coefficient, accumulator and output widths and rounding mode, each with the file and line at firmware
   commit `cb7f097` that `docs/firmware-asbuilt.md` section 3 gives.
2. IFA-01, `models/if_network.py` and `sim/if_ac.cir`: gain, corners and flatness from 20 kHz to 3 MHz, per channel
   and corner, U45 from the LT6231 subcircuit in LTspice's `LTC2.lib` (the same die as the quad LT6232; say so), the
   network from the netlist, against `if_flatness_db` and REQ-02.
3. IFA-03, `models/decimator.py`: the response of `spec/firmware/fir_hpf_400khz_gain16.coe` by direct DFT; alias
   rejection against `alias_rejection_db`, output rate against `output_rate_hz`, and output word, step and rounding
   noise from `decimator.yaml`. Beside it, an ideal brick-wall band limit at the output Nyquist, at the as-built 2 MSPS
   and REQ-03's 5 MSPS, as a reference that shows the firmware's share. It is not a proposed filter; `fir20.coe` is not used.
4. IFA-02, `models/noise.py`: board noise figure and floor, antenna port to decimated samples, per channel and case:
   the `rf_chain` gain and noise figure, the IF network and U45 noise, the converter's signal-to-noise, quantisation,
   the FIR's rounding and clock jitter from `clocks.yaml`, each folded through the as-built decimator and through the
   ideal reference. Report both, and their difference as the firmware's share.
5. [heavy] IFA-04, `sim/leakage_step.cir` and `models/headroom.py`: the TX leakage of `rf_chain.yaml` over several
   ramps of the as-built chirp, the PA off in the gap: the step at each ramp start, headroom to full scale, and the
   overdrive at the ADC pins against VDD + 0.3 V on 3V0. Heavy because: the AC coupling and the ramp restart never
   reach a steady state within one ramp, so the run starts from a valid operating point and must show the
   ramp-to-ramp waveform has settled before any peak is read; isolation is `rf_chain`'s placeholder and is swept.
6. IFA-05, `sim/u45_loop.cir` and `sim/adc_settle.cir`: U45 loop gain and phase margin into its real load, common
   mode at the converter, and settling of the track phase. The sampling switch resistance is on no sheet: sweep it
   over a stated range and flag the row.
7. IFA-06 and IFA-09, `models/adc_pins.py` and `models/matching.py`: U8 supply, references, VCM and every strap
   against the LTC2292 sheet; RX1-RX2 gain and phase match from component tolerances, U45 and U8 channel match and crosstalk.
8. IFA-07 and IFA-08, `models/range.py` and `models/harmonics.py`: thermal-noise range for the planning chirp of
   `spec/targets.yaml` from the noise figure of step 4, both cases; harmonics of the leakage beat in U45 and U8 from
   their distortion figures, against the floor, as false targets.
9. Publish `if_adc.yaml`: IF gain against frequency; the as-built decimator's response, rate and word widths; and
   the board noise figure per case, as-built and ideal; each with typical, worst case and validity range.
10. Rewrite the evidence of the ten findings from the new results and confirm, correct or close each. I9 stays open
    with a `next_step:`. New findings take the next free `I` number. Check every severity against its consequence.
11. Cards for every evaluation, with a circuit picture, the equation and the verdict. Then run
    `./run uv run python tools/analyze.py if_adc`, and look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a typical value, a worst case and its corner, and a limit with its datasheet page or requirement id.
- Every part from the mixer output to U8, and U8's supply and strap parts, is covered, or excluded with a reason.
- Every margin under 10 % or 3 dB, and every row without a usable model, carries a finding.
- The noise figure is given with the as-built decimator and with the ideal reference, and the difference is shown.
- Every quantity owned by another domain is read from its hand-over, never recomputed.
- Every simulated result comes from a deck in `analysis/if_adc/`, starts from a valid operating point, shows its settling, and is checked by hand arithmetic in a test that does not call the model.
- The independent audit traces each number it samples to the netlist, a datasheet page, a firmware extract, a hand-over or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/if_adc/audit.yaml`.

## Out of scope
- Designing, comparing or sizing a decimation filter, a clamp or a new IF network: findings only.
- The front end to the mixer output (`brd-04`), supply tones at the converter (`brd-06`), the USB data rate (`brd-09`).
- The LTC2292 sampling switch and input charge, and an LTC2292 SPICE model: none is on file, and the rows say so.

## Rules
- Nothing under `kicad/` is written. The models read the firmware only from `spec/firmware/`; no firmware file changes.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/if_adc/*`
- `./run uv run pytest *`
- `./run --sim-batch python3 analysis/if_adc/*`
- `git grep *`
- `cat analysis/*`
- `cat docs/*`
- `cat spec/*`
- `cat runs/*`
- `head analysis/*`
- `head docs/*`
- `head spec/*`
- `head runs/*`
- `ls *`

## Log

### 2026-12-19
Commits:
- 8ef31fc brd-05 step 11: STATUS lists the if_adc findings, placeholders and the rf_chain NF caveat for review; PLAN marks brd-05 done
- 9e1a1d8 brd-05 step 11: evaluations page and STATUS show the if_adc audit
- 791b9e0 brd-05 step 11: audit record, two round-1 reviews and three round-2 rechecks, 18 gaps all fixed
- 9ae86bb brd-05 step 4: band-row note: allowed density falls 40 dB per decade; survey, hand-over and freshness rebuilt (review round 3: number)
- 9010671 brd-05 step 10: I3 reference text: 59.1 dB above the 1500 m figure, allowed density falls 40 dB per decade (review round 3: number)
- ef28ec9 brd-05 step 6: rout120 loop job takes R_OUT_STATES[0] from the hand-over (review round 3: typed copy)
- 3e18aff brd-05 step 4: floor rows judged at R(f) of 100 kHz (50 m), band rows carry no limit, output-step label made precise (review round 2: EVIDENCE S1, wording)
- 644ed74 brd-05 step 10: I3 floor rows judged at the range of their beat (-129.8 dBm/Hz at 50 m), text rewritten (review round 2: EVIDENCE S1)
- 6f603bb brd-05 step 5: leakage headroom rout case takes R_OUT_STATES[0], not a typed 120 (review round 2: SOURCE)
- ed58faf brd-05 step 11: floor rows against the open rx_noise_floor_max_dbm reference, rf_chain noise-figure caveat, probe-stub row and card, IFA-07 circuit picture, rebuilt survey, coverage and cards (review round 1: EVIDENCE S1, S2, S4, X)
- 31414ac brd-05 step 10: findings N3 I3 I6 I7 I9 I10 I11 I14 carry the corrected numbers, the rf_chain noise-figure caveat and the not-A reasons for I7 and I9 (review round 1: NUMBER, RATING)
- 6a6b5f3 brd-05 step 9: if_adc.yaml carries the output step in accumulator units and converter LSB, rebuilt (review round 1: NUMBER N6)
- b8d37ff brd-05 step 6: track time with the stabilizer on (12.5 ns), 3 MHz worst corner, corners rerun with 1 % resistors (review round 1: SOURCE N5, NUMBER N1, SOURCE N4)
- 06e91ba brd-05 step 5: settling row reports the runs that never settle, 400-ramp repeats of the two, rails from power.yaml (review round 1: NUMBER N3, SOURCE N4)
- 5905109 brd-05 step 4: converter noise not below quantisation plus transition noise (0.382 LSB), clock read from clocks.yaml (review round 1: NUMBER N2, SOURCE N4)
- bf4dfcf brd-05 step 2: 49.9 ohm resistors are 1 % (7th code F), probe-stub capacitance of JP5 to JP12, LTspice corners rerun (review round 1: NUMBER N1, EVIDENCE S2)
- a9ec8a9 brd-05 step 1: rails, mixer R_out and ADC clock read from the hand-overs; stabilizer-on track time; decimator header (review round 1: SOURCE N4, N5, S3, cosmetic)
- 162e433 brd-05 step 11: cards for IFA-01 to IFA-09 with circuit pictures, equations and verdicts; figures; index entry
- 52bf0d4 brd-05 step 10: findings N3, I1, I3, I14, I7, I9, I12, I6, I10, I11 rewritten from the if_adc results; coverage.yaml
- 2a00ff2 brd-05 step 9: publish if_adc.yaml (IF gain, as-built decimator response, board noise figure per case)
- 63665f3 brd-05 step 8: IFA-07 thermal-noise range of the planning chirp, IFA-08 harmonics of the leakage beat
- 8276633 brd-05 step 7: IFA-06 converter pins and straps, IFA-09 RX1-RX2 gain and phase match, U45 and U8 match and crosstalk
- b250352 brd-05 step 6: IFA-05 U45 loop margin into the converter's input, common mode, track-phase settling
- e520c14 brd-05 step 5: IFA-04 TX leakage over 100 ramps of the as-built chirp, step, headroom and pin overdrive
- 97685a2 brd-05 step 4: IFA-02 board noise figure and floor, as built and against the ideal decimator
- fe24c09 brd-05 step 3: IFA-03 as-built decimator against the limits, ideal brick-wall reference
- f057565 brd-05 step 2: IFA-01 IF network gain, corners and flatness (nodal model and LTspice)
- 9d30fa7 brd-05 step 1: if_adc inputs, LT6232 and LTC2292 constants, decimator extract
Notes:
- brd-05 step 1 remark superseded: the directive says the LTC2292 sampling switch resistance is on no sheet; ltc2292 p16 Figure 2 does show 15 ohm in series with each input (typical, no min or max). Steps 6 onward use 15 ohm as the typical and sweep the switch's own resistance 0 to 100 ohm on top of it (assumed range, flagged). The figure puts the 15 ohm ahead of the 1 pF node and the clamp diodes, so it is an input series resistor; the NMOS switch resistance itself is still on no sheet.
- step 5 (IFA-04): LTspice runs start from the DC operating point (gate 0 at t = 0), 100 ramps of 110 us each; settling criterion: ramp-to-ramp difference of the pin differential voltage under half an LSB (0.244 mV) for the rest of the run and at least 5 coupling time constants (10.35 us) after it. Two hard-clipped 80 kHz runs (high_80k, high_80k_phi90) keep a 0.2 to 0.5 mV waveform difference, peaks constant over the last ten ramps in all 37 runs.
- step 5: the rf_chain leakage level (0.163 dBm typical, 17.8 dBm high) is scaled one dB per dB of isolation from the placeholder 40 dB; below the isolation rf_chain gives for compression (34.2 dB typ, 51.2 dB high) the front end compresses first, so the lower-isolation levels are upper bounds. The mixer's 10 dBm output P1dB is not applied to the high case (rf_chain's quantity).
- step 6: an early loop-gain deck had a node-name mismatch that left U45 open loop at a railed operating point; fixed (the .op is now the closed-loop VCM + Ib x 10 kohm = 1.55 V). The LTC2.lib LT6231 model has no supply or gain-bandwidth spread: phase margin barely moves over rails and tolerance corners (74.9 to 76.9 deg).
- step 6: the residual at the end of the track phase is 0.756 % of the previous sample's step, 4.8 LSB for the largest step of a 2 MHz full-scale tone against half an LSB: a linear memory term (0.13 deg, 0.0003 dB at 2 MHz), equal in both channels; insensitive to the unknown switch resistance (6 % over 0 to 100 ohm).
- step 7: U45 amplifiers C and D (+ inputs on ADC_VCMA) drive converter channel B (RX1, AINB) and A and B (+ inputs on ADC_VCMB) drive channel A (RX2, AINA): all four are biased from the other channel's VCM. Both VCM pins carry the same sheet window (1.475 to 1.525 V, ltc2292 p4), so the difference is at most 50 mV; reported as row ifa06_vcm_cross, no design change proposed.
- step 7: the phase match of RX1 against RX2 from 36 independent part tolerances is large (2 deg at 100 kHz, 10 deg at 1 MHz, 17 deg at 2 MHz typical R_out, before U45's gain-bandwidth spread); no IF phase-match requirement exists (REQ-13's 2 deg is the RF copper), so the 2 deg is a reference only.
- step 7: U45 channel separation is read from a curve (lt6232 p12 G24, AV = 1, VS = +-5 V): -85 dB at 100 kHz, -100 dB at 1 MHz, -108 dB at 2 MHz, +-3 dB; board conditions differ.
- step 8: target cross-section (1 m^2) and detection SNR (13 dB) are not in spec/targets.yaml; they are the working values the register's I10 states, used as placeholders and flagged. U45 distortion is read from lt6232 p13 G33 (-80 dBc 2nd, -85 dBc 3rd at 10 to 100 kHz, RL = 1 k, 2 Vp-p, VS = +-2.5 V, AV = 2), the worst column 5 dB higher; conditions differ from the board.
- step 8: range as built, typical 478 m (alias limit 500 m), worst 60 m; harmonics of the leakage beat stay under the bin floor for a carrier at full scale (the carrier would have to be above +11 dBFS), but at the placeholder 40 dB isolation U45 clips and no figure applies.
Verify: PASS 2026-12-19: analyze --check --breadth-only --strict-numbers if_adc OK (106 s); pytest guards + status + evaluations + analysis/if_adc/tests 139 passed then 30 passed after the status/evaluations render; tools/audit.py --check if_adc ok; tools/steps.py --check brd-05 ok
Independent review: round 1: numbers (22 rows re-derived) and steps reviews; three round-2 rechecks; 18 gaps, all fixed (analysis/if_adc/audit.yaml). Main moves: 49.9 ohm parts at 1 % (match 1.18 -> 0.53 dB), converter noise floor, the noise-floor reference evaluated at each row's range (floor rows flip to under the reference). rf_chain image-noise caveat raised for the user.
