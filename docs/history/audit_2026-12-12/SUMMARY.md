# Audit of the analyses, 2026-12-12: summary and fix list

Asked for by the user on 2026-12-12: why the numbers move between reviews, whether every core circuit
was simulated, whether each analysis looks at the whole board first, and whether a person can review
the work. Six independent audits (Opus, read-only) ran against `RUBRIC.md`. Their full reports are
beside this file: `31_power.md`, `32_sequencing.md`, `33_rf_chain.md`, `34_if_adc.md`,
`35_supply_noise.md`, `organization.md`. Start with `organization.md` section (c), the one-page guide
to reviewing an analysis.

## Answers to the four questions

**1. Why the numbers moved.** The typical numbers did not move: the auditors reproduced them by hand in
all five analyses (for example TX 24.4 dBm, receive gain 20.5 dB, noise figure 4.6 dB, IF headroom
-7.8 dB). What moved was the worst case, for four reasons:
- The worst case was built from separate offsets stacked in code, without one stated table of what
  varies, over what range and in which combination. Each review found a factor applied at the wrong
  frequency, the wrong gain or twice (supply noise: swings of 17 and 21 dB).
- The corner search maximised an intermediate quantity (a pin voltage) and not the effect being judged.
- "By hand" tests called the model's own functions, so they could not catch a model error.
- Placeholder inputs (TX leakage level and delay, isolation) carry most of the spread (29.5 of 49 dB
  in supply noise; 14.7 of 15.8 dB of the IF headroom spread comes from RF-chain inputs) and were not
  in any corner table.

**2. Was every core circuit simulated?** No. Coverage by analysis:

| Analysis | Simulated | Judged from datasheet numbers or equations only |
|---|---|---|
| 31 power | 12 V hot plug | every buck (U17 to U19) and regulator; no loop-stability model; 12 V ripple on one capacitor of six |
| 32 sequencing | whole power tree, one transient | buck and TPS7A4901 start-up models are unvalidated |
| 33 RF chain | coupler Z1 (EM), passives | every active part; no full-chain S-parameter cascade; no bias network |
| 34 IF and ADC | small-signal IF chain | no large-signal run (the clipping transient is linear); the chirp-start step |
| 35 supply noise | passive filters | regulators by hand-read curves; IF amplifier (ADI model unused) |

**3. Whole board first?** No analysis opens with a coverage table drawn from the netlist. Each goes to
its named paths. Parts and nets never examined include: the FPGA to PLL interface across two rails
(32); LO level against the TX-port load (33); the ADC clock, reference and mode strap (34); the 1V8,
1V0, FPGA and USB supplies, the gain blocks and the low-noise amplifiers (35).

**4. Can a person review it?** Partly. Every deck has a methods group per evaluation and every circuit
has a netlist and schematic pair with an agreement test. Against that: the 31 and 32 reports do not
rebuild at HEAD, 19 of 22 LTspice schematics have no wires, there is no index of current and
superseded analyses, and the number-tracing tool guesses.

## Results that may be wrong (highest first)

| # | Analysis | What | Size of the possible error |
|---|---|---|---|
| 1 | 31 | Regulators U22 to U25 marked "Meets" on output capacitance, but the stability plot excludes ceramic ESR | status wrong; should read "Not shown" |
| 2 | 31 | Bucks run at 33 uH, 4 to 10 times the validated range, with no loop model | stability unshown |
| 3 | 31 | Board rise 72 C uses a fixed film coefficient of 10 W/m2K (18 to 22 is likely) | rise roughly halves; 32 and 34 headlines depend on it |
| 4 | 34 | Chirp-start leakage step passes the high-pass | isolation needed may be about 14 dB higher |
| 5 | 34 | Overdrive check used the wrong rail for U8 (3V3A, not 3V0) | limit 0.3 V lower |
| 6 | 33 | TX typical is 0.5 to 1.0 dB below the graph and S-parameter file | 24.4 dBm overstated |
| 7 | 33 | LO level with an open TX port, through Z1's 5 dB directivity | +4 / -6 dB, not evaluated |
| 8 | 31 | 12 V ripple 217 mV and hot-plug 42 V are single-capacitor figures | about 43 mV and 31 V on the whole node |
| 9 | 32 | Finding P26 exists only at 145 to 155 C divider temperatures | ambient margin is +17.8 mV |
| 10 | 35 | Gain-block and LNA supply modulation not evaluated | estimated about 6 dB above the floor |
| 11 | 31 | U25 headroom gap (-7 mV) missing from the summary and deck | reporting |

## Fix plan

Order: rules first, then the analyses by dependence (power feeds sequencing and IF), then the new
analyses under the corrected rules.

1. **Rules** (`docs/goals/analysis.md`, checklist, runbook template, scaffold): whole-board coverage
   table first; simulate every core circuit that has a runnable model; one corner table holding every
   worst-case factor and placeholder; search on the effect; tests written from the physics; computed
   uncertainty; the organization standard of `organization.md` section (b).
2. **Buildable and findable** (small): make 31 and 32 rebuild; `analysis/INDEX.md`; `--check` writes
   nothing tracked; stamp each report with its commit.
3. **31 power**: film coefficient; whole 12 V node in simulation; behavioural buck loop model;
   regulator status; U25 in the headline; coverage table.
4. **32 sequencing**: FPGA to PLL interface; judge every rail; restate P26 and P3 at ambient, typical
   and worst.
5. **33 RF chain**: restate TX typical; LO against TX load; second method for Z1; coverage table.
   The full S-parameter cascade waits on vendor files.
6. **34 IF and ADC**: large-signal chirp simulation; overdrive against 3V0; coverage table; uncertainty.
7. **35 supply noise**: coverage table; placeholders in the corner table; gain-block and LNA
   modulation; IF amplifier in LTspice; effect-based search; second method.
8. **Organization, larger**: wired schematics; exact number tracing; folder standard; archive of
   superseded folders (ana-11).
9. **ana-06 to ana-08** under the corrected rules.

## Needs the user

- Vendor files to fetch: ST LD39200 model; SKY65404, ADL5802 and PAT1220 S-parameters; YAT-3A+.
- Open inputs: target and range, antenna gain, TX to RX isolation, chirp, spur limit.
- Housing and airflow (sets the film coefficient and every local temperature).
- PA-keying rail excursions (finding P19) and the regulator output-capacitor question are design decisions.
