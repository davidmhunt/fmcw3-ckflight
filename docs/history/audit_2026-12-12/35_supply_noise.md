# Audit of analysis/35_supply_noise (ana-05), 2026-12-12

Scope of this audit: rubric sections A (whole-board coverage), B (order of the report) and C.3 (why the numbers moved).
C.1, C.2 and C.4 are covered only where they explain C.3; another reviewer is checking the latest numbers in parallel.
Every number below has its source file. The netlist is today's `kicad/fmcw3.kicad_sch`, exported with `kicad-cli sch export netlist`
into the scratchpad.

## Summary

1. The analysis covers 6 chosen paths well (3V0, 3V3A, 5V, 10V, ADC3V0, 3V3D through FB1), but it is not a whole-board evaluation. U23 (1V8), the 1V0 rail past the buck, the FPGA, USB (FB12, FB14, FT2232H), FB11 and C64 at the 12 V input, the mixer's own supply and VSET pins, and the ADC's OVDD and VCM are never mentioned.
2. Five loads get a ripple level at their pin and no consequence: the RX gain blocks U9/U13 (26 uV worst), the LNAs U11/U16 (2.9 uV), the PLL supplies U1 AVDD (25 uV) and VP (14.7 uV), and the PA VCC2 (`build/taps.csv`). A rough estimate of mine puts gain-block AM on the TX leakage near or above the reference floor. That effect is not range-correlated, so it can be larger than the VCO spur the report clears.
3. LTspice re-solves only the passive network of the 6 path circuits and the 3 averaged load-step circuits. Every regulator, and the TLV172 and LT6232 supply rejection, is a datasheet curve read by eye. LTspice gets the same curve as an `E ... FREQ` table, so it does not check them. The bucks, the effects chain and the referral to dBm have no second method. The LT6232 has a vendor LTspice model and it is not used.
4. Order: the deck has a system picture on slide 4, but it shows only the 6 paths. No slide and no section lists every rail and load with a status. The writeup goes from a Summary of chosen effects straight to per-method results. The whole-board result (the bottom line) only arrives on slide 34 of 53.
5. The numbers moved by 17 to 31 dB in each review round because each worst case was built from separate ad-hoc offsets per factor, with no factor budget at one frequency and no plausibility gate. The worst direction was never derived from the check's reference plane, and the second method re-ran the model's own formula. The dominant spread factors today (TX leakage level and delay, 29.5 of the 49 dB between typical and worst on the tune line) are placeholders that appear in no corner table and in no uncertainty.

## A. Whole-board coverage

### A.1/A.2 Every rail, regulator, bead and sensitive load (from the netlist)

Methods: "nodal" = numpy AC nodal solve in `paths.py`. "LTspice-net" = the same circuit in LTspice with the regulator as the same
PSRR table (`sim/paths_*.cir`), so it checks only the passive network solve. "curve" = a datasheet graph read by eye. "analytic" = a Python
formula. "tap only" = a ripple level at the pin, no consequence and no criterion.

