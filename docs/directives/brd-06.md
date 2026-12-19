# brd-06: supply_noise, ripple and noise at every sensitive pin
Status: done
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers supply_noise && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/supply_noise/tests -q
Hardware: none

## Goal
`analysis/supply_noise/`, built from an empty folder, carries the buck tones, the PA keying step and the regulators'
own noise to every sensitive supply pin and the tune line, and turns each into a spur or a noise floor. It holds when
the eight evaluations below each have a result in `coverage.yaml`, `supply_noise.yaml` publishes the ripple on the
10 V tune rail and the sensitive supply pins, and the seven findings named below rest on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`, `layout`, `clocks`, `rf_chain`, `if_adc`. Requirements: REQ-11. Creates: nothing.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| SNS-01 | Buck ripple through each regulator to every sensitive pin | SPICE AC, rejection curves | simulation | P34, SN1, SN4 |
| SNS-02 | 12 V tones on the 10 V tune line as a VCO spur | transfer chain | calculation | P33 |
| SNS-03 | Ripple as AM and FM on the VCO, PA, gain blocks, LNAs and mixer | sensitivity times ripple | calculation | P42, SN2, SN3 |
| SNS-04 | PA keying step on 5V6, 5 V and in the IF band | compact SPICE transient | simulation | P35 |
| SNS-05 | Buck tone level at the converter | SPICE AC | simulation | I8 |
| SNS-06 | Clock supply ripple as jitter and reference spurs; digital load noise on 3V3D | sensitivity times ripple | calculation | P5, SN5 |
| SNS-07 | Receive floor set by phase noise on the TX leakage | range correlation on the `clocks` phase noise | calculation | R3 |
| SNS-08 | Regulator output noise at the VCO, tune line and gain blocks | datasheet noise density | calculation | - |
<!-- evaluations:end -->

## Steps
1. Inputs. Read the `power`, `layout`, `clocks`, `rf_chain` and `if_adc` hand-overs: buck operating points, 12 V
   input capacitance, rail voltages and loads, regulator step response, 12 V trace inductance, PLL loop transfer
   and phase noise at the 40 MHz PFD (20 MHz as the special case), front-end gain, TX leakage, IF gain and the
   board noise figure. List every sensitive supply pin from the netlist: VCO, PLL, tune amplifier U7, PA, LNAs,
   gain blocks, mixer, U45, U8, Y2 and U6.
2. Shared input, as a new file: `analysis/_shared/sim/spice/regulators_ripple.lib`, the rejection and output
   impedance of U20, U21, U22 to U25 and U39, each fitted to its datasheet curve and held flat past its last point,
   with the beads' vendor `.mod` files. FB4's netlist value and part number disagree (BLM18PG181SN1D,
   BLM18KG221SN1D): screen both and flag the row.
3. [heavy] SNS-01 and SNS-05, `sim/ripple_ac.cir` and `models/paths.py`: the transfer from each buck's switch
   tones and harmonics through regulators, beads and decoupling to every sensitive pin; the tone level at the
   converter through U45 and the `if_adc` gain. Heavy because: the rejection curves end below the buck harmonics
   and most capacitors have no vendor model, so the extrapolation and the capacitor's derating are stated as bounds,
   and the row says which one decides.
4. [heavy] SNS-02, `sim/tune_line.cir` and `models/tune.py`: 12 V tones through U21 and U7 onto the tune line,
   shaped by the PLL loop transfer, as a VCO spur on the TX and on the leakage. Heavy because: the 12 V trace
   inductance and the input ceramics form a resonance near the switching tones; sweep the inductance over the
   range `layout.yaml` gives.
5. SNS-03 and SNS-06, `models/modulation.py`: ripple as AM and FM through each part's sensitivity (VCO pushing,
   gain against supply of PA, gain blocks, LNAs and mixer); clock supply ripple as jitter and reference spurs at
   Y2 and U6; digital load noise on 3V3D, the FPGA current edge an assumption on a flagged row.
6. SNS-04, `sim/pa_keying.cir`: the PA enable step on 5V6 and 5 V, from the published step response, and its
   level in the IF band through the `if_adc` gain. The run starts from a valid operating point and shows settling
   before and after the step.
7. SNS-07 and SNS-08, `models/floors.py`: the receive floor from phase noise on the TX leakage, with the formula
   of `leakage_phase_noise_dbm_hz`, against the thermal floor of the `if_adc` noise figure; the output noise density
   of each regulator at the VCO, the tune line and the gain blocks, against that floor.
8. Publish `supply_noise.yaml`: ripple on the 10 V tune rail and at each sensitive supply pin, clock-supply folding
   included; and for each tone its frequency and the spur it makes on the TX (dBc) and in the decimated output (dBm),
   which `spurs` judges; typical and bound, with its validity range.
9. Rewrite the evidence of the seven findings from the new results and confirm, correct or close each. None is
   mandatory depth. New findings take the `SN` prefix. Check every severity against its consequence.
10. Cards for every evaluation, with a circuit picture, the equation and the verdict. Then run
    `./run uv run python tools/analyze.py supply_noise`, and look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a typical value, a worst case and its corner, and a limit with its datasheet page or requirement id.
- Every sensitive supply pin in the netlist is covered, or excluded with a reason.
- Every margin under 10 % or 3 dB, every row past the end of a datasheet curve, and every row without a usable model, carries a finding.
- Every quantity owned by another domain is read from its hand-over, never recomputed.
- Every simulated result comes from a deck in `analysis/supply_noise/`, starts from a valid operating point, shows its settling, and is checked by hand arithmetic in a test that does not call the model.
- The independent audit traces each number it samples to the netlist, a datasheet page, a hand-over or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/supply_noise/audit.yaml`.

