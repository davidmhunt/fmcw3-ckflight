# brd-12: bringup, test access and the first power-up procedure
Status: done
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

### 2026-12-19
Commits:
- 6f11a2d brd-12 step 8: STATUS stop report and the bringup findings for review; PLAN marks wave 5 done
- 139bc54 brd-12 step 8: audit record, two round-1 reviews and two rechecks, 18 gaps all fixed
- 7c32b36 brd-12 step 8: freshness record after the BU3 evidence edit
- 9472557 brd-12 step 7: BU3 evidence cites the rows that carry it after the companion-row split (review round 3)
- b1f5ffd brd-12 step 1: card status equals survey status for every row, BU6 D0P, EEDATA reason, pad count wording (review round 2)
- 676d880 brd-12 step 8: tracked cards generator, one picture per isolation option, legible stage pictures (review round 1)
- 34b951a brd-12 step 4: stage safety rows against the sequencing rule, Rule 9 row per rail, procedure with stop rule and full-power checklist (review round 1)
- 7ab3a06 brd-12 step 5: bench measurements name INIT_B and DONE as targets (review round 1)
- 7a92baa brd-12 step 3: a state is safe only if entering, sitting in and leaving it are judged safe (review round 1)
- 5de8bfa brd-12 step 1: probe and ground pads from the board file's nets, supplies by pin type, EEPROM bus and FIFO strobe excluded (review round 1)
- 5106d2d brd-12 step 8: 24 cards with a board picture for every evaluation (access, isolation options, stage ladder, RF taps, bench list); row texts fit a slide; stage rows flagged by out_of_range
- 6d30be1 brd-12 step 7: BU1-BU10 reviewed by consequence, check against A stated, finding counts tied to the survey by a test
- da3f228 brd-12 step 7: BU1-BU10 linked to their evaluations; directive table, evaluations page and STATUS regenerated
- ad9ac8e brd-12 step 6: docs/bringup-procedure.md generated from the survey; freshness and a drift test cover it
- 616e694 brd-12 step 5: BRU-04 RF reading points (u.FL taps) and the bench measurements the open findings ask for
- 9e9f359 brd-12 step 4: BRU-03 staged first power-up, each stage judged by sequencing, every value with its hand-over field
- 245d17b brd-12 step 3: every powered state of an option is matched to a sequencing state, unjudged ones flagged
- d95b078 brd-12 step 2: BRU-02 the three rail-isolation options side by side, none chosen
- 497d47c brd-12 step 1: BRU-01 probe access per rail, enable, power-good, clock, reset and configuration net
Notes:
- Round 1 review fixes (brd-12): cardkit-wide, not fixed here: on the pptx "what was checked" slides a long `Rows:` list wraps to two lines and touches the picture title; a card with more than 7 rows overflows the status boxes of the overview map (slide 5), so every card of this domain holds at most 7 rows.
- Round 1: the "Governing equations" overlap on the BRU-03 ladder slide came from a wide, short picture (text laid out below the picture); the ladder picture is now about 1.4 : 1 so the card puts its text beside it.
- Round 1: tools/coverage.py computes a badge from the limit only; `out_of_range` adds a flag, never Gap. 19 survey rows (14 BU2 rows reached only at an IC pad, 5 BU3 rows where the board file differs) still show Meets with an out-of-range text on the cards where the survey status is Gap. The 11 rails (Rule 9) and the 7 stages now fail a numeric limit of their own and show Gap.
- audit cosmetic (S6, S8, r2-3): card overlap and legibility fixed by wider pictures and per-option cards; cards.yaml now generated by tracked analysis/bringup/gen_cards.py with a coverage test; pads/pins note wording. cardkit: PDF running header overlaps the title (cardkit-wide); long "Rows:" lines clip on the slide; 7-row card limit drives card count.
Verify: PASS: analyze --check --breadth-only --strict-numbers bringup PASSED; guard + bringup tests 158 passed; audit.py --check bringup ok; steps.py --check brd-12 ok
Independent review: Two independent read-only round-1 reviews (numbers, steps) found 13 gaps; round-2 and round-3 rechecks held all fixes and found 5 more; 18 gaps fixed, recorded in analysis/bringup/audit.yaml. BU4/BU6/BU7 severity ruling marked for the user's review.