| Item (refdes, net) | Evaluated? | Method | Second method | In report? |
|---|---|---|---|---|
| U17 LMR51420 1V0 buck, L5, /1V0 | Ripple at the buck output and the fold-back only | analytic (`sources.py`, ana-01 equations) | Fourier series test (same equations) | Sources slide; missing from the system picture |
| /1V0 loads: U30 VCCINT, VCCBRAM; U50 sense | No | not at all | none | Not mentioned |
| U18 LMR51420 3V8 buck, L6, /3V8 (8 x 10 uF) | Yes, as the source of 5 paths | analytic | Fourier test | Yes |
| U19 LMR51420 5V6 buck, L7, /power/5V6 | Yes (ripple, PA load step) | analytic; averaged first-order lag for the step (sheet eq. 14, "8 cycles" chosen) | LTspice transient of the same averaged circuit | Yes |
| 12 V node /power/12V (C60-C62, C70, C71, C89) | Yes (c1cac7c) | nodal, current injection | LTspice-net (`paths_10V.cir`) | Yes |
| FB11 (MPZ2012S101A) + C64 + external 12 V source impedance | No | not in the AC model (named only in `loadstep.py` text) | none | Not mentioned |
| PA step reflected onto 12 V (via FB11, U21, U7) | No | stated as not solved | none | Log note only |
| U20 LP5907-3.0 to /3V0 | Yes | curve (PSRR); output impedance unpublished, so ideal | LTspice-net (same table) | Yes |
| U24 LD39200 to /3V3A | Yes | curve; ideal output | LTspice-net | Yes |
| U25 LD39200PU33 to /3V3D | Buck ripple only | curve; ideal output | LTspice-net | Yes |
| /3V3D digital load current (U30 VCCO, U33, U40, U32, U8 OVDD) as a noise source into FB1 and the clock | No | not at all | none | Not mentioned |
| U39 LP5907-3.0 to /fpga/adc/3V0 | Yes | curve; the worst tone is the 6.25 MHz 5th harmonic, outside the read graph (the rejection is held, then 0 dB: `paths.py` docstring) | LTspice-net | Yes |
| U22 LD39200 to /5V | Yes | curve (ripple); output impedance fitted to one scope picture (Fig. 26 p14) for the step | LTspice transient (same fit) | Yes |
| U21 TPS7A4901 to /10V | Yes | curve +-3 dB | LTspice-net | Yes |
| U23 LD39200 to /1V8 (U30 VCCAUX, VCCADC; U51 sense) | No | not at all | none | Not mentioned |
| FT2232H internal 1V8 regulator (/fpga/usb/1V8) | No | not at all | none | Not mentioned |
| FB1 to Y2, U6 (clock, P5) | Yes (level and options) | nodal, Murata model | LTspice-net | Yes; effect "Not checked yet" (sensitivity unpublished) |
| FB2 to U1 VP (charge pump) | Tap 14.7 uV worst; DC range under the step | nodal; load step | LTspice-net / transient | Level and range only; no ripple effect on the pump or tune line |
| FB3 to U10 VCO VCC | Yes, pushing to FM spur | nodal + analytic; pushing x2 worst (assumed) | LTspice-net for the path only | Yes |
| FB4 to U14 VCC2/VCC3 (PA) | Tap 0.043 uV; load step; resonance question | nodal, KG221 model | LTspice-net / transient | Yes |
| PA VCC1 (via R302 27 ohm) and VCC3_9 (C306) | No separate tap | not at all | none | Not mentioned |
| PA supply AM/PM (gain vs VCC on the TX leakage) | No | stated as a bench item | none | Log note only |
| FB5, FB7 to U9, U13 TRF37A73 RX gain blocks | Tap 26.3 uV worst (`build/taps.csv`) | nodal | LTspice-net | Tap level only, no effect |
| FB6+L2+R22, FB8+L4+R23 to U11, U16 SKY65404 LNAs (VCC and V_ENABLE) | Tap 2.9 uV worst | nodal | LTspice-net | Tap level only, no effect |
| FB13 to /mixer/5VF: pull-ups R51-R54 | Yes, dBFS through the IF model | nodal + analytic (ana-04 model) | direct nodal-solve test | Yes |
| FB13 to /mixer/5VF: U29 VPOS (mixer's own supply) and VSET via R49 2k (sets the bias current) | No | not at all | none | Not mentioned |
| U45 LT6232 V+ on /3V3A (IF amplifier) | Yes | curve +-5 dB, assumed 6 dB match, noise gain 11 as a bound | none independent (test re-implements the formula) | Yes |
| U1 ADF4158 AVDD/DVDD/SDVDD on /3V3A | Tap 25.1 uV worst | nodal | LTspice-net | Tap level only. Not handed to ana-06 (ana-06 receives only the clock supply, `docs/directives/ana-06.md` l.41) |
| U7 TLV172 V+ on /10V (tune line) | Yes | curve +-4 dB, assumed 3 dB GBW spread | test re-implements the formula | Yes, headline |
| U8 LTC2292 VDD on /fpga/adc/3V0 | Yes | 0 dB rejection credited (a bound) | test re-implements the formula | Yes |
| U8 OVDD on /3V3D; VCM (/ADC_VCMA drives U45 + inputs) | No | not at all | none | Not mentioned |
| FB12, FB14 to FT2232H VPHY, VPLL (USB) | No | not at all | none | Not mentioned |
| U50, U51 supervisors (ripple against the reset threshold) | No | not at all | none | Not mentioned (arguably sequencing) |
| Effects chain (pushing/tuning to FM, leakage beat, folding, dBFS to dBm referral) | Yes | analytic | Only the beat sideband has a numerical-mixer test. The referral, folding and worst selection have none | Yes |

Summary of the split:
- Re-solved in LTspice: the passive networks of 6 paths (typical and worst corner per tap, `sim/paths_sim.json`) and 3 averaged
  load-step transients (`sim/loadstep_*.cir`). The agreement is under 0.3 mV rms (README). That proves the numpy solver only. The regulator
  in both solvers is the same digitised curve.
- Rejection curves only (no circuit model, no output impedance): U20, U24, U25, U39, U21, and U22 for ripple. U22 for the step is a
  one-picture fit. The TLV172 and LT6232 supply rejection are also hand-read curves with assumed spreads.
- Bucks: datasheet equations only. They are never simulated, not even as an open-loop switch model.

### A.3 Core circuits not simulated though feasible

1. **IF amplifier U45 (LT6232) with its real circuit.** ADI ships an LT6232 model with LTspice, and ADI macromodels normally include supply
   rejection. An AC run from V+ to the differential output would replace three things: the graph read at +-5 dB, the assumed 6 dB
   opposite-sign match, and the noise-gain-11 "upper bound". The verdict is 4.3 dB above the floor (`build/effects.csv`), well inside those
   assumptions. Value high, effort small.
2. **12 V node with the three bucks as open-loop switches** (ideal switch plus diode or sync FET at a fixed duty and frequency, the L5-L7
   inductors, every input capacitor, FB11 + C64 and a source impedance). This needs no TI model. It would be a second method for the node tone, which
   sets the headline tune-line number, and it would show the three free-running converters' beats. The 15.4 dB "local capacitor bound"
   (`sim/effects.json` uncertainty.tune.capacitor_bound_db) is the largest stated uncertainty. Layout decides it, but the circuit part can
   be pinned. Effort medium.
3. **Behavioural LDO models** (error amplifier with GBW, pass device, output capacitor and ESR), fitted to each sheet's PSRR and load-transient
   figures, for the LP5907, LD39200 and TPS7A4901. This gives the output impedance (today ideal, which removes the bead-resonance damping and
   the load-current noise) and a physical roll-off beyond the graph, where the ADC's 6.25 MHz worst tone sits. TI PSpice is not allowed. ST
   may publish a model for the LD39200 (worth checking). Effort medium.
4. **A time-domain behavioural FMCW chain in Python**: VCO with tune and supply modulation, TX leakage delayed by tau, mixer, IF filter, ADC
   sampling with folding, FFT, and referral to the antenna port by a target injected at the same beat. That is the independent check of
   exactly the error classes the two review rounds found: the frequency mix, the referral frequency, the low or high gain direction, and
   range correlation. Effort medium.
5. **Gain-block and LNA supply AM** (U9/U13, U11/U16): an analytic effect from the TRF37A73 and SKY65404 gain-versus-VCC curves. My rough
   estimate assumes 1 dB of gain per volt, an ASSUMED figure because the sheet curve must be read. With 26.3 uV at U9/U13 that gives
   m = 0.115 x 26.3e-6 = 3.0e-6, a sideband of -116 dBc on the leakage. With the leakage at -7.1 dBm (high case, `analysis/33_rf_chain/overload.json`)
   it is -123.5 dBm at the antenna port, 6 dB above the -129.9 dBm floor. AM is not suppressed by range correlation, which takes 22 to
   43 dB off the FM spurs at 1 MHz and tau = 1 to 10 ns. So this path can matter more than the VCO supply the report clears. Effort small.
6. **TLV172 tune-line amplifier**: TI's model is encrypted. A generic LTspice op-amp with GBW 10 MHz does not model supply rejection, so it
   would add nothing independent. The bench (tune-line ripple at 1 MHz) is the right check, as the report already says.
7. **Buck load step**: a switching LTspice model with a behavioural current-mode loop for U19. It would replace the "8 or 16 cycles" lag
   choice, which the Log says changes the periodic excursions. Effort medium.

### A.4 On the board, in this subject, never mentioned

U23 and the /1V8 rail (FPGA VCCAUX, and VCCADC if the XADC is used); the /1V0 rail past the buck output; the FPGA, USB, flash and EEPROM as
current-noise sources on /3V3D, the rail that feeds the clock through FB1 (P5); FB12 and FB14 (USB PHY and PLL); FT2232H VREGOUT;
the 12 V input filter FB11 + C64 and the external supply impedance; the ADL5802 VPOS and VSET (R49 from 5VF) as supply-sensitive pins in their
own right; LTC2292 OVDD and VCM; PA VCC1 (via R302) and VCC3_9; the TPS3808 supervisors. The "Not covered" row of the purpose
slide (`deck.yaml` l.18) names none of these.

## B. Order of the report

Writeup headings, in order (`writeup.md`): "1. Summary" (the answer for the 7 chosen effects), "2. Method" (3 sentences), "3. Results":
"3.1 Sources", "3.2 Paths", "3.3 Effects", "3.4 Load step", "3.5 Options", then "4. What this analysis cannot show", "5. Reproducing".

Deck slide titles, in order (`deck.yaml`): "Purpose and scope", "How it was checked", "System picture: the supply paths and their
findings", "Corners: what varies and the worst case", "Corners: the anchor each model was compared with", "Methods", 25 method slides
(Sources, Paths, Effects, Load step, Options, five each), "Results and decisions", "Bottom line: 1 gap, 2 above, 1 unchecked, 3 below"
(slide 34), "Bottom line (2 of 2)", "Decisions", then item slides, "Risks and actions", "Backup".

Verdict: the report goes straight to chosen concerns. Its scope is the six paths of the directive, not the board. The system picture
(`figures.py` l.383-399) draws 3 sources (U18, U19, 12 V) and 6 regulators. U17/1V0 and U23/1V8 are not drawn, and neither are the 3V3D
digital loads or USB. The VCO, LNA and gain-block row carries only "VCO: x dB". Nowhere in the writeup or deck is there a table where
every rail and sensitive pin has a level, an effect, a method and a status, including "not evaluated, why". The deck standard asks the
system picture for "each rail, its source and its load current" (`docs/design-review-decks.md` l.58). This picture does not meet that.
The whole-board answer (the bottom line) is on slide 34, after 25 method slides.

To add or reorder:
1. A "Coverage: every rail and supply-sensitive pin" table, as writeup section 2 and as the slide right after the system picture. One
   row per item of the A.1 table, with: ripple at the pin (typical/worst), effect and level, method (LTspice / nodal / curve / none),
   second method, status (Above / Below / Not evaluated, with a reason).
2. A redrawn system picture with every regulator (U17-U25, U39, FT2232H VREGOUT), every bead (FB1-FB8, FB11-FB14), and every load group,
   each coloured by status. Grey means not evaluated.
3. Only then the deep dives: tune line, PA keying, IF amplifier, ADC, clock. The Methods-first rule (`docs/design-review-decks.md`
   "Order of the deck") can stay. The coverage slide belongs in item 3 ("How it was checked, the system picture and the corners"),
   before the Methods.

## C.3 Why the numbers moved so much

Margins under the reference floor (-129.9 dBm), worst over tolerance and supply. Read from `sim/compare.json` at each commit
(`git show <c>:analysis/35_supply_noise/sim/compare.json`):

| Effect | step 4 (91e339d) to a33b4a8 | c1cac7c (round 1, 15:59) | 35afaef (round 2, 17:25) |
|---|---|---|---|
| Tune line, worst | -96.1 dB (+3.3 dBFS) | -65.3 dB (-27.5 dBFS): moved 31 dB | -65.3 |
| Tune line, typical | -31.7 | -16.4: 15 dB | -16.4 |
| IF amp supply, worst | -6.0 | +16.9: 23 dB, sign flip | -4.3: 21 dB, flipped back |
| IF amp supply, typical | +3.5 | +3.5 | +24.9: 21 dB |
| ADC supply, worst | -16.0 | -16.0 | +0.9: 17 dB, sign flip |
| Mixer pull-ups, worst | +87.5 | +87.5 | +77.7: 10 dB |
| PA keying tone, worst | -63.2 | -63.2 | -72.9: 10 dB |

### Round 1, c1cac7c: three model errors in the tune line, one in the IF amplifier

Rough split of the 31 dB on the tune line, from the diffs of `effects.py` and `paths.py`:
- **About 13 dB: a DC spec gap applied at 1 MHz.** The worst TLV172 rejection was the curve less 20 dB (120 typical minus 100 minimum, a DC
  figure). At 1 MHz the curve is 18 dB, so the worst became 2 dB, close to no rejection at all. It is now 7 dB less (4 dB reading plus an
  ASSUMED 3 dB GBW spread). For the LT6232 the same error took 31 dB off (110 minus 79, the DC match gap). It is now 8.1 dB, which gives the
  23 dB move.
- **About 15 dB: the 12 V source.** The old source was a voltage, ana-01's ripple across each converter's local capacitors only, applied as
  the whole node's voltage. Now the input current goes into all six capacitors of /power/12V, and the old figure is kept as a 15.4 dB
  "upper bound". The typical moved 15 dB as well, which isolates this term, because the PSRR change applies only to the worst case.
- **About 2 to 3 dB: frequencies mixed.** In the old `levels()`, `sum(per_ref.values())` added the tones of the three converters, at
  different frequencies, into one level. The old `tone_table()` applied one amplitude per converter at the min, typ and max
  frequencies. Source, path and amplifier were not evaluated at one frequency.

### Round 2, 35afaef: worst-case direction and reference plane

- **Wrong direction and wrong unit.** A ripple that enters after the mixer is a fixed voltage at the ADC. Referred to the antenna port it
  is largest at the LOW gain, but the model took the HIGH gain and chose the worst tone by dBFS while the check is in dBm. The built-in
  guard (`check()`: worst at least typical) compared dBFS, so it passed while the dBm "worst" sat below the typical. This moved the PA tone
  10 dB and the mixer 10 dB, and part of the IF amplifier change.
- **Wrong referral frequency.** The full scale was referred to the antenna port with the IF gain at the tone's own frequency (6.25 MHz,
  5.5 MHz, deep in the IF filter's roll-off) rather than at the folded output frequency where the tone lands. That overstated the level by
  17 dB for the ADC (-113.9 to -130.8 dBm) and 21 dB for the IF amplifier typical (-133.4 to -154.8 dBm).
- **A missing term.** The 6 dB opposite-sign match of the two LT6232 amplifiers was added to the worst case.

### What in the method allowed it

1. **No factor budget.** Each worst case was built as separate offsets inside code (`tlv_psrr_db`, `lt_psrr_match_db`, `tone_set`).
   No table showed, for one headline, every factor at one frequency and one corner with its typical-to-worst step and the physical reason
   for it. The corner slide still has no row for the TX leakage level and delay. Yet they are the largest factors today. On the tune line, typical -113.5 dBm against worst
   -64.6 dBm (`sim/effects.json`) is 49 dB. 21.1 dB of that is the delay (1 ns typical against 10 ns worst, placeholders of the antenna,
   `overload.json` delay_basis "assumed") and 8.4 dB is the leakage level (-15.6 against -7.1 dBm). The stated tune uncertainty of 20.5 dB
   (`sim/effects.json` uncertainty.tune) contains neither.
2. **No plausibility gate.** Step 3 logged "+3 dBFS through the leakage" and "beta about 1" as "the finding" (`docs/directives/ana-05.md`,
   step 3 note). A spur above ADC full scale from millivolts of 12 V ripple, an op-amp with 2 dB of supply rejection, and a small-signal
   formula at beta near 1 should each have stopped the step. The upstream board running on hardware is an anchor the audit rules allow.
   The anchor slide says "Effects: none".
3. **The worst direction was not derived from the check.** The rule says "judged at the worst case" but not "in the unit and at the
   reference plane of the check". The guard tested the wrong unit.
4. **The second method was the same method.** The tests marked "by hand" (`tests/test_supply_noise.py` l.415, l.511) re-implement the
   model's own construction, with the same shifts, the same frequency choice and the same tone selection. Each review commit rewrote them
   to the new construction (c1cac7c +136 test lines, 35afaef +130). They pinned whatever the model did. The LTspice check covers only the
   passive network, so nothing independent touched the effects or the referral.
5. **Worst corner searched on the wrong quantity, and still is.** Step 2 searches the corner that maximises the tap voltage, not the effect.
   The Log already says so: "the true per-effect worst would need a new corner search". `effects.py` patches this by taking the larger of the
   typical and worst corner per tone, then adds the gain-direction loop. That is a hand-made patch, not a joint search, so the next
   reviewer can move the numbers again.
6. **Review history not in the Log.** The ana-05 Log has no entry for either review round. The step-3/4 notes still carry the superseded
   numbers (tune -96 dB, ADC -16 dB, IF amplifier -6 dB). It also reads "Verify: not run", "Independent review: not recorded". The
   before/after and the cause exist only in commit messages.
7. **Verdict words inside the uncertainty.** The ADC is at +0.9 dB and called "Below reference floor" (`deck.yaml` bottom line row 5). The
   IF amplifier is at -4.3 dB against a 5 dB curve error plus the assumed match term. The deck's own "Marginal: within the uncertainty" rule
   cannot be applied to reference-floor rows under the new status words. Both of these numbers flipped sign today.

### What would have caught it before review

A one-page budget per headline (every factor at one frequency, typical and worst, with its source and why the step holds at that
frequency), a plausibility gate, and an independent time-domain or LTspice check of the effect chain. The budget alone exposes the DC gap
at 1 MHz, the summed tones, the 21 dB placeholder delay and the referral frequency.

## Other observations (brief, for the parallel reviewer)

- The corner slide says the regulators use "rejection and output impedance from the datasheet curves" (`deck.yaml` "Regulators" row).
  `paths.py` says the output impedance is unpublished and ideal. The slide is wrong.
- Bottom-line row 1 "PA keying tone" has the status "Gap" with the key number "-57.0 dBm against -129.9 dBm", a reference-floor
  comparison. 35afaef's own rule says such a comparison is never a Gap. The Gap belongs to the rail-range dependents. The item slide says
  "Result: Above reference floor". The row mixes the two.
- The ADC worst tone (6.25 MHz) rests on the U39 rejection held beyond its graph (`paths.py` HOLD rule). Check how much of the 0.9 dB that is.

## Recommended fixes

1. **High.** Add a whole-board coverage table (the A.1 rows) as writeup section 2 and as the slide after the system picture, and redraw
   the system picture with every regulator, bead and load group, coloured by status. Effort small to medium.
2. **High.** Put the TX leakage level and delay in the corner table and in the tune-line and VCO uncertainty (29.5 of the 49 dB spread).
   Say on the tune-line slide that the worst stacks the 10 ns delay placeholder with the high leakage. Effort small.
3. **High.** Evaluate the RX gain-block and LNA supply AM (U9/U13 at 26 uV, U11/U16 at 2.9 uV) from the sheets' gain-versus-VCC curves;
   my rough estimate puts it about 6 dB above the floor at the worst case. Effort small.
4. **High.** Simulate the U45 IF-amplifier stage in LTspice with ADI's LT6232 model (supply ripple to the differential output). The verdict
   (-4.3 dB) sits inside the assumed terms and has flipped sign twice. Effort small.
5. **High.** Search the worst corner on the effect level at the antenna port, with the gain direction inside the search. Drop the "larger
   of typical and worst per tone" patch. Effort medium.
6. **High.** Add an independent second method for the effect chain: a time-domain FMCW model (modulation, delay, mixer, IF filter,
   folding, referral by an injected target). Write its tests from the physics, not by copying the model's construction. Effort medium.
7. **Medium.** Evaluate, or hand off in writing, the ADF4158 AVDD (25 uV) and VP (14.7 uV) ripple as PLL spurs. Today ana-06 receives only
   the clock supply. Effort small.
8. **Medium.** Model /3V3D load-current noise (FPGA I/O, FT2232H, flash) through U25's output impedance into FB1. It is probably the real
   noise source for P5, and the model holds only the buck ripple through an ideal LDO. It needs a behavioural LDO output impedance. Effort medium.
9. **Medium.** Open-loop switching LTspice of the three bucks on the 12 V node with FB11, C64 and a source impedance, as a second method for
   the tune-line source. Effort medium.
10. **Medium.** Add the ADL5802 VPOS and VSET supply sensitivity (bias and conversion gain) alongside the pull-up path. Effort small to medium.
11. **Medium.** Do not give a status word to a reference-floor result inside its uncertainty: say "at the floor, within X dB" (the ADC at
    +0.9 dB, the IF amplifier at -4.3 dB). Effort small.
12. **Medium.** Log both review rounds in the ana-05 Log with before/after numbers and causes. Mark the step-3/4 notes as superseded.
    Effort small.
13. **Low.** Mention, with a reason, what is out of scope: U23/1V8, /1V0 loads, USB beads FB12/FB14, supervisors, OVDD/VCM, PA
    VCC1/VCC3_9. Fix the corner-slide "output impedance" wording and the "Gap" on bottom-line row 1. Effort small.

## What the next analyses should do differently

1. **Coverage first.** Before any model, list every rail, regulator, bead and supply-sensitive pin from the netlist, each with a planned
   method or a reason to skip. The report opens with that table filled in.
2. **A factor budget per headline.** Every multiplicative factor at the same frequency, corner and temperature, typical and worst, each
   with its source and the reason its typical-to-worst step holds at that frequency. It goes on a slide. A datasheet DC minimum is never
   applied at a frequency.
3. **Worst direction from the check.** Derive it from the check's unit and reference plane. Assert "worst at least typical" in that unit.
4. **Plausibility gates before reporting.** Stop when a level is above ADC full scale, a small-signal formula is used outside its range
   (beta near 1), a rejection is a few dB where physics says tens, or a result would make the working upstream board unusable.
5. **Search the corners on the effect, not on an intermediate quantity.**
6. **The second method must be independent:** a different solver or physics (time-domain chain, vendor SPICE model, LTspice with the real
   part), not a test that re-implements the model. Tests that move in the same commit as the model they check are not a second method.
7. **Placeholders are corners.** Every placeholder input (leakage, delay, isolation) is a row of the corner table and of the uncertainty.
   Its share of the typical-to-worst spread is stated.
8. **No verdict word inside the uncertainty**, and the uncertainty must cover the typical-to-worst spread drivers.
9. **Log every review fix that moves a headline by more than 3 dB** in the directive Log, with before, after and cause.