## Out of scope
- Filters, beads, layout or regulator changes, and comparing or sizing them: findings only.
- Buck and LDO loop stability and step response (`brd-01`), the spur table (`brd-10`), power-up and power-down (`brd-03`).
- Bench readings of ripple, the TCXO's dynamic supply sensitivity and ST's LD39200 model: each needs the user, and its row says so.

## Rules
- Nothing under `kicad/` is written.
- TI parts are modelled from their datasheets in LTspice or ngspice; no TI PSpice model is used (not approved by the user), and the row states the gap.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/supply_noise/*`
- `./run uv run pytest *`
- `./run --sim-batch python3 analysis/supply_noise/*`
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
- c91a5eb brd-06 step 10: STATUS lists the supply_noise findings and stand-ins for review; evaluations page shows the audit; PLAN marks brd-06 done
- 15c8052 brd-06 step 10: audit record, two round-1 reviews and two round-2 rechecks, 23 gaps all fixed
- 6935854 brd-06 step 9: P35 headline 4.81 V (review round 3: evidence)
- d3e09d0 brd-06 step 10: rows sns04_v5f and sns03_mixer_vset_am, out-of-range and TI-gap text, cards (review round 2: G2, G3, G4, G6)
- a8fd770 brd-06 step 9: P35, P33, SN3, P14 evidence follows the round 2 numbers (review round 2: G1, G2, G3, G4)
- 120a5e5 brd-06 step 8: the 20 MHz PFD special-case tones are published per tone (review round 2: G5)
- 0705f75 brd-06 step 6: U22 dropout scaled by the total current at the step (review round 2: G1)
- 75e5b0e brd-06 step 5: mixer gain against VSET from ADL5802 Figures 5 and 29, spur flag past the IF table (review round 2: G3, G4)
- 162ce5b brd-06 step 4: the tune-line spur carries the IF gain table hold flag (review round 2: G4)
- 5c18cd2 brd-06 step 3: if_table_exceeded flags spurs past the if_adc IF gain table (review round 2: G4)
- edc0970 brd-06 step 1: inputs read U22's input current, the mixer load and the bead DCR; VSET pin reason corrected (review round 2: G1, G2, G3)
- 26e2e05 brd-06 step 7: MANUAL documents the mutool digitisers (review round 1: S7a) ./run --native python3 analysis/supply_noise/sim/digitise.py --write needs mutool.
- 2d461ad brd-06 step 10: cards follow the new numbers and findings (review round 1) SNS-01 bead card, SNS-04 and SNS-05 text; STATUS and index re-rendered (42 flagged rows).
- 8c1707d brd-06 step 9: findings P33, P34, P35, P42, P5, R3 updated, SN4 and SN5 added (review round 1: N4, S6, S8) P5 returns to C by the rule; SN4 (FB4 part mismatch) is linked to SNS-01; options of P33 rewritten from this domain only.
- c8048de brd-06 step 5: survey and rows carry limit notes, TI-gap and below-range text (review round 1: S1, S2, S7b, N3, N7) Each row names REQ-11 and its limits.yaml entry; TI parts state the missing PSpice model; FB4 rows go to SN4, bead rows to SN5.
- 7fa0004 brd-06 step 8: every tone per mechanism published, rail labels and validity text corrected (review round 1: S4, S5, N7) tone_spurs carries tones per corner; handover.py --check passes.
- f99b607 brd-06 step 7: IF edge from if_adc, LO offsets in SNS-07, damping search on the noise decks (review round 1: N7, S9) sns07 evaluates L and sin(pi f tau) at the offsets f -/+ f_b; typical margin 0.7 dB under, worst 33.2 dB over.
- e2f8801 brd-06 step 6: worst corner starts 5V6 at its minimum with U22 in dropout; QPA9501 minimum on p2 (review round 1: N2, N5) 5V falls to 4.845 V (1.70 V margin); sns04_if is 1.2 dB over (was 2.5); LD39200 dropout 0.25 V at 2 A scaled to the current.
- 5323448 brd-06 step 3: one IF gain per corner and the ESR damping search (review round 1: N1, N3) A spur is made and referred with one (channel, column) gain; the worst corner is the larger of the 50 mohm and the lossless deck; bead resonances reported.
- 57586fb brd-06 step 1: IF gain load, table end and IF band read from if_adc (review round 1: N7) inputs.py reads R_REF, the gain table end and the IF band from the hand-over; tests check them and the limits.yaml entries the rows name (S1, S2).
- b184de5 brd-06 step 1: power pins derived from the netlist and the exclusions named (review round 1: N6, S3) U14.9 (no DC feed, rf_chain R1), U11.1 and U16.1 (V_ENABLE) and the converter and PLL pins are listed with a reason; test_pins checks the fed power pins against the netlist.
- bde1e69 brd-06 step 9: SN1 linked to SNS-01, SN2 and SN3 to SNS-03; evaluation tables regenerated
- bcf1715 brd-06 step 10: STATUS.md generated block re-rendered
- 41069b3 brd-06 step 10: cards for SNS-01 to SNS-08 (circuit picture, equation, verdict) and the figures
- 538b752 brd-06 step 9: findings from the new rows (P33, P34, P35, P42, P5, I8, R3 rewritten; SN1 to SN3 added)
- 157d173 brd-06 step 8: publish supply_noise.yaml (pin ripple, tone spurs, receive floor)
- 31874f7 brd-06 step 7: receive floor from phase noise on the TX leakage and regulator noise (SNS-07, SNS-08)
- a664405 brd-06 step 6: PA enable step on 5V6 and 5 V and its lines in the IF band (SNS-04)
- 271c265 brd-06 step 5: ripple as AM and FM, clock supply jitter and reference spurs, 3V3D load noise (SNS-03, SNS-06)
- 09b85b4 brd-06 step 4: 12 V tones through U21 and U7 onto the tune line, as a VCO spur (SNS-02)
- 9c2872d brd-06 step 3: buck tones to every sensitive supply pin and to the converter (SNS-01, SNS-05)
- 2c2d18c brd-06 step 2: regulator rejection library from the datasheet curves, beads and output impedance
- ca3a919 brd-06 step 1: inputs from the five hand-overs and the sensitive supply pin list
Notes:
- audit cosmetic (r1s-9, r1n-7): sns01_psrr corner text and docstring wording, typed if_adc constants; fixed in review rounds 1-2. cardkit: the PDF running header overlaps the title; some SNS-02/SNS-07 schematic crops are small (tools/cardkit unchanged).
Verify: PASS 2026-12-19: analyze --check --breadth-only --strict-numbers supply_noise OK (89 s); pytest guards + analysis/supply_noise/tests 151 passed, status/evaluations 30 passed after render; tools/audit.py --check supply_noise ok; tools/steps.py --check brd-06 ok
Independent review: round 1: numbers (18 rows re-derived) and steps reviews; two round-2 rechecks; 23 gaps, all fixed (analysis/supply_noise/audit.yaml). Main moves: one IF gain per corner (P42 8.3 -> 0.8 dB over), 5V6 minimum start with U22 dropout, bead resonances bounded with SN5, every tone published for spurs, one severity rule for spur findings (P5 back to C).
