# brd-10: spurs, frequency plan and spur levels
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers spurs && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/spurs/tests -q
Hardware: none

## Goal
`analysis/spurs/`, built from an empty folder, places every periodic source of the board against the IF and RF
bands and gives each coincidence the level another domain has published. It holds when the three evaluations below
each have a result in `coverage.yaml`, `spurs.yaml` publishes the spur table, and finding R9 rests on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`, `clocks`, `rf_chain`, `if_adc`, `supply_noise`. Requirements: REQ-01, REQ-11. Creates: nothing.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| SPR-01 | Frequency plan: every clock, buck, PFD, USB and FPGA source against the IF and RF bands, aliasing included | arithmetic | calculation | SP3 |
| SPR-02 | Level of each in-band spur against the limit | published hand-overs only | calculation | SP1, SP2, SP4 |
| SPR-03 | TX harmonics against the cited emission text | level from `rf_chain` | calculation | R9, SP5, SP6 |
<!-- evaluations:end -->

## Steps
1. Inputs: the `power`, `clocks`, `rf_chain`, `if_adc` and `supply_noise` hand-overs only. Buck frequency, spread
   and fold-back; every clock, the ADC clock, the PFD at 40 MHz (20 MHz as the special case) and the chirp; TX
   power and harmonic levels; leakage beat; IF gain and the decimator's response; board noise figure; the spur each supply
   tone makes. A source or level no hand-over publishes is listed as "not published" and flagged, not estimated.
2. SPR-01, `models/plan.py`: harmonics of every source up to a stated order, and their mixing products with the
   chirp, against the IF band of REQ-02 and its 3 MHz goal, the 5.725 to 5.875 GHz band, and twice the chirp band.
   Aliasing included: folding at the ADC clock, then at the decimation rate of `spec/firmware/`.
3. SPR-02, `models/levels.py`: the level of each in-band coincidence, as its owner publishes it, against
   `spur_limit_dbm`. That limit is open: evaluate its formula on the published noise figure and the as-built ramp
   time, say so on the row, and flag it. A coincidence whose level no hand-over gives is flagged, never computed here.
4. SPR-03, `models/harmonics.py`: the TX harmonic levels of `rf_chain.yaml` at the connector against each text in
   `spec/regulatory.md`, row by row "if this rule applies". The field-strength limit needs an antenna gain at the
   harmonic that nobody has given: name it as an assumption. Which rule applies is the user's position.
5. Publish `spurs.yaml`: the spur table, source, frequency, band, level, limit and margin for each row, with its
   validity range.
6. Rewrite R9 from the new results and confirm, correct or close it. It is not mandatory depth. New findings take
   the `SP` prefix. Check every severity against its consequence.
7. Cards for every evaluation, with a frequency chart and the verdict on each. Then run
   `./run uv run python tools/analyze.py spurs`, and look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a result, a limit and the source of that limit.
- Every periodic source in the netlist and the hand-overs is in the frequency plan, or excluded with a reason.
- Every spur level comes from a published hand-over; none is computed in this domain.
- Every margin under 10 % or 3 dB, every level not published, and every row against an open limit carries a finding.
- The independent audit traces each number it samples to a hand-over, `spec/` or the arithmetic of this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/spurs/audit.yaml`.

## Out of scope
- A TX harmonic filter, a clock or buck frequency change, and comparing or sizing them: findings only.
- Spur levels themselves (`brd-04`, `brd-05`, `brd-06`, `brd-08`), the regulatory position (`brd-11`, the user's), emission measurements.

## Rules
- Nothing under `kicad/` is written. No simulation runs in this domain: it reads published hand-overs and `spec/`.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/spurs/*`
- `./run uv run pytest *`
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
