# brd-05: if_adc, mixer output to the decimated samples
Status: approved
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
