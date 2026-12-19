# brd-03: sequencing, power-up, power-down and cross-rail pins
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers sequencing && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/sequencing/tests -q
Hardware: none

## Goal
`analysis/sequencing/`, built from an empty folder, screens how the rails of the 2-RX board come up, go down and
drive each other's pins, as built. It holds when the seven evaluations below each have a result in `coverage.yaml`,
`sequencing.yaml` publishes ramp, supervisor and cross-rail compliance and the table of safe powered states that
`bringup` needs, and the sixteen findings named below rest on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`, `thermal`, `supply_noise`. Requirements: REQ-06. Creates: nothing.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| SEQ-01 | Power-up ramps, overshoot and order of the FPGA and ADC rails | compact SPICE transient | simulation | P3, P23, N6, SQ1, SQ2 |
| SEQ-02 | Supervisor release margins, U50 and U51 | corner arithmetic | calculation | P26 |
| SEQ-03 | 12 V removal: rail order, reverse voltage on regulators, ADJ pins below ground | compact SPICE transient | simulation | P25, P27, P39, SQ3, SQ4 |
| SEQ-04 | Pins driven from another rail: PLL, ADC, PA, mixer, tune amplifier, op-amp | level difference over time | calculation | P24, P29, P32, P37, P38, P40, P41, N5, SQ5 |
| SEQ-05 | USB plugged in with 12 V off | back-power path | calculation | P28, SQ6 |
| SEQ-06 | Short 12 V dip, and off-on into charged rails | compact SPICE transient | simulation | SQ7 |
| SEQ-07 | Table of safe powered states, for `bringup` | from rows 1 to 6 | datasheet | - |
<!-- evaluations:end -->

## Steps
1. Inputs. Read the `power`, `thermal` and `supply_noise` hand-overs: rail set points by case, load currents,
   12 V input and regulator output capacitance, local temperatures, ripple at the supervisor pins. From the netlist: every enable,
   power-good and supervisor connection (U50 senses 1V0 and drives U23 EN; U51 senses 1V8 and drives the U23 PG
   net), and every signal net whose driver and receiver sit on different rails.
2. [heavy] Shared input, as a new file: `analysis/_shared/sim/spice/regulators_seq.lib`, start-up, enable, UVLO,
   current limit and discharge of U17 to U25, U39, U50 and U51; then SEQ-01, `sim/powerup.cir`: ramps, overshoot and
   order of the FPGA and ADC rails over 11.4 to 12.6 V and a slow plug-in. Heavy because: no vendor model is used,
   so each regulator's start-up is built from its datasheet curves and timing, and the start from zero is the
   phenomenon studied: state it, and show every rail settles to its `power.yaml` set point.
3. SEQ-02, `models/supervisors.py`: release margins of U50 and U51, threshold and hysteresis at their tolerance,
   against the lowest final 1V0 and 1V8 less the published ripple at the sense pin.
4. [heavy] SEQ-03, `sim/removal.cir`: 12 V removal from the running state, adapter unplugged and adapter switched at
   the wall (its bulk capacitance a named assumption): fall order of the rails, OUT above IN on every regulator, ADJ
   below ground on U22 to U24. Heavy because: the order depends on each load at low voltage and on internal diodes
   the sheets do not show; the run starts from a valid operating point, and each unstated path is a flagged row.
5. SEQ-04, `models/cross_rail.py`: for every net of step 1 (ADF4158, LTC2292, PA enable, mixer, tune amplifier U7,
   U45), the level difference over time from steps 2 and 4 against the receiving pin's absolute maximum. A pin with
   no clamp-current rating is flagged, not passed.
6. SEQ-05, `models/usb_backpower.py`: USB plugged in with 12 V off, VBUS through R82 and R83 to U33 BCBUS7, and any
   path into 3V3D, against the FT2232H sheet. The USB VBUS range is not on file: name it.
7. SEQ-06, `sim/dip.cir`: a short 12 V dip over a stated range of lengths, and off-on into charged rails: supervisor
   re-trigger, regulator restart into a precharged output, FPGA power-on reset. The run starts from a valid
   operating point and shows the final state settled.
8. SEQ-07, `models/states.py`: the table of safe powered states for `bringup`: every partial state (each regulator
   output on or off, the RF and PA supplies apart from the digital side) judged safe, unsafe or not screened, each
   with the evaluation row behind it.
9. Publish `sequencing.yaml`: power-up and power-down ramps, supervisor margins, cross-rail compliance and
   `safe_powered_states`, each with typical, worst case and validity range.
10. Rewrite the evidence of the sixteen findings from the new results and confirm, correct or close each. None is
    mandatory depth. P32, N5 and N6 are judged on the board as built only. New findings take the `SQ` prefix.
    Check every severity against its consequence.
11. Cards for every evaluation, with a circuit picture, the waveforms and the verdict. Then run
    `./run uv run python tools/analyze.py sequencing`, and look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a typical value, a worst case and its corner, and a limit with its datasheet page or requirement id.
- Every regulator, supervisor and cross-rail net in the netlist is covered, or excluded with a reason.
- Every margin under 10 % or 3 dB, every pin with no rating on file, and every row without a usable model, carries a finding.
- Every partial state in `safe_powered_states` names the rows that judge it; none is safe by default.
- Every quantity owned by another domain is read from its hand-over, never recomputed.
- Every simulated result comes from a deck in `analysis/sequencing/` and is checked by hand arithmetic in a test that does not call the model.
- The independent audit traces each number it samples to the netlist, a datasheet page, a hand-over or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/sequencing/audit.yaml`.

## Out of scope
- Clamps, enable changes, supervisor or capacitor changes, and comparing or sizing them: findings only.
- Hot plug and reverse polarity (`brd-01`), overstress with all rails up and during configuration (`brd-09`), the bring-up procedure (`brd-12`).
- ST's LD39200 model and the USB VBUS specification: each needs the user, and its row says so.

## Rules
- Nothing under `kicad/` is written.
- TI parts are modelled from their datasheets in LTspice or ngspice; no TI PSpice model is used (not approved by the user), and the row states the gap.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/sequencing/*`
- `./run uv run pytest *`
- `./run --sim-batch python3 analysis/sequencing/*`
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
