# ana-04: IF chain and ADC to the decimated output: response, noise, aliasing and range
Status: done
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_if_adc.py -q && ./run tools/build_report.py analysis/34_if_adc --check
Hardware: none

## Goal
One model of the receive path from the mixer output to the decimated samples, for the 2-RX board:
the IF response, the noise of the IF amplifier and the ADC against the mixer's, what aliases into
the output band, the headroom at the ADC, and the range that the thermal noise floor allows for
the required chirp. It holds when the `34_if_adc` report states each against its limit at the
worst case, gives the decimation filter the firmware needs, and findings I1 and I3
are answered in `docs/findings.md`.

## Steps
1. One IF model in `analysis/34_if_adc`, from the 2-RX netlist: move
   `analysis/16_adc_2rx/adc_input.py`, and from `analysis/11_board_1rx` the simulator
   `adc_input_sim.py` and the LTC2292 numbers of `adc_numbers.py`. Mixer output source (settle the
   49.9 ohm against 49.9 ohm in parallel with the mixer's internal resistance difference between
   the earlier models, from adi-adl5802-datasheet), the filter (L12-L15, C13, C36, C9, C16, C37,
   C38), U45 (LT6232, vendor model), the ADC input network (the LTC2292 after par-20). LTspice AC
   and noise: gain, both corners, the roll-off at 1 MHz, at `if_max_hz` and at the frequencies
   that fold into the output band; ADC common mode, swing and settling.
2. Noise: the IF stage's input-referred noise against the mixer output noise from ana-03, and the
   ADC's; the receive noise figure and the noise floor at the ADC output in dBFS per hertz, with
   the firmware's as-built decimation filter (the response and the fold factor computed from the
   coefficient file at the commit of `docs/firmware-asbuilt.md`) and with a band-limited
   decimator (I1, I3).
3. Range: the radar equation for the required chirp, antennas and target, with the losses named,
   from the thermal floor of step 2; the usable range window from the high-pass
   corner, the analog roll-off and the output rate. Each against the requirement. Phase noise on
   the leakage is added by ana-06; the report says so.
