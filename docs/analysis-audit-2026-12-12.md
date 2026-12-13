# Audit of analyses 31 to 35, 2026-12-12

Record of the audit the user asked for on 2026-12-12: why the numbers move between reviews, whether
every core circuit was simulated, whether each analysis looks at the whole board first, and whether a
person can review the work. Six independent read-only audits ran against one rubric. Their full
reports are kept untracked in `reports/temp/audit_2026-12-12/` (`31_power.md`, `32_sequencing.md`,
`33_rf_chain.md`, `34_if_adc.md`, `35_supply_noise.md`, `organization.md`, `SUMMARY.md`). The rules
that follow from it are in `docs/goals/analysis.md` ("Survey first, then deep dives") and
`docs/analysis-review-checklist.md` section 0.

## What the audit found

1. **Why the numbers moved.** The typical numbers did not move and were reproduced by hand in all
   five analyses. The worst cases moved because they were stacked from separate offsets in code with
   no single corner table; the corner search maximised an intermediate quantity, not the effect
   judged; "by hand" tests called the model's own functions; and placeholder inputs carrying most of
   the spread were in no corner table.
2. **Simulation coverage.** Only the 12 V hot plug (31), the power tree transient (32), the coupler
   and passives (33), the small-signal IF chain (34) and the passive supply filters (35) were
   simulated. Every converter, regulator and active RF part was judged from datasheet numbers.
3. **Whole board first.** No analysis opened with a coverage table from the netlist; each went to its
   named paths. Parts and interfaces never examined are listed in the per-analysis reports.
4. **Reviewability.** Decks carry a methods group per evaluation and every circuit has a netlist and
   schematic pair with an agreement test. Against that: 31 and 32 did not rebuild at HEAD, 19 of 22
   LTspice schematics have no wires, there was no index of current and superseded analyses, and
   `tools/where.py` guesses.

## Results that may be wrong (highest first)

| # | Analysis | What | Possible error |
|---|---|---|---|
| 1 | 31 | Regulators U22 to U25 "Meets" on output capacitance; the stability plot excludes ceramic ESR | status should read "Not shown" |
| 2 | 31 | Bucks at 33 uH, 4 to 10 times the validated range, no loop model | stability unshown |
| 3 | 31 | Board rise 72 C on a fixed film coefficient of 10 W/m2K | rise may halve; 32 and 34 depend on it |
| 4 | 34 | Chirp-start leakage step passes the high-pass | isolation needed may be about 14 dB higher |
| 5 | 34 | Overdrive check used 3V3A for U8, which is on 3V0 | limit 0.3 V lower |
| 6 | 33 | TX typical 0.5 to 1.0 dB below the graph and S-parameter file | 24.4 dBm overstated |
| 7 | 33 | LO level with an open TX port through Z1's 5 dB directivity | +4 / -6 dB, not evaluated |
| 8 | 31 | 12 V ripple 217 mV and hot-plug 42 V are single-capacitor figures | about 43 mV and 31 V on the whole node |
| 9 | 32 | Finding P26 exists only at 145 to 155 C divider temperatures | ambient margin +17.8 mV |
| 10 | 35 | Gain-block and LNA supply modulation not evaluated | about 6 dB above the floor (estimate) |
| 11 | 31 | U25 headroom gap (-7 mV) missing from the summary and deck | reporting |

## How the fixes are made

For each analysis, in the order 31, 33, 32, 34, 35 (the user, 2026-12-12): the survey is done
completely first (`coverage.yaml`, every core circuit simulated or modelled behaviourally); what it
flags is then reconciled with the original findings and the audit above; what is left is fixed; an
independent reviewer checks the result against the rules. Commits carry `Directive: <id>-audit`.
ana-06 to ana-08 are paused until this is done.

## Record of fixes

**33_rf_chain.** The survey (`analysis/33_rf_chain/coverage.yaml`, `survey: strict`) covers the tx, rx1, rx2 and mixer
sheets and their RF, LO, bias and supply nets: 113 parts and 71 nets in 36 rows, none missing, with 28 PLL-loop items left to
ana-06. Rows by method: simulated 22, behavioural 4, calculated 5, datasheet 3, not evaluated 2. New survey models:
- `survey_cascade.py`: the full-chain S-parameter network, now the model of record, judged over REQ-01 (5.6 to 5.9 GHz)
  with 5.4 to 6.0 GHz shown beside it;
- `bias_dc.py`: every bias network in LTspice, agreeing with the hand solution;
- `coupler_lines.py`: Z1 by a second method.

