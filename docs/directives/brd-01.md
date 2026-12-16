# brd-01: power, the whole power tree screened
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Accept: user
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers power && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py tests/test_limits.py analysis/power/tests -q
Hardware: none

## Goal
`analysis/power/` grows from the prototype (rail voltage and headroom) to every rail, regulator, load
and supply passive of the 2-RX board. It holds when the ten evaluations below each have a
result in `coverage.yaml`, `power.yaml` publishes every
`power.yaml` line of `PLAN.md` Appendix A, and the 22 findings named below rest on it alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: nothing. Requirements: REQ-06, REQ-04. Creates: nothing.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| PWR-01 | Rail voltage at every supply pin, regulator headroom | corner arithmetic, SPICE DC tree | simulation | P10, P14, P15, P16, P17, R20, I13 |
| PWR-02 | Load current per rail and the 12 V total, with the PA, J2, SD and USB | sum of datasheet typical and maximum | calculation | P12, P13 |
| PWR-03 | Bucks U17-U19: on-time, fold-back, ripple, inductor peak against saturation | datasheet equations | calculation | P1, P2† |
| PWR-04 | Buck loop phase margin and start-up peak | behavioural SPICE | simulation | P18† |
| PWR-05 | Regulator output capacitance and stability, U20-U25 and U39 | derated value against the datasheet window | calculation | P6, P11, P36† |
| PWR-06 | Load-step response per rail, PA enable included | behavioural SPICE | simulation | P19 |
| PWR-07 | 12 V input: steady range, hot plug, plug-in current, reverse polarity, capacitor ripple current | compact SPICE, datasheet limits | simulation | P4†, P20, P21, P22†, P31 |
| PWR-08 | Ratings on the rails: capacitor voltage, bead current, resistor and LED power | stress against rating | calculation | T5 |
| PWR-09 | Overload or short on each regulator output | current limit against inductor, bead and source | calculation | P43 |
| PWR-10 | Dissipation per part, published for `thermal` | from rows 1 to 3 | calculation | - |

† A finding `PLAN.md` names as mandatory depth: it is screened here, stays flagged and cannot be closed in this step.
<!-- evaluations:end -->

## Steps
1. Clear the old analyses out of the shared inputs first, in a commit of its own, because a later edit
   would make every finished domain stale. In `spec/limits.yaml`, `spec/targets.yaml`,
   `spec/regulatory.md` and the shared tools a domain hashes (`tools/limits.py`, `targets.py`, `whatif.py`,
   `coverage.py`, `freshness.py`, `analysis_kit.py`): give each limit its real source, and point `verifies:`
   at the `brd-*` directive whose evaluation uses it. Update the id pattern in `tests/test_limits.py`.
   Extend the old-reference guard of `tests/test_architecture.py` to these files. No value changes.
2. PWR-01: carry the prototype over. Read every constant again in its PDF, drop the "prototype"
   wording from `README.md` and `cards.yaml`, and extend `coverage.yaml` so that every rail, regulator and
   supply passive in the netlist is a row, or is excluded with a reason.
3. PWR-02 and PWR-10, `models/loads.py` and `models/dissipation.py`: typical and maximum current of every load,
   each with its datasheet page; the sums per rail and at 12 V; the dissipation of every part on the rails.
   The FPGA is taken at its rated 100 C junction. What no datasheet gives (the QPA9501 current at power, the
   J2 allowance) is a named assumption on a flagged row.
4. PWR-03, `models/bucks.py`: on-time against the minimum, fold-back frequency, ripple current, and inductor
   peak against saturation, over 11.4 to 12.6 V and the component tolerances.
5. [heavy] PWR-04 and PWR-06, with `sim/` decks and a new `_shared/sim/spice/regulators_ac.lib`: phase margin,
   start-up peak and load-step response of each buck, and the step response of each regulator, the PA turning
   on included. Heavy because: the LMR51420's inner loop is not published, so the behavioural model has to be
   built from the datasheet, its limits stated, and its result checked by a second method.
6. PWR-05, `models/output_caps.py`: capacitance at each regulator output, derated for bias, tolerance and
   temperature, and its ESR, against the datasheet's stability window.
7. [heavy] PWR-07, `models/input_rail.py` and a hot-plug deck: steady range, plug-in peak and current, reversed
   supply, and ripple current in the input capacitors. Heavy because: the ringing depends on the ceramics'
   loss of capacitance with voltage and on a cable nobody has measured; the cable is swept over a stated range.
8. PWR-08 and PWR-09, `models/ratings.py` and `models/faults.py`: capacitor voltage, bead current, resistor and LED
   power against their ratings at the board ambient (`thermal` applies the local temperature); then each
   regulator output overloaded or shorted, against its inductor, its bead and the source.
9. Publish `power.yaml`: the prototype's three quantities, plus load currents, buck operating points, 12 V input
   capacitance, derated output capacitance and ESR per regulator, step responses and dissipation, each with typical and worst case and its validity range.
10. Rewrite the evidence of the 22 findings from the new results and confirm, correct or close each. P2, P4,
    P18, P22 and P36 stay open with a `next_step:`. New findings take the next free `P` number. Check every
    severity against its consequence.
11. Cards for every evaluation, with a circuit picture, the equation and the verdict on each. Then run
    `./run uv run python tools/analyze.py power`, and look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a typical value, a worst case and its corner, and a limit with its datasheet page or requirement id.
- Every part on a rail in the live netlist is covered, or excluded with a reason.
- Every margin under 10 % or 3 dB, and every row without a usable model, carries a finding.
- Every simulated result comes from a deck in `analysis/power/` and is checked by hand arithmetic in a test that does not call the model.
- No limit value in `spec/` changed in step 1.
- The independent audit traces each number it samples to the netlist, a datasheet page or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/power/audit.yaml`.

## Review
- Open `reports/cards/power/` (the PDF): the attention list, the buck stability and hot-plug cards, and the findings rated A. This report is the pattern for the ten domains after it, so say what should change in its layout or depth.
- Check the assumptions that stand in for something only you can supply: the J2 allowance, the adapter cable and the PA current.

## Out of scope
- Local and junction temperatures (`brd-02`), power-up and power-down order (`brd-03`), ripple and noise at the loads (`brd-06`).
- Comparing or sizing a fix, and any new `deep/` folder. The prototype's P10 deep dive stays and must agree with the new survey.
- ST's LD39200 model, the adapter cable measurement and the J2 load limit: each needs the user, and its row says so.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python tools/limits.py *`
- `./run uv run python analysis/power/*`
- `./run uv run pytest *`
- `./run --sim-batch python3 analysis/power/*`
- `./run --sim python3 analysis/power/*`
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
