# brd-06: supply_noise, ripple and noise at every sensitive pin
Status: approved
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