openEMS was rerun with 35 um copper: Z1 couples 18.1 dB, 2.8 dB stronger than the zero-thickness run (the second method gives
18.6 dB). The run with the pour as drawn showed a resonance from pour pieces cut at the domain wall and was not taken. The
survey flags the following; seven new findings record them (R18 to R24) and R16, R6, R5, R10 and R14 are amended:
- the LO depends on the TX-port load, falling to -11.4 dBm with the SMA open;
- the LNA enable pin is 0.14 V inside its minimum;
- the PA's compression at the 4.05 V supply dip;
- the PA detector's range;
- the balanced legs;
- five RF parts have no S-parameter file.

`tools/coverage.py` now flags a reference row only on its wrong side.

What remains for the user:
- the five vendor files (R24);
- the placeholders in `data/corners.yaml`;
- how the TX requirement is met (R16), since the typical of record is now short of it;
- the bench readings named in R18 to R22.

| Analysis | What changed | Old value | New value | Cause | Commit |
|---|---|---|---|---|---|
| 33_rf_chain | TX power at the SMA, typical (dBm) | 24.4 | 23.6 | typical of record on the PA's S-parameter file (30.94 dB; table 32 dB, 24.7 dBm, is the one-sided uncertainty); network cascade with mismatch, Z1 with copper | d807ca5 |
| 33_rf_chain | TX power, worst at 70 C ambient / 85 C local (dBm) | 8.3 / 7.6 | 7.8 / 7.0 | every reflection at its worst phase in the network instead of the splitter bound; band 5.6 to 5.9 GHz; resistor and DC-block inductance | d807ca5 |
| 33_rf_chain | LO at the mixer, typical (dBm) | -3.9 | -3.3 | Z1 18.1 dB with 35 um copper (+2.8 dB), PA on its S-parameter file (-1.06 dB), balun legs, routes and mismatch | d807ca5 |
| 33_rf_chain | LO at the mixer, worst at 70 C / 85 C (dBm) | -21.1 / -21.8 | -22.6 / -23.3 | mixer LO-port return loss at 10 dB (assumed), every phase, Z1 at its weak end | d807ca5 |
| 33_rf_chain | LO at the mixer, high (linear, dBm) | 10.9 | 12.1 | Z1 at its strong end with copper; PA still past its 1 dB point (3.5 to 7.0 dBm at it) | d807ca5 |
| 33_rf_chain | PLL input, typical / worst (dBm) | -4.2 / -10.1 | -3.3 / -8.9 | the TX arm's reflection returning through the star, solved in the network instead of bounded | d807ca5 |
| 33_rf_chain | Receive gain to the mixer pins, typical / worst (dB) | 22.8 / 19.6 | 23.1 / 17.2 | LNA return loss at its bound at the worst phase against the gain block, balun, band | d807ca5 |
| 33_rf_chain | Receive gain to the mixer output, typical (dB) | 20.5 | 20.8 | the network's front end with rx_path's mixer core | d807ca5 |
| 33_rf_chain | Front-end noise figure, typical / worst (dB) | 1.46 | 1.6 / 2.4 | route loss ahead of the LNA (0.14 dB) and the 18 pF block's stand-in loss | d807ca5 |
| 33_rf_chain | Noise figure to the mixer output, both sidebands, typical (dB) | 4.6 | 4.8 | the same front end through rx_path's formula | d807ca5 |
| 33_rf_chain | Z1 coupling at 5.8 GHz (dB) | 20.9 | 18.1 | openEMS with 35 um copper (zero-thickness before); second method 18.6 | 2a959ed |
| 33_rf_chain | Highest local temperature of a stage, VCO / PA-area parts (C) | 213.2 (VCO), 200.3 (gain block), 199.8 (mixer) | 155.5, 144.4, 143.6 | the power analysis's new local temperatures (`analysis/31_power/local_temperature.csv`, 171f1d6) read by the stage table; they set only the rated-range check (every stage still above its rating at the unclamped local temperature) and the 85 C clamp of the worst case, so no headline above moved (TX, LO, PLL input, receive gain, noise figure, Z1: unchanged) | rerun after 171f1d6 |
| 33_rf_chain | TX typical of record read by 30_requirements and BP-01, BP-02, BP-03, BP-11, BP-22 (dBm) | 24.4 (tx.json, the matched dB cascade) | 23.6 (survey cascade) | one number: `analysis/30_requirements/figures.py` and `tests/test_board_parameters.py` now read `sim/survey_cascade.json`; REQ-04 reads Gap (typical 0.8 dB short); BP-01 worst 7.0 (7.8 at 70 C), BP-03 Z1 18.1 dB, BP-11 4.8 typical, 4.1 to 6.8 | rerun after 171f1d6 |