4. Aliasing and the decimator: the stop-band the decimation filter needs to meet the alias limit
   given the analog roll-off; a candidate filter (including the firmware repo's own `fir20.coe`)
   checked against it; where the buck switching tone, and its fold-back case from ana-01, land.
   This goes into `docs/firmware-requirements.md`.
5. Headroom: the strongest return and the TX leakage at the ADC against full scale, at the worst
   case; the consistency of `if_max_hz`, the output rate and the analog response.
6. Options, evaluated and not applied: scaling the IF network impedance for noise; a gain change;
   an analog alias filter change.
7. Tests (`tests/test_if_adc.py`: gain, corners and the noise sum by hand; the filter response
   against a direct DFT of the coefficients; netlist and `.asc` agreement), report and deck with
   runbook, `docs/findings.md`, BP-09, BP-10, BP-12 to BP-15, BP-18 to BP-20, BP-21 (the sample
   rate; ana-07 gives the stream), BP-24, BP-25 and BP-26 of `docs/board-parameters.md` set to
   this analysis's worst-case value with its source, and the moved models' old folders updated as the goal rule says
   (`11_board_1rx` keeps its change-list tools; `16_adc_2rx` keeps its routing study).
   Of this step do here only the tests and the retiring of superseded folders; the deck, the
   runbook and the records are steps 8 to 10 (split 2026-12-09 to keep each agent small).
8. Review data and deck: `analysis/NN_name/review.yaml` for `tools/deckkit.py` (evaluations,
   system picture, corners and anchor, checks with their three cases and limit types, decisions
   with cost and consequence, risks), the chart functions, the writeup; iterate with
   `--deck-only`, build the PDF once.
9. Runbook and what-if: `run.py` on `tools/analysis_kit.py`, the README from the template with
   three worked what-if examples and their output, the batch and GUI command of each simulated
   circuit, `freshness.yaml`, the MANUAL index row.
10. Records: `docs/findings.md` through its register file, the rows of
   `docs/board-parameters.md` this directive names, and what it cannot show as findings.

## Acceptance
- The IF gain and both corners are stated with one source-impedance model, and a test reproduces
  them by hand.
- The noise floor is given in dBFS per hertz at the ADC output for the as-built filter and for a
  band-limited one, with the contribution of the mixer, the IF stage and the ADC separated.
- The range figure uses the chirp of the requirements and states its losses; no result beyond the
  alias limit is quoted as a range.
- The decimation filter requirement is in `docs/firmware-requirements.md` with the firmware file
  and line it replaces.
- I1 and I3 each end confirmed, corrected or closed in `docs/findings.md`, with options.
- BP-09, BP-10, BP-12 to BP-15, BP-18 to BP-21 and BP-24 to BP-26 in docs/board-parameters.md
  carry this analysis's worst-case value and source.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Out of scope
- The RF chain ahead of the mixer output (ana-03). Phase noise (ana-06). Supply-borne spurs (ana-05).
- ADC data timing and pins (ana-07). Any schematic or firmware change.

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the 1-RX
  netlist, LT6231 and AD9237 dropped, and BP-09, 10, 12 to 15, 18 to 21 and 24 to 26 added to the
  records step.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.
- 2026-12-09: the final step split into four (tests; review data and deck through the kit;
  runbook and what-if; records) so each agent stays small (the user's efficiency plan).

### 2026-12-12
Commits:
- b1e3560 ana-04 step 1: IF chain model in analysis/34_if_adc (netlist-checked circuit, analytic second method, corner search, LTspice gain/noise/CM/swing/settling, netlist and asc, tests)
- 0787b64 ana-04 step 2: noise of the IF stage, ADC and mixer; receive noise figure; floor in dBFS/Hz at the decimated output (as-built FIR from the coefficient file and band-limited decimators); fold factor; tests
- e2ca8e2 ana-04 step 3: range from the radar equation and the thermal floor of step 2 (losses named, three cases, as-built and band-limited decimators, usable window from the high-pass corners and the band top); tests
- b909106 ana-04 step 4: aliasing and the decimator (stop-band requirement with and without analog credit, fir20.coe and a 5/8 MSPS candidate checked, buck tone and U17 fold-back landing); docs/firmware-requirements.md; tests
- d8b0d09 ana-04 step 5: headroom at the ADC (full scale at the antenna port, strongest return and TX leakage against full scale at three cases, consistency of if_max, output rate, analog flatness and ramp); tests
- 4fa8f84 ana-04 step 6: options evaluated and not applied (IF network impedance scaled for noise, gain change, analog alias filter change) on the nodal model with its own noise solve; tests
- 9267f7a ana-04 step 7: tests confirmed (53 in tests/test_if_adc.py); 11_board_1rx and 16_adc_2rx READMEs name 34_if_adc as the canonical IF and ADC input model
- e4602de ana-04 step 8: review.yaml, figures (facts, charts, diagrams, tables), writeup and the 60-slide deck for 34_if_adc through tools/deckkit.py; checks with three cases and limit types, decisions with cost and consequence, risks
- e7bd425 ana-04 step 9: run.py on the analysis kit (eight models in order, --check, --show, --from, --set, --whatif), runbook README with three worked what-if cases and the batch and GUI command of the circuit, freshness.yaml and record, --set working on if_model and headroom, MANUAL row, what-if tests
- bb4dafb ana-04 step 10: records. Findings I1 confirmed, I3 corrected, N3 confirmed with the analysis's numbers; I6 to I11 added (switch resistance, offset and compression, buck tone, leakage headroom, range requirement, figures not on sheets); BP-09, 10, 12 to 15, 18 to 21, 24 to 26 set to ana-04's worst case with sources
- 3658201 ana-04 review fixes: noise floor in dBFS per hertz by source (table, writeup, deck), hand-calculated corners and gain corners, the local-temperature case for the passives (clamped at their ratings), --set for range_model, noise and decimator, reason for keeping the old IF model copies
- a9318ac ana-04: shorten the deckkit corners slide title so it fits on one line
Notes:
- step 1 (IF model, analysis/34_if_adc): built if_model.py (netlist-checked circuit, analytic nodal second method, 4096-combination corner search, LTspice netlist and .asc of the same elements), if_cases.py (native: netlists and corners), adc_input_sim.py (sim image: cached LTspice runs, post-processing), if_chain.py (native: results to sim/if_chain.json), adc_numbers.py (LTC2292 numbers only), tests/test_if_adc.py (16 tests pass).
- Run order: `./run --native python3 analysis/34_if_adc/if_cases.py`, then `./run --sim-batch python3 -u analysis/34_if_adc/adc_input_sim.py`, then `./run --native python3 analysis/34_if_adc/if_chain.py`. Cold LTspice run about 1 minute (24 netlists, 3 jobs); analytic search about 2 s.
- Gain reference is V200 (the mixer's voltage into 200 ohm differential, adl5802 p4 fn 4), the mixer a Norton source: leg resistance 127.5 ohm (p10 Fig 23, 255 ohm differential) in parallel with the 49.9 ohm pull-up. Source settled: 49.9 alone (ideal current source) gives 13.4 dB at 100 kHz; 49.9 || 120 (analyses 11 and 16) 15.8; this model (49.9 || 127.5) 15.7; 49.9 || 100 (p24) 16.1. The older 11/16 gains were referred to the Thevenin EMF, so BP-18's "19.4 dB" is not comparable with the new figures (re V200); ana-04 step 10 restates BP-18.
- Typical gain (dB, differential pins / V200): 15.70 at 100 kHz, 14.04 at 1 MHz, 8.06 at 2 MHz (if_max), 1.09 at 3 MHz (stretch). Lowest/highest corner: 15.30/16.41 at 100 kHz, 13.37/15.39 at 1 MHz, 7.16/9.73 at 2 MHz, -0.20/3.03 at 3 MHz. -3 dB corners (typical): 15.5 kHz and 1.26 MHz. Roll-off re 100 kHz at if_max: about -7.6 dB typical, so the 2 MHz requirement band is 7.6 dB down on the 100 kHz gain.
- Fold bands (highest analog gain in k*fs_out +- w): as built 2 MSPS: band 1 is 1 to 3 MHz, gain up to 15.39 dB, i.e. no analog rejection at all (the decimator carries it); required 5 MSPS: 3 to 7 MHz, 2.9 dB; stretch 8 MSPS: 5 to 11 MHz, -8.2 dB. Analog roll-off is a single-digit-dB help only; step 4 sizes the decimator stop band from the table in sim/if_chain.json (`folds`).
- Noise at the ADC pins (differential): 70.2 nV/rtHz at 100 kHz typical, 75.4 worst corner; rms to 2 MHz 94 uV typical, 101 uV worst. Mixer leg resistance thermal noise is only 0.6 % of it; the IF stage (feedback network and amplifier) dominates. Step 2 builds the noise figure from this.
- Common mode: pin CM 1.55 V typical (VCM 1.5 V plus 5 uA x 10 k), worst 1.475 to 1.626 V against the LTC2292's 1.0 to 1.9 V: inside. Swing: full scale at the pins needs about 1 V peak per side; at the highest-gain corner the pins reach +0.75 dB over full scale for the typical-corner full-scale drive (step 5 uses this). 3x overdrive clips the pins at 0.02 to 3.08 V against the abs max of VDD(min)+0.3 = 3.24 V.
- Settling (assumed switch 10 ohm): residual after the linear (gain and delay) fit 0.03 LSB (keeps last sample) to 0.11 LSB (resets to 0 V); 0.55 LSB at 200 ohm switch resistance, above the half-LSB line; the switch resistance and charge state are in no sheet (finding to raise in step 10: bench or vendor answer).
- Model vs analytic (second method): 0.08 dB to 1 MHz, 0.26 dB at 2 MHz, 0.44 dB at 3 MHz (LTspice LT6231 model has more poles than the single-pole analytic amplifier; GBW at 3.3 V is not on the sheet, finding for step 10). Channel B equals channel A to 0.01 dB.
- Left for later steps (named so they are not lost): the corner search ties the two legs of a group together (differential half circuit); the test that leg-independent draws stay inside the envelope needs a full differential analytic solve (add in step 7). Inductor inductance against temperature and current is not on the CMI201209U2R2KT sheet (no coefficient applied; finding). Channel gain mismatch (one channel at the lowest corner, the other at the highest) is not computed here (step 5, headroom and the angle error). The old files are copied, not moved: analysis/11_board_1rx/adc_input_sim.py, adc_numbers.py and analysis/16_adc_2rx/adc_input.py stay until step 7 retires them with their tests (test_par15_adc.py, test_rx1_adc_numbers.py) so nothing breaks in between. The README runbook, review.yaml, run.py and MANUAL index row are steps 8 and 9, so tests/test_runbooks.py::test_runbook[34_if_adc] fails until the README exists (31_power, 17_rf_chain and the folder index test already fail on the branch before this step).
- Temperature: U45 is the LT6232 C grade (0 to 70 C, lt6232 p3), equal to the ambient range, so the local-temperature case clamps to the ambient maximum and equals the ambient worst case; resistor and C0G tempco applied; the LTspice amplifier model carries no temperature dependence of its own beyond .temp.
- step 2 (noise, analysis/34_if_adc/noise.py, sim/noise.json; run `./run --native python3 analysis/34_if_adc/noise.py`, 1 s, after if_chain.py): sources kept apart at V200 (differential, nV/rtHz at 100 kHz): mixer chain 16.1 typ (12.9 tol_low, 31.5 tol_high; ana-03 gain and both-sideband NF, sqrt(kT0 F G 200), checked against ana-03's open-circuit figure / rho), IF stage 11.5 typ (11.3 worst corner, hot), ADC 6.2 re V200 (37.9 nV at the pins typ, 46.7 at min SNR).
- Receive noise figure, both-sideband count (ana-03's), analog before the decimator, at 100 kHz / 1 MHz / 2 MHz (if_max): typical 6.8 / 7.4 / 10.6 dB (mixer chain alone 4.6); worst over tolerance 9.5 / 10.1 / 14.2 (chain 6.1); worst with local temperature 9.7 / 10.4 / 14.5. IF stage and ADC add 2.2 dB typ at 100 kHz, 3.5 dB worst, 6 to 8 dB at 2 MHz where the analog gain has rolled off 7.6 dB. Single-count figures are 1.3 to 1.5 dB lower at 100 kHz. I3's "24 to 28 dB" and "2 to 3 nV from the mixer" do not hold: the mixer is 13 to 31 nV at V200, the IF stage 11 nV; I3 is corrected (the IF stage is the larger of IF and ADC but below the mixer chain at 100 kHz).
- Floor at the ADC output, dBFS per Hz referred to the ADC input at the output frequency (0 dBFS = full-scale sine, 0.5 V^2), typical / worst over tolerance (the local-temperature case equals it to 0.1 dB, U45 clamp = ambient range): as-built FIR at 100 kHz -111.3 / -108.9 (the filter's own gain there is +5.1 dB against +24 dB in its pass band), 500 kHz -126.0 / -123.0, 900 kHz -128.9 / -125.5; band-limited decimator at 2 MSPS about -135 / -130 across the band; at 5 MSPS -134.9 to -138.8 typ, -129.9 to -135.1 worst. Integrated 20 kHz to the band edge: as built -57.7 / -55.3 dBFS; band-limited 2 MSPS -75.3 / -70.1; 5 MSPS (to 2 MHz) -73.2 / -68.2; 8 MSPS (to 3 MHz) -72.3 / -67.7. Worst-case integrated split at the required rate: mixer -69.2, IF -76.9, ADC -80.6 dBFS (mixer chain dominates at the worst corner; at typical the three are -76.1 / -77.6 / -82.4).
- Fold factor from the coefficient file (commit cb7f097 as in docs/firmware-asbuilt.md; file identical to runs/fnd-01/fw): 31.8 dB at 100 kHz, 26.6 at 200, 18.9 at 400, 16.5 at 500, 13.9 at 700, 13.1 at 900 kHz, white noise folded over a band-limited decimator, both referred to the ADC input; 13.1 dB at 900 kHz is 10 log10 19 images, the "13 dB gain" of analyses 11 and 16 is a loss of that size. I1 confirmed with numbers: integrated floor 17.6 dB (typ) to 14.8 dB (worst) worse than a band-limited decimator at the same 2 MSPS. FIR gain: pass band about 24 dB, 5.1 dB at 100 kHz.
- Not included (validity): mixer noise taken white to 100 MHz (one NF figure at 5.5 GHz on the sheet); analog noise above 100 MHz dropped; ADC noise white from its SNR; FIR 16-bit rounding noise not added; the IF worst corner is simulated at 70 C only, so the mixer's tol/temp cases split and the IF's do not (stated). Findings rows (I1, I3 answers) are step 10.
- step 4 (decimator.py, sim/decimator.json; run ./run --native python3 analysis/34_if_adc/decimator.py after noise.py, 2 s): flat requirement 17.6 dB at 5 MSPS (15.2 at 8), with analog credit 9.9 typ / 6.6 worst; as-built excess noise 17.5 / 14.9 dB (agrees with noise.json); fir20.coe alias-free at 2 MSPS (0.12 dB) but 9 dB down at 1 MHz, unusable at 5 MSPS; candidate least-squares low-pass 59 taps (5 MSPS), 31 taps (8 MSPS), 16-bit coefficients, data/*.coe; buck tone 0.95-1.25 MHz in band at 5 MSPS, nothing removes it in the decimator; U17 fold-back 1.113-1.174 MHz at 12.6 V. scipy is not in the uv environment so the design is numpy only. Step 7 must still retire old folders and BP rows; findings I1 answer is step 10.
- step 5 (headroom.py, sim/headroom.json; run ./run --native python3 analysis/34_if_adc/headroom.py, 3 s, after if_chain.py): full scale (1 V peak differential at the pins) is reached at the antenna port by -32.3 dBm typical and -39.3 dBm worst (highest rx gain 26.84 dB, highest IF gain 16.46 dB) at the 152 kHz gain peak; at 2 MHz -24.3 / -32.3 dBm (the roll-off buys about 8 dB). Returns, 1 m^2, 18 dBi, TX 24.4 dBm typ / 32.9 dBm worst bound: at 10 m 8.0 dB headroom typ, -7.6 dB (over full scale) worst; 30 m 25 / 9.8 dB; 100 m 46 / 30 dB. Largest cross-section at full scale at 10 m: 6.2 m^2 typ, 0.17 m^2 worst; at 100 m 4e4 / 1.1e3 m^2. Range and the strongest target are the user's open link budget (adc_headroom_db open).
- Leakage (isolation 40 dB placeholder, small signal, upper bound since the mixer compresses first): target-set chirp (beat 0.1 to 3 kHz, delay 0.33 to 10 ns assumed) the analog high-pass takes 27 dB off at 100 Hz: worst -11 dBFS at 100 Hz, -1.7 dBFS at 300 Hz (typical delay), +18 dBFS at 3 kHz; isolation for full scale 29 / 38 / 58 dB. As-built chirp (100 us, beat 2.7 to 80 kHz): leakage sits in the analog pass band, +17 to +32 dBFS worst (+1 to +17 typ), isolation for full scale 57 to 72 dB; the as-built firmware high-pass is after the ADC so it does not protect the converter. Phase noise on the leakage is ana-06.
- Consistency: required 5 MSPS: if_max 2 MHz is 0.4 fs, below Nyquist 2.5 MHz, alias limit 3 MHz: consistent. As built 2 MSPS: Nyquist 1 MHz below if_max, alias limit 0: inconsistent (finding I1). Analog response vs the +-1 dB flatness over 20 kHz to 2 MHz: spread 7.9 dB typ (8.4 low corner, 7.0 high corner), the 2 dB window from 20 kHz holds only to about 1.04 MHz typ and 80 kHz at the low corner: fails, the rest is a deterministic shape the host or the FIR could equalise but the corner spread (1.1 dB at 100 kHz, 2.0 at 1 MHz, 2.6 at 2 MHz, highest minus lowest) cannot. Ramp: the 1500 m placeholder range at the 1 ms ramp has beat 3.0 MHz, over if_max; ramp >= 1.5 ms for 2 MHz (1.0 ms for the 3 MHz stretch); at 1 ms the range at if_max is 999 m. As-built FIR high-pass -3 dB at 535 kHz is far above if_min 20 kHz.
- Pins: at the highest-gain corner the typical full-scale drive is +0.75 dB over full scale; 3x full scale (+9.6 dB) clips the pins at 0.02 to 3.08 V; the absolute maximum VDD+0.3 is 3.0 V if VDD is the 2.7 V minimum of the sheet (exceeded by 0.03 to 0.08 V) and 3.49 V at the board's lowest 3V3A of 3.185 V (inside by 0.4 V); sheet reading to confirm before a finding (the abs max follows the actual VDD).
- Not shown: the mixer's DC offset and LO self-mixing product (sheet gives none; bench), compression ahead of the ADC (ana-03 R4), channel gain mismatch beyond the corner spread. Tests: 7 new in tests/test_if_adc.py (46 pass).
- step 6 (options.py, sim/options.json; run ./run --native python3 analysis/34_if_adc/options.py [--check|--show], about 16 s; if_model.gain split into system() + gain(), no change in result): three options evaluated on the analytic nodal model with its own noise solve (pull-up, Rin, Rf, Rser thermal; LT6232 e_n 1.1/1.7 nV, i_n 1/2.4 pA, lt6232 p3), 13 variants against the as-built row run the same way; nothing applied, nothing under kicad/ touched. Analytic IF noise at 100 kHz typ is 10.2 nV at V200 against 11.5 from LTspice (1 dB low: no 1/f, datasheet e_n); deltas are the evidence, absolute offset stated. As-built row reproduces the step 2 floor (-73.6/-68.3 vs -73.2/-68.2 dBFS) and the step 4 alias requirement (9.7/6.4 vs 9.9/6.6 dB).
- Impedance (Rin, Rf scaled by k, Cf and Cdc by 1/k so corners stay; R28 R26 R38 R31, R30 R29 R40 R39, C34 C33 C40 C39, C16 C9 C38 C37): the IF noise is the 1 k Rin (about 57 of 66 nV at the pins) so it falls: both-sideband NF at 100 kHz typ/worst 6.53/9.85 dB -> k=0.5 6.00/8.95 (-0.5/-0.9), k=0.25 5.79/8.62 (-0.7/-1.2), k=0.1 5.86/8.82 (gain falls 2.3 dB, ADC term grows); k=2 +1.0/+1.8 dB. At if_max worst NF 14.97 -> 13.12 (k=0.25). Gain at 100 kHz -0.9 dB at k=0.25, full-scale at the antenna port +0.8 dB. Integrated floor (band-limited 5 MSPS) improves 1.6 dB typ, 1.0 dB worst at k=0.25. Cost: Cdc 10 nF -> 40 nF, Cf 5 pF -> 20 pF, amp feedback load 1.1 k -> 275 ohm per leg (0.18 mA at full scale: trivial); the stage cannot recover more than the IF+ADC share (2.2 dB typ, 3.5 dB worst at 100 kHz), mixer chain stays 4.6 dB typ.
- Gain (Rf x g, Cf x 1/g): +/-6 dB at x2 / x0.5. More gain lowers the ADC term at V200 by exactly the gain (NF -0.4 dB typ, -0.7 worst at x2) but costs full-scale input at the antenna port 6.0 dB (-6.0 shift: worse headroom, step 5 worst case already over full scale at 10 m); x0.5 buys 6 dB headroom and costs +1.2/+1.8 dB NF. The requirement with credit rises 3.5-4 dB per x2 of gain when the ADC term falls relative to in-band density (rows in options.json). Gain is a trade between headroom and NF, not a free gain.
- Alias filter (Cf x2/x4, Cdiff x2/x4, L x2): the required-rate fold band 3-7 MHz falls from -13.7 dB re the peak to -17 .. -26 dB; cost is the band edge: roll-off at if_max re 100 kHz -7.9 dB -> -10.6 (Cf x2), -14.9 (Cf x4), -14.5 (Cdiff x2), -10.8 (L x2), and gain at 2 MHz 7.8 -> 5.1 / 0.7 / 1.1 / 5.0 dB: the +-1 dB flatness (already failing) gets worse, and NF at if_max worst 15.0 -> 16.2 .. 27.6 dB. It does not relieve the noise-fold requirement of the decimator (ADC noise is flat and the in-band reference falls too: flat with credit 6.4 worst -> 5.8 (L x2) to 9.8): the filter helps against external out-of-band tones (buck 1.1 MHz is in band; folded interferers) and not against the converter's own noise. L x2 is the least costly. Conclusion for the report: the decimator is the place for alias rejection (step 4); the analog filter change is not recommended; the impedance option is the one with a gain (about 0.7 dB typ, 1.2 dB worst NF at 100 kHz).
- Validity: e_n, i_n are 10 kHz 5 V sheet figures held flat to 100 MHz (3.3 V figure not on the sheet); no LTspice run of the variants (bench or an LTspice run settles the k=0.25 case before any change); legs of a group tied in the corner search; each variant's tolerance envelope is searched afresh (2**11 x 2 temperatures). Tests: 7 new (53 pass). Records (I1, I3 rows, BP rows) stay step 10.
Verify: Verify passed: ./run uv run pytest tests/test_if_adc.py -q && ./run tools/build_report.py analysis/34_if_adc --check
Independent review: not recorded
Blocked: review gaps remain: analysis/34_if_adc/ifwhatif.py (untracked); imported at analysis/34_if_adc/noise.py:43, decimator.py:40, range_model.py:53, run.py:50 (commit 3658201): The review-fix commit makes noise.py, decimator.py, range_model.py and run.py import a new module, ifwhatif, that was never committed. It exists only as an untracked file in the working tree. At HEAD the analysis does not run and the Verify command fails: test_if_adc.py cannot even be collected, run.py crashes, and the what-if fixes for earlier gap 3 exist only on this machine. The tests pass in the main checkout only because the untracked file is there.; analysis/34_if_adc/headroom.py:15,63; noise.py / range_model.py third case; build/floors.csv, build/floors_density.csv; deck headroom check slide ('-7.6 dB worst over tolerance and supply; -7.6 dB worst with the local temperature'): The local-temperature case for the passives (earlier gap 4) now reaches only the gain table. Headroom, noise and range still copy the ambient-end worst case into the row labelled 'worst with the local temperature'. Headroom is judged at the highest-gain corner, and that corner rises by 0.2 dB at the local temperature, so the headroom figure quoted 'with the local temperature' leaves that rise out. The writeup admits the shortcut only for noise and range, not for headroom. The Temperature and Audit rules ask for every check to be evaluated at each part's local temperature.

### 2026-12-12
Unblocked: was blocked: review gaps remain: analysis/34_if_adc/ifwhatif.py (untracked); imported at analysis/34_if_adc/noise.py:43, decimator.py:40, range_model.py:53, run.py:50 (commit 3658201): The review-fix commit makes noise.py, decimator.py, range_model.py and run.py import a new module, ifwhatif, that was never committed. It exists only as an untracked file in the working tree. At HEAD the analysis does not run and the Verify command fails: test_if_adc.py cannot even be collected, run.py crashes, and the what-if fixes for earlier gap 3 exist only on this machine. The tests pass in the main checkout only because the untracked file is there.; analysis/34_if_adc/headroom.py:15,63; noise.py / range_model.py third case; build/floors.csv, build/floors_density.csv; deck headroom check slide ('-7.6 dB worst over tolerance and supply; -7.6 dB worst with the local temperature'): The local-temperature case for the passives (earlier gap 4) now reaches only the gain table. Headroom, noise and range still copy the ambient-end worst case into the row labelled 'worst with the local temperature'. Headroom is judged at the highest-gain corner, and that corner rises by 0.2 dB at the local temperature, so the headroom figure quoted 'with the local temperature' leaves that rise out. The writeup admits the shortcut only for noise and range, not for headroom. The Temperature and Audit rules ask for every check to be evaluated at each part's local temperature.

### 2026-12-12
Commits:
- b1e3560 ana-04 step 1: IF chain model in analysis/34_if_adc (netlist-checked circuit, analytic second method, corner search, LTspice gain/noise/CM/swing/settling, netlist and asc, tests)
- 0787b64 ana-04 step 2: noise of the IF stage, ADC and mixer; receive noise figure; floor in dBFS/Hz at the decimated output (as-built FIR from the coefficient file and band-limited decimators); fold factor; tests
- e2ca8e2 ana-04 step 3: range from the radar equation and the thermal floor of step 2 (losses named, three cases, as-built and band-limited decimators, usable window from the high-pass corners and the band top); tests
- b909106 ana-04 step 4: aliasing and the decimator (stop-band requirement with and without analog credit, fir20.coe and a 5/8 MSPS candidate checked, buck tone and U17 fold-back landing); docs/firmware-requirements.md; tests
- d8b0d09 ana-04 step 5: headroom at the ADC (full scale at the antenna port, strongest return and TX leakage against full scale at three cases, consistency of if_max, output rate, analog flatness and ramp); tests
- 4fa8f84 ana-04 step 6: options evaluated and not applied (IF network impedance scaled for noise, gain change, analog alias filter change) on the nodal model with its own noise solve; tests
- 9267f7a ana-04 step 7: tests confirmed (53 in tests/test_if_adc.py); 11_board_1rx and 16_adc_2rx READMEs name 34_if_adc as the canonical IF and ADC input model
- e4602de ana-04 step 8: review.yaml, figures (facts, charts, diagrams, tables), writeup and the 60-slide deck for 34_if_adc through tools/deckkit.py; checks with three cases and limit types, decisions with cost and consequence, risks
- e7bd425 ana-04 step 9: run.py on the analysis kit (eight models in order, --check, --show, --from, --set, --whatif), runbook README with three worked what-if cases and the batch and GUI command of the circuit, freshness.yaml and record, --set working on if_model and headroom, MANUAL row, what-if tests
- bb4dafb ana-04 step 10: records. Findings I1 confirmed, I3 corrected, N3 confirmed with the analysis's numbers; I6 to I11 added (switch resistance, offset and compression, buck tone, leakage headroom, range requirement, figures not on sheets); BP-09, 10, 12 to 15, 18 to 21, 24 to 26 set to ana-04's worst case with sources
- 3658201 ana-04 review fixes: noise floor in dBFS per hertz by source (table, writeup, deck), hand-calculated corners and gain corners, the local-temperature case for the passives (clamped at their ratings), --set for range_model, noise and decimator, reason for keeping the old IF model copies
- a9318ac ana-04: shorten the deckkit corners slide title so it fits on one line
- e7d876f ana-04 review fix: commit ifwhatif.py (imported by noise, decimator, range_model, run); compute the third case (worst with the local temperature) in headroom, noise and range instead of copying the ambient-end worst case; test that it differs where the gain differs
- 179585c ana-04 review fix: flatness and common-mode checks computed in the third case, mixer chain figure of the local-temperature case on the noise slide, records (BP-09, 10, 13 to15, 24, 25; findings I1, I3, I9) carry the worst with the local temperature
Notes:
- review fix, gap 1: analysis/34_if_adc/ifwhatif.py was untracked but imported by noise.py, decimator.py, range_model.py and run.py; it is now committed and the tests pass from a clean `git archive HEAD` extract.
- review fix, gap 2: the third case (worst with the local temperature) is computed through headroom, noise and range. headroom.py uses if_model.envelope(local=local_temps) as the new "hi_wt" curve; noise.analog_curves adds "hi_wt" and "lo_wt" (the analytic shift of the local-temperature envelope against the ambient-only one, added to the simulated corners, as if_chain.py does for the gain table); range_model uses "lo_wt" for the ADC noise referral and the low-edge corner of the window.
- Third case, before to after: headroom of 1 m^2 at 10 m -7.62 to -7.79 dB (full scale -39.32 to -39.51 dBm, leakage 18.17 to 18.31 dBFS); receive noise figure at 100 kHz both sidebands 9.68 to 9.72 dB (worst over tolerance 9.47 unchanged); band-limited floor at 100 kHz -129.90 to -129.74 dBFS/Hz, as built -108.92 to -108.89; quoted range at 1 ms 533 to 529 m (band-limited 5 MSPS), 333 to 329 m (as built).
- Limit kept and stated: the IF stage's own noise density (pull-ups and filter resistors thermal noise) is the simulated worst corner's in both worst cases, not recomputed at the local temperature; decimator.py's stop-band requirement still uses the ambient-end highest-gain corner (it reports no third case).
- follow-up fix: the flatness check (lo_wt corner) and the common-mode check (feedback resistor at its local temperature: 1.62685 V against 1.626 V) are computed in the third case; the as-built decimator stop-band rejection is the same in all three cases (coefficient file and ratio only), stated in the writeup and the result file holds one scalar; the noise-figure slide pairs the local-temperature mixer chain (6.2 dB) with the 9.7 dB.
- follow-up records: board-parameters BP-10 9.7 and 14.5, BP-13 -164.3 and -159.5, BP-14 -96.5, BP-15 -134.3 and -129.5, BP-24 -39.5 and -32.5, BP-25 99.7, BP-09 remark reworded (number unchanged); findings I1 (14.8, -129.7, 20.9), I3 (9.7, 6.2, 14.5), I9 (18.3, 7.8, -7.8, 9.6, 30.3); I10 unchanged at the quoted precision.
- docs/findings.md is rendered from analysis/30_requirements/findings_register.yaml: the I-row edits were made in the register and rendered; tests/test_board_parameters.py BP-14 assertion moved from -96.8 to -96.5 (-111.0 + 14.5).
Verify: Verify passed after the review fixes: 59+ passed in tests/test_if_adc.py; check ok: 34_if_adc (61 slides); HEAD also passes from a clean git archive extract
Independent review: Three rounds by independent Opus verifiers. 1 and 2 (in the workflow): density table by source, hand-calculated corners, local-temperature case, --set on three models (3658201); then ifwhatif.py uncommitted and the local-temperature case copied into headroom, noise and range (fixed e7d876f). 3 (after the fix): no blocking gap; headroom -7.6/-7.8 dB and leakage +18.2 dBFS reproduced by hand to 0.1 dB; three minor leftovers (flatness and common-mode third case, BP and finding rows at the ambient worst, one deck figure) fixed in 179585c. Left: BP-09 quotes 14.9 dB where the local-temperature figure is 14.8; the IF stage's own noise is not recomputed at local temperature (stated limit). Cost against the kit's purpose (ana-13): the workflow used 486 tool calls and 1.70 M subagent tokens over 20 agents, plus 158 calls in fix and review; ana-02 used 360 to 500 calls per agent.
