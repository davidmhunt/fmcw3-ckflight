# ana-05: Supply noise from the bucks to the VCO, PLL, mixer, IF amplifier, ADC and clock
Status: approved
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_supply_noise.py -q && ./run tools/build_report.py analysis/35_supply_noise --check
Hardware: none

## Goal
The ripple and noise that reach each sensitive supply pin of the 2-RX board, and what each does to
the radar's output: an FM spur from the VCO supply and the tune line, a spur at the ADC, a tone
through the mixer pull-ups and the IF amplifier, noise on the reference clock. It holds when the
`35_supply_noise` report gives each path a transfer function and a level against its limit from
`limits.yaml`, at the worst case, and finding P5 is answered in
`docs/findings.md`.

## Steps
1. Sources, from ana-01: ripple at each buck output with the derated capacitors, at the switching
   frequency and in the fold-back case of the 1.0 V buck; the 12 V input ripple.
2. Paths, as netlist-driven LTspice AC models in `analysis/35_supply_noise` (regulators by their
   supply-rejection and output-impedance curves, beads from vendor models, capacitors with ESR,
   ESL and DC-bias derating): 3V8 to U20 to 3V0 and the beads to the VCO, LNAs and gain blocks; 3V8
   to U24 to 3V3A to the ADF4158 and U45; 5V6 to U22 to 5V and the beads to the mixer and its IF
   pull-ups, and through FB4 to the PA; 12 V to U21 to 10 V to U7 and the tune line; 3V8 to U39 to
   the ADC supply (the LP5907-3.0; reuse the method of `analysis/20_adc_2rx_apply/psrr.py` with
   the LTC2292 and its datasheet supply rejection); 3V3D through FB1 to the TCXO Y2 and the buffer U6 (P5).
   Check each for a bead and capacitor resonance, FB4 with the BLM18KG221SN1D model first.
3. Effects: ripple at the VCO supply through the pushing figure, and noise on the tune line
   through the tuning gain, to FM sidebands on the carrier and, through the TX leakage, to a level
   in the IF band; ripple at the ADC supply to dBFS; ripple on the mixer pull-up rail and the IF
   amplifier supply through the IF gain of ana-04 to dBFS; noise on the clock supply to reference
   spurs (handed to ana-06).
4. Compare each with its limit; sweep capacitor tolerance and derating and the bead model spread.
   Also the load step when the PA is enabled and disabled each chirp (the as-built firmware keys it
   with the ramp): the dip and overshoot on 5V6 and 5 V (U19 and U22 by their output impedance,
   the LMR51420 as an averaged model with its stated limits) at the PA, the mixer and U22's
   input against their operating ranges, and its tone at the chirp rate in the IF band
   (handed over by the audit of 2026-12-08, `docs/analysis-audit-2026-12-08.md`).
5. Options, evaluated and not applied: the clock supply from 3V3A or through an RC; FB4 back to
   the original part if it resonates; the 10 V rail with the LP2985A-10 in place of the TPS7A4901
   (the no-layout-change fallback, noise at the tune line only).
6. Tests (`tests/test_supply_noise.py`: corner frequencies and one path's attenuation by hand;
   netlist and `.asc` agreement), report and deck with runbook, `docs/findings.md`.
   Of this step do here only the tests and the retiring of superseded folders; the deck, the
   runbook and the records are steps 7 to 9 (split 2026-12-09 to keep each agent small).
7. Review data and deck: `analysis/NN_name/review.yaml` for `tools/deckkit.py` (evaluations,
   system picture, corners and anchor, checks with their three cases and limit types, decisions
   with cost and consequence, risks), the chart functions, the writeup; iterate with
   `--deck-only`, build the PDF once.
8. Runbook and what-if: `run.py` on `tools/analysis_kit.py`, the README from the template with
   three worked what-if examples and their output, the batch and GUI command of each simulated
   circuit, `freshness.yaml`, the MANUAL index row.
9. Records: `docs/findings.md` through its register file, the rows of
   `docs/board-parameters.md` this directive names, and what it cannot show as findings.

## Acceptance
- Each path of step 2 has a transfer-function plot and a level against a limit from `limits.yaml`.
- Every regulator, bead and capacitor model cites its source; capacitors are at their derated
  value.
