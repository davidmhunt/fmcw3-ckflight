# brd-02: thermal, local and junction temperatures and the BOM rating audit
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers thermal && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/thermal/tests -q
Hardware: none

## Goal
`analysis/thermal/`, built from an empty folder, turns the dissipation `power` publishes into a local
temperature for every part of the 2-RX board, a junction temperature for every part that makes heat, and a
rating check of every BOM line, in still air (10 W/m2K) and vented (20 W/m2K) side by side. It holds when the
three evaluations below each have a result in `coverage.yaml`, `thermal.yaml` publishes local temperature per
part, the FPGA junction temperature and the BOM rating checks for both cooling cases, and the six findings
named below rest on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`. Requirements: REQ-05. Creates: nothing.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| THM-01 | Board heat balance and local temperature per part, 0 to 70 C and the -40 to 85 C goal, and the cooling each limit needs | plate model, still air (10 W/m2K, pessimistic) and vented (20 W/m2K, the likely drone case) side by side | calculation | P9, T11 |
| THM-02 | Junction temperature of every heat-making part, FPGA at most 100 C | thermal resistance on local temperature | calculation | T2, T7, T8, T9, T10 |
| THM-03 | Temperature rating of every BOM line | rating against local temperature | calculation | T1, T3, T4 |
<!-- evaluations:end -->

## Steps
1. Inputs, read and not recomputed: dissipation per part and case from `analysis/_shared/handover/power.yaml`;
   the two film coefficients and the FPGA 100 C bound from `analysis/_shared/corners.yaml`; the ambient from
   `spec/targets.yaml` (REQ-05, 0 to 70 C, goal -40 to 85 C); part positions from `analysis/_shared/board.py`;
   copper layers from `analysis/_shared/stackup.yaml`. A part that makes heat and has no dissipation in
   `power.yaml` is a flagged row, never zero.
2. `models/packages.py`: theta JA, JC and JB of every heat-making part, each with its PDF page, its test board
   and its `source_kind`; UG475 for U30. U30 is taken at its MPN, XC7A100T-1FTG256I; its value field reads
   -1FTG256C, and the row says which grade's junction limit applies.
3. [heavy] THM-01, `models/plate.py`: the board's heat balance and each part's local temperature at 0, 25 and
   70 C and at the -40 and 85 C goal, typical and worst dissipation, still air and vented; then the film
   coefficient each part's limit would need. Heavy because: a local temperature depends on spreading through
   the copper between neighbours, on both faces and radiation, and on how a datasheet's theta JA, measured on a
   JEDEC board, splits into a package term and a board term. State the split and its assumptions, and check
   the plate against a closed-form limiting case (one source on a uniform plate) in a test.
4. THM-02, `models/junction.py`: junction temperature of every heat-making part from its local temperature,
   its dissipation and the package term of step 2, against its sheet's junction limit; U30 against 100 C, as
   Rule 5 asserts. The PA's operating point at the TX power is not fed back (`PLAN.md` Appendix A): the U14
   row says so. A part whose sheet gives no thermal resistance is flagged.
5. THM-03, `models/ratings.py`: every BOM line selected from the netlist by MPN, with the rated temperature
   range from its own sheet and page, against the local temperature of its hottest instance in both cooling
   cases; resistor and bead ratings derated at that temperature, using the dissipation from `power.yaml`.
   Named gaps, each a flagged row: no sheet on file for FB4 (BLM18KG221SN1D), R306 (0402WGF1503TCE) or R307
   (0402WGF2002TCE); the ABM10 sheet does not decode Y1's "-167" option; J2's sheet states no temperature. A
   public sheet found for any of them is added as a new `datasheets/manifest.yaml` entry.
6. Publish `thermal.yaml`: local temperature per part, the FPGA junction temperature and the BOM rating checks,
   each for still air and vented, typical and worst case, with the ambient and its validity range.
7. Rewrite the evidence of the six findings, P9, T1, T2, T3, T4 and T7, from the new results, and confirm,
   correct or close each. None is mandatory depth. New findings take the `T` prefix. Check every severity
   against its consequence: a part past its rating at the required 70 C ambient is tested against A.
8. Cards for every evaluation, with a board heat map for each cooling case side by side, the equation and the
   verdict. Then run `./run uv run python tools/analyze.py thermal`, and look at every page of the PDF and the
   PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a typical value, a worst case and its corner, and a limit with its datasheet page or requirement id.
- Every part in the netlist has a local temperature, or is excluded with a reason; every BOM line has a rating row.
- Every temperature table and card shows still air and vented side by side; neither is dropped or folded into the other.
- Dissipation comes only from `power.yaml`; nothing in this domain recomputes it.
- The plate model is checked against a closed-form limiting case in a test that does not call the model.
- `analysis/thermal/tests` assert the Rule 5 bounds, FPGA junction at most 100 C and every BOM rating, and every part past a bound is a flagged row with a finding.
- The independent audit traces each number it samples to the netlist, the board file, a datasheet page, `power.yaml` or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/thermal/audit.yaml`.

## Out of scope
- Choosing the housing, a heat sink, a fan or other parts: findings only.
- Dissipation and electrical ratings at the board ambient (`brd-01`); temperature effects on gain, noise or timing (the domains that read `thermal.yaml`).
- CFD, 3D conduction models and parameter studies (Step 5).

## Rules
- This directive changes only `analysis/thermal/`, `analysis/_shared/handover/thermal.yaml`, its findings in `spec/findings.yaml`, new files under `analysis/_shared/` and `spec/`, and new entries in `datasheets/manifest.yaml`. No existing shared file is edited.
- The board file is read only, through `analysis/_shared/board.py`. Nothing under `kicad/` is written.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/thermal/*`
- `./run uv run pytest *`
- `./run tools/fetch_sources.py *`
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
