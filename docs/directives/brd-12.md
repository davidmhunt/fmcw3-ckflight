# brd-12: bringup, test access and the first power-up procedure
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Accept: auto
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers bringup && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/bringup/tests -q
Hardware: none

## Goal
`analysis/bringup/`, built from an empty folder, screens the test access of the 2-RX board and writes its first
power-up procedure from the `power`, `sequencing`, `clocks` and `digital_io` hand-overs. It holds when the four
evaluations below each have a result in `coverage.yaml`, `docs/bringup-procedure.md` is generated from those
hand-overs and the board file alone, and every missing test point and every powered state `sequencing` has not
judged carries a finding. It publishes no hand-over.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`, `sequencing`, `clocks`, `digital_io`. Requirements: nothing. Creates: `docs/bringup-procedure.md`.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| BRU-01 | Probe access per rail, enable, clock, reset and configuration signal | netlist and board file | datasheet | BU1, BU2, BU3 |
| BRU-02 | The three rail-isolation options named in `PLAN.md`, stated side by side | option table, none applied | datasheet | BU4, BU5, BU6 |
| BRU-03 | Staged first power-up: order, expected voltages, supply current limits | generated from hand-overs | datasheet | BU7, BU8 |
| BRU-04 | RF access, and the bench measurements the findings already ask for | findings register | datasheet | BU9, BU10 |
<!-- evaluations:end -->

## Steps
1. BRU-01, `models/access.py`: select from the live netlist every rail, enable, power-good, clock, reset and
   configuration signal, and find in `kicad/fmcw3.kicad_pcb`, read headless, the test point or pad that reaches each
   and the nearest ground pad. A required test point that is missing is out of range (`PLAN.md` Rule 9) and flagged.
   A pad on an RF trace, the VCO tune line, the PLL loop filter or an IF input breaks the rule of `PLAN.md` §5 and is
   flagged too. A part the board file does not hold yet is listed as "no geometry yet".
2. BRU-02, `models/isolation.py`: the three rail-isolation options of `PLAN.md` §5, side by side, none chosen:
   (a) one break per regulator output feeding the FPGA, after its feedback sense point, a 0 ohm resistor or an
   existing bead on high-current rails rather than a solder jumper; (b) one break between the RF/PA supply and the
   digital side; (c) no breaks, a current-limited bench supply only. For each: the regulators and parts it touches,
   taken from the netlist, the stages it allows, and the powered states it creates. The choice is the user's (`PLAN.md` §7).
3. Read `safe_powered_states` from `sequencing.yaml`. Match every powered state that a stage of step 4 or an option of
   step 2 creates to a state `sequencing` has judged. A state it has not judged is flagged, never assumed safe. FPGA
   rail breaks close together with the power off, never one at a time.
4. BRU-03, `models/stages.py`: the staged first power-up. Stage order from `sequencing.yaml`; the expected voltage at
   each test point, typical and limits, from the `power.yaml` rail voltage and set point; the bench-supply current
   limit per stage from the `power.yaml` load currents; clock frequencies and probe levels from `clocks.yaml`; enable,
   reset and power-good polarity from `digital_io.yaml`. Each value names the hand-over field it comes from. A value no
   hand-over publishes is a gap in the procedure and a finding, not a number computed here.
5. BRU-04, `models/bench.py`: RF access, u.FL taps only, at each point of the TX, LO and receive chains that a bench
   reading needs, and the bench measurements the open findings in `spec/findings.yaml` already ask for: each with its
   finding id, the instrument, and whether the board gives access today (from step 1).
6. `views.py` renders `docs/bringup-procedure.md` from the survey: stages, test points with expected values, current
   limits, the three isolation options, the bench list, and an empty `verify_on_bringup` section that Step 5 fills.
   List it under `data:` in `freshness.yaml`, and the four hand-overs and the board file under `inputs:`, so that
   `--check` fails when it drifts.
7. No seeded finding is assigned to these four evaluations. New findings take the `BU` prefix. Rate each by its
   consequence; a missing test point or an unjudged state is rated by the worst credible consequence of what it
   leaves unscreened.
8. Cards with a board picture for every evaluation. Then run `./run uv run python tools/analyze.py bringup` and
   `./run uv run python tools/evaluations.py --check bringup`, and look at every page of the PDF and the PPTX and
   at `docs/bringup-procedure.md`.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a result, a limit or rule, and its source.
- Every rail, enable, power-good, clock, reset and configuration net in the live netlist is a row, or is excluded with a reason.
- Every number in `docs/bringup-procedure.md` traces to a named field of a consumed hand-over or to the board file, and the file is regenerated, never edited by hand.
- Every powered state in the procedure and in the three options is one `sequencing` judged safe, or carries a finding.
- The three isolation options are stated with the same detail, and none is recommended.
- No hand-over file is written for `bringup`.
- The independent audit traces each number it samples to a hand-over, the netlist or the board file, not to an earlier analysis, and is recorded per evaluation in `analysis/bringup/audit.yaml`.

## Out of scope
- Choosing an isolation option, placing test points or u.FL taps, and any change under `kicad/`: the user's, through Schematic Change List #1 (Step 5) and the layout pass (Step 6).
- The `verify_on_bringup` checklist and finding dispositions (Step 5), and the procedure with final reference designators (Step 6 `build`).
- Computing a rail voltage, load current, ramp or clock value: `power`, `sequencing`, `clocks` and `digital_io` own them.

## Rules
- The board file is opened read-only. Nothing under `kicad/` or `checks/` is written.
- `docs/bringup-procedure.md` is the only file this directive writes outside `analysis/bringup/` and `spec/findings.yaml`.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/bringup/*`
- `./run uv run pytest *`
- `./run --native tools/kicad_ipc.py status`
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