- The mixer pull-up and IF amplifier path is included, in dBFS at the ADC.
- The FB4 resonance question has a yes or no with the plot.
- P5 ends confirmed, corrected or closed in `docs/findings.md`, with options.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Out of scope
- Layout parasitics and ground return paths (`layout-review`). Any schematic change.
- The PLL's own noise (ana-06) and the full spur list (ana-08).

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the
  per-board paths and results became the 2-RX's, with the LTC2292 at the ADC supply.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.
- 2026-12-08: the PA load step added to step 4 (audit of 2026-12-08: no directive owned the
  load-transient response).
- 2026-12-09: the final step split into four (tests; review data and deck through the kit;
  runbook and what-if; records) so each agent stays small (the user's efficiency plan).

### 2026-12-12
Commits:
- 097ddb1 ana-05 step 1: sources of supply noise (ripple of each buck with derated capacitors, fold-back of the 1.0 V buck, 12 V input tones)
- 45e4f3f ana-05 step 2: supply-noise paths as netlist-driven AC models (regulator rejection curves, derated capacitors with ESR and ESL, vendor bead models), nodal solution over every corner, LTspice netlists and .asc for each path, tests
- 90300b8 ana-05 step 3: effects of supply noise (VCO supply and tune-line FM sidebands and leakage spur in the IF band, ADC supply, mixer pull-up rail and IF amplifier supply in dBFS through the ana-04 IF model, clock supply for ana-06), worst cases, tests with second methods
- 91e339d ana-05 step 4: effects against the reference floor of the open spur limit, sweep of capacitors, ESR, ESL and bead spread at every tap, and the PA load step (U19 averaged, U22 fitted to the sheet's load transient, beads from vendor models; excursions at U22, the mixer, the PA and the PLL against their ranges, the chirp-rate tone in the IF band), LTspice netlists and .asc with a transient that agrees, tests
- f78c72c ana-05 step 5: options evaluated and not applied (clock supply from 3V3A or through an RC in place of FB1, FB4 back to the part the schematic names, the 10 V rail with the LP2985A-10 and its noise at the tune line), one part replaced in the step-2 model, tests
- e3f9af2 ana-05 step 6: tests of steps 1 to 5 already cover corner frequencies, one path's attenuation by hand and netlist/asc agreement; the supply-rejection check of 20_adc_2rx_apply retired in its README and pointed at 35_supply_noise
- afcddf6 ana-05 step 7: review.yaml, figures (facts, charts, diagrams, tables), writeup and the 53-slide deck for 35_supply_noise through tools/deckkit.py; checks against the reference floor with their three cases and limit types, load-step operating ranges, decisions with cost and consequence, risks
- 8eff222 ana-05 step 8: run.py on tools/analysis_kit.py (six models in order, --check, --show, --from, --set by owner), README runbook with the batch and GUI command of each circuit and three worked what-if examples with their output, freshness.yaml and record, MANUAL index row; tools/whatif.py data_dir leaves another analysis folder's committed data alone; compare.py takes spur_limit_dbm as a what-if
Notes:
- step 2: FB4 (netlist value BLM18PG181SN1D, MPN BLM18KG221SN1D) is modelled with the KG221 Murata model; bead plus capacitors resonate (about +20 dB, 60 kHz, with an ideal regulator); regulator output impedance is not published for LP5907, LD39200, TPS7A4901, so the ideal source is the bound.
- step 2: unsourced assumptions to carry into findings: ESL upper end (2x the Murata 0402 C0G value), bias curve of the 10 uF part applied to other X5R/X7R parts at the minimum, bead impedance at 0 A and 25 C (no DC-bias derating), LTC2292 has no supply rejection figure (0 dB credited at the ADC), TLV172 PSRR to the tune line not yet applied (step 3).
- step 2: LTspice adds 1 mohm to a bare inductor; every L is written with Rser=0.
- step 3 (effects.py, sim/effects.json): worst-case levels (typical / worst over tolerance / worst with local temperature): VCO supply FM sideband -159 / -134 / -134 dBc, spur in the IF band -188 / -128 / -127 dBFS (negligible); ADC supply -119 / -106 / -106 dBFS (0 dB credited, the 6.25 MHz fifth harmonic folds to 1.25 MHz); IF amplifier supply -130 / -91 / -91 dBFS; mixer pull-up rail -181 / -180 / -179 dBFS (bound with no mismatch credit -147 / -146 dBFS); clock supply ripple 0.02 / 0.27 / 0.26 uV.
- step 3: the tune line is the finding. The 12 V input tones of the bucks reach the TLV172 (U7) through U21 and its PSRR is only about 18 dB at 1 MHz (sheet Fig. 6 p11, 2 dB with the 20 dB gap to the 100 dB minimum): worst case 0.6 to 3 mV of 10 V ripple, tune-line deviation 6 to 10 mV (gain 2), FM index beta about 1 at 1.25 MHz (sideband -3 dBc, spur +3 dBFS through the leakage, open loop, PLL not credited); typical -39 dBc and -68 dBFS. Needs the bench (tune-line ripple at 1 MHz) and the options of step 5 (LP2985A-10, a filter on the 10 V pin of U7). Raise as a finding in step 9.
- step 3: limits spur_limit_dbm, vco_supply_ripple_max_uv and adc_headroom_db are open in limits.yaml: the analysis reports levels and chooses none; the user's spur criterion settles them.
- step 3: assumptions to carry into findings: HMC431 pushing 12 MHz/V is typical at Vtune 5 V only (worst case takes 2x, assumed); tuning-gain curve read from a graph (+-10 %), Vtune band 2.2 to 5.2 V read from the frequency curve; TLV172 and LT6232 PSRR read from graphs (+-4 and +-5 dB); LT6232 match min 79 dB over 0 to 70 C; clock: only the TCXO static frequency/voltage coefficient (+-0.1 ppm for Vcc +-5 %) is published, the dynamic supply sensitivity of Y2 and U6 is a bench item (handed to ana-06); the decimation filter is not credited; step 2's worst corner is the one that maximises the tap level, not each effect's own level, so effects.py takes the larger of the typical and worst corner per tone (the true per-effect worst would need a new corner search); mixer pull-up mismatch uses the differential half circuit of ana-04 (common-mode drive has no cross capacitors, so the credit is approximate; the no-credit bound is reported beside it).
- step 4 (compare.py, sim/compare.json): the system limits spur_limit_dbm, vco_supply_ripple_max_uv, adc_headroom_db are still open, so each effect is referred to the antenna port (level in dBFS plus the antenna power of ADC full scale, ana-04) and compared with the REFERENCE floor = the open limit's own formula kT0 + NF + 10 log10(1/T) at the as-built 100 us ramp and ana-04's lowest mixer NF: -129.9 dBm. Margins (typical / worst over tolerance / worst with local temperature, dB): VCO supply +88 / +36 / +36; mixer pull-up rail +81 / +87 / +87; ADC supply +19 / -16 / -16 (0 dB supply rejection credited); IF amplifier supply +3.5 / -6.0 / -5.7; tune line (U7 PSRR) -32 / -96 / -96; PA load-step tone -55 / -63 / -63. A reference, not a limit: the user's spur criterion settles it.
- step 4 sweep: one flag at a time from the nominal corner at every tap of every path (capacitors min/max, ESR, ESL, beads 0.75/1.25, regulator curve at its reading error); the worst corner of step 2 is above every one (check). The largest single moves: capacitors at minimum +9 to +17 dB at the leaf taps (U11, U16, U1 VP, U6 VDD, mixer 5VF), capacitors at maximum -9 to -11 dB at U10 VCC and the PA VCC2, the bead scale +-6.5 dB at U9/U13; the worst corner is +10 to +26 dB above nominal.
- step 4 PA load step (loadstep.py; LTspice agreement under 0.3 mV rms on every node, the netlist and .asc committed, sim/loadstep_*.cir/.asc): the as-built firmware keys the PA with the ramp (100 us on, 10 us off, 9.09 kHz); PA current 0.52 A typ, 0.65 A max (qpa9501 p2, the current at 24.4 dBm is unpublished, P12). Excursions are against the periodic average; worst over tolerance / local temperature totals: U22 input (5V6) 5.22 to 6.05 V / 5.14 to 6.14 V against 1.25 to 6.0 V recommended (7 V absolute): the top is 48 / 137 mV over the recommended maximum (the 5V6 overshoot is 214 mV worst, 110 mV typical, the dip 152 / 59 mV; the isolated-step bound of the sheet's eq. 14 is a 171 mV dip); mixer U29 4.62 to 5.48 V / 4.55 to 5.41 V against 4.75 to 5.25 V (static corners already out, P14: the step adds 97 mV dip and 92 to 355 mV overshoot); PA U14 4.12 to 5.73 V / 4.05 to 5.81 V against 3.15 to 5.5 V (dip 614 mV, overshoot 494 mV at a 100 ns edge, 546 / 437 mV at 4 us; the top is 231 / 312 mV over); PLL charge pump U1 VP inside 3.3 to 5.5 V (+148 mV at the top). Typical: every node inside (mixer 4.95 to 5.05 V, PA 4.61 to 5.31 V).
- step 4 PA tone in the IF band: harmonics of 9.09 kHz from the third (27 kHz) on land in 20 kHz to 2 MHz; on the mixer pull-up rail they give -43 dBFS typical and -27.6 dBFS worst (63.6 kHz; the bound with no pull-up mismatch credit is +6.4 dBFS) through ana-04's IF model; it is periodic with the chirp (a stationary line at fixed beat frequencies, zero Doppler), not noise. The dropout state of U22 (the worst case of P10) passes the 5V6 steps unattenuated and makes the worst tone.
- step 4 assumptions to carry into findings: the LD39200 closed-loop output impedance is a fit to one scope picture (Fig. 26 p14, dip 50 mV +-20 %, recovery 40 us +-20 us, 10 uF, 0.4 V headroom); the LMR51420 is the sheet's eq. 14 rule as a first-order lag of (8 cycles)/2 (the sheet says eight or more; 16 cycles gives smaller periodic excursions because the 10 us gap is shorter than the lag); the PA current edge is assumed 100 ns (no sheet figure; sensitivity 1 and 4 us); the bead models are small-signal at 0 A and 25 C (no DC-bias derating of FB4 at 0.65 A: the true bead impedance falls, the dip is then smaller); FB4 DC resistance is the vendor model's 42 mohm (no sheet on file); the static corners (ana-01) and the dynamic excursions are added worst to worst; the 12 V reflection of the step (0.35 A at the 12 V input, through FB11, U21 and U7) is not solved (finding); the PA's gain change with VCC (AM of the leakage at the chirp rate) is not shown (needs PA gain against VCC: bench item); the buck loop stability and the real step response need the bench (P18, P19).
- step 4 timing: loadstep.py about 85 s (5376 corners), compare.py about 1 s, the LTspice transients 3 s each (cached).
- step 5 (options.py, sim/options.json; nothing applied; about 90 s, mostly loadstep.py run again with FB4 swapped in memory): the model of paths.py solved with one part replaced (paths.build_path was split out of build, outputs unchanged).
- step 5 clock (P5), ripple at the Y2/U6 pins, worst over tolerance (typical / worst / local): as built 0.019 / 0.268 / 0.264 uV. Fed from 3V3A with FB1 kept: identical (ideal sources: the model cannot tell 3V3A from 3V3D, what the other rail's loads do is not in it). Fed from 3V3A with NO bead: 25.1 uV (+39 dB, the rail's own ripple). FB1 replaced by R (C1, C17, C12 = 1.2 uF stay): 1 ohm 3.2 uV (+22 dB), 2.2 ohm 1.5 uV, 4.7 ohm 0.69 uV (+8 dB), 10 ohm 0.33 uV (+1.7 dB, corner 13 kHz), 22 ohm 0.15 uV (-5 dB, corner 6 kHz). DC drop at 9.9 mA (U6 7.86 + Y2 2.0 maximum): 22 ohm 217 mV against 264 mV of room (U6, 2.97 V minimum on 3.234 V): inside but the margin is 47 mV. So a bead in the feed is worth 22 to 39 dB; an RC needs about 10 ohm to match it. The TCXO dynamic supply sensitivity is unpublished, so only ratios mean anything (bench item, ana-06).
- step 5 C308 (P5's "C308 to 100 nF") is the 10 nF DC-cut capacitor on the Y2 output (net Net-(Y2-OUT) to U6 FIN), not a supply part: not a supply-noise option, left to the finding's text.
- step 5 FB4: the netlist value field is BLM18PG181SN1D (the schematic's part), the MPN field BLM18KG221SN1D (fitted by the part choice). Both resonate with the capacitors behind them against an ideal regulator: KG221 +20.5 dB at 63 kHz, PG181 +20.1 dB at 79 kHz; both damped by 0.5 ohm of regulator output resistance (unpublished). Answer to the FB4 question: yes, the small-signal model resonates (as does FB2 +23 dB at 0.63 MHz and FB13), but at 63 kHz, far from the 0.95 to 1.25 MHz buck tones (band peak -41 dB); the excitation is the 9.09 kHz PA keying. Going back to the PG181 does not cure it: tone at the PA pin 43.3 to 38.7 nV, and the load-step PA node worsens (local worst 3.94 to 5.87 V against 4.05 to 5.81 V; recommended 3.15 to 5.5 V, so the top is 373 mV over instead of 312 mV; the cause was not isolated). No gain for the swap on this evidence.
- step 5 10 V rail with the LP2985A-10 (legacy die, 28 dB at 1 MHz from Figs. 5-20/22/24 p11, 4 dB reading error, held to 1.25 MHz; no graph above 1 MHz): tune-line ripple at U7 worst 12.6 mV against 6.8 mV with the TPS7A4901 (34 dB at 1 MHz): +5.4 dB worse; spur margin to the reference floor -101.5 dB against -96.1 dB: neither passes, the TLV172's own supply rejection (18 dB at 1 MHz) is what dominates, so the fallback does not move the P5-like tune-line finding. Regulator noise through the TLV172 supply rejection: integrated phase 6.3e-3 rad rms (TPS7A4901, 21.15 uVrms at 5 V, 10 Hz to 100 kHz) against 9.0e-3 rad (LP2985, 30 uVrms, 300 Hz to 50 kHz): both about -41 to -44 dBc, far under the buck-tone effect; sheet noise is at 5 V and 3.3 V outputs, not 10 V (not scaled: assumption). The FM sideband formula J1/J0 at beta above 1 (LP2985 +14 dBc, as built -2.7 dBc) is outside the small-signal validity: the margin to the floor is the number to quote. Needs the bench: tune-line ripple at 1 MHz, and a filter on the 10 V pin of U7 is the real option (not evaluated; a schematic change).
Verify: not run
Independent review: not recorded
Blocked: step 8: The worst-corner search in 'analysis/35_supply_noise/paths.py' gives different corner records under the venv Python than under the system Python. The headline levels are the same, but 'sim/paths.json' and 'sim/paths_cases.json' differ, so the Verify 'build_report --check' fails. Which fix do you want? (a) I make 'search()' deterministic: take the maximum over both regulator-curve flavours, or break ties by a fixed order. Then I regenerate 'paths.json' and 'paths_cases.json' and re-check the tests and the deck facts. This is a model change in step 2, so it needs its own step or a 'Directive: ana-05-audit' commit. (b) I regenerate the data once under the venv Python so Verify passes, and document './run uv run python analysis/35_supply_noise/run.py' as the run command. This hides the tie. I recommend (a), because worst-case plots that depend on the numpy version are a defect in the model.

### 2026-12-12
Unblocked: was blocked: step 8: The worst-corner search in 'analysis/35_supply_noise/paths.py' gives different corner records under the venv Python than under the system Python. The headline levels are the same, but 'sim/paths.json' and 'sim/paths_cases.json' differ, so the Verify 'build_report --check' fails. Which fix do you want? (a) I make 'search()' deterministic: take the maximum over both regulator-curve flavours, or break ties by a fixed order. Then I regenerate 'paths.json' and 'paths_cases.json' and re-check the tests and the deck facts. This is a model change in step 2, so it needs its own step or a 'Directive: ana-05-audit' commit. (b) I regenerate the data once under the venv Python so Verify passes, and document './run uv run python analysis/35_supply_noise/run.py' as the run command. This hides the tie. I recommend (a), because worst-case plots that depend on the numpy version are a defect in the model.
