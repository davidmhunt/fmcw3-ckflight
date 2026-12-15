# brd-07: layout, RF lines, ERC/DRC triage and the datasheet layout screen
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Accept: user
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers layout && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/layout/tests -q
Hardware: none

## Goal
`analysis/layout/`, built from an empty folder, screens the copper of `kicad/fmcw3.kicad_pcb` as it is
today. It holds when the nine evaluations below each have a
result in `coverage.yaml`, `layout.yaml` publishes impedance, effective permittivity and loss per RF
segment, via loss and the 12 V trace inductance, and finding R7 rests on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: nothing. Requirements: REQ-01. Creates: nothing.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| LAY-01 | Schematic against board file: parts with no valid geometry, reported as "no geometry yet" | netlist against `fmcw3.kicad_pcb` | calculation | - |
| LAY-02 | RF line impedance, loss and length per segment on JLC06161H-3313, mask openings included; the board file's own stackup reported as a mismatch | KiCad calculator's line formulas, calibrated to JLC's calculator with and without solder mask; both readings given | calculation | R7† |
| LAY-03 | SMA launches and RF vias | one EM run per structure, modelled and run in this domain; no 3D parameter study | simulation | - |
| LAY-04 | 12 V trace inductance from the bucks to U21 | geometry estimate | calculation | - |
| LAY-05 | ERC and DRC: a disposition per violation type; project rules against JLC limits | report join | datasheet | - |
| LAY-06 | Decoupling per power pin: value and distance | board extraction against datasheet | calculation | - |
| LAY-07 | Exposed-pad vias and land patterns | board extraction against datasheet | calculation | - |
| LAY-08 | Buck switch nodes, distance to RF and IF, ground continuity under RF and IF | board extraction | calculation | - |
| LAY-09 | RX1/RX2 length match, TX-RX and RX-RX connector spacing | board extraction | calculation | - |

† A finding `PLAN.md` names as mandatory depth: it is screened here, stays flagged and cannot be closed in this step.
<!-- evaluations:end -->

## Steps
1. Shared inputs, as new files: `analysis/_shared/stackup.yaml` (JLC06161H-3313, the calculator's widths with
   and without solder mask from `docs/references/jlc-impedance-2026-12-15.md`, and the loss tangent as an
   assumption, since JLC publishes none) and `analysis/_shared/sim/rf/em.py` (openEMS set-up and result
   cache, also for `brd-04`).
2. LAY-01, `models/extract.py`: read the board file headless for tracks, vias, pads, filled zones and mask
   openings. Compare its parts and footprints with the netlist. A part that is missing, or sits on an
   outdated footprint, is listed as "no geometry yet", and every later evaluation that needs it says so.
3. [heavy] LAY-02, `models/lines.py`: impedance, effective permittivity and loss of every segment of every RF net,
   from its width, ground gap, reference layer and mask state. Heavy because: the line formulas and JLC's
   calculator differ by several ohms, and the correction between them has to hold across width, ground gap and
   mask. Report both readings with a tolerance band, JLC's deciding; name every segment whose mask state or
   reference plane is not certain. Report the board file's own stackup as a mismatch.
4. [heavy] LAY-03, `sim/sma_launch.py` and `sim/rf_via.py`: one openEMS run for each distinct SMA launch and RF via
   on the board, from the geometry of step 2, and one coarser mesh of each to show the result has settled.
   Heavy because: ports, mesh and boundaries decide the answer. State that the connector body is not modelled.
5. LAY-04 and LAY-09, `models/inductance.py` and `models/geometry.py`: 12 V trace inductance from the bucks to U21;
   length of RX1 against RX2 as phase; spacing of the TX and RX connectors.
6. LAY-05, `models/rules.py`: join a fresh ERC and DRC run with `dispositions.yaml`. Every violation type gets
   fix, exclude or accept with a reason, and every error is judged on its own, coupler Z1 included. Compare the
   project's design rules with `docs/references/jlc-capabilities-2026-12-15.md`, flag a rule whose limit that file
   calls unpublished or unconfirmed, and list the vias whose size JLC charges extra for.
7. LAY-06 and LAY-07, `models/decoupling.py` and `models/pads.py`: value and distance of the capacitors at every power
   pin; exposed-pad vias and land pattern of every part that has them; each against its datasheet page.
8. LAY-08, `models/placement.py`: size of each buck switch node, its distance to RF and IF copper, and breaks in the
   ground plane under RF and IF lines.
9. Publish `layout.yaml`. Rewrite R7 from the new results; it stays open with a `next_step:`. New findings take
   the `LY` prefix.
10. Cards with a board picture for every evaluation. Then run `./run uv run python tools/analyze.py layout`, and
    look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a result, a limit and the source of that limit.
- Every RF segment in the board file has an impedance by both readings, and the segments add up to the routed length of each net.
- The line model reproduces JLC's captured widths, with and without mask, within a stated error.
- Every part in the netlist is screened, or listed as "no geometry yet" with the reason.
- Every ERC and DRC violation type in the current run has a disposition, and no row depends on an exact DRC count.
- The EM results come from models and runs in `analysis/layout/`, with the mesh check shown.
- The independent audit traces each number it samples to the board file, a datasheet page, JLC's published data or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/layout/audit.yaml`.

## Review
- Open `reports/cards/layout/` (the PDF): the RF impedance card with both readings, the uncovered segments, and the list of parts with no geometry yet.
- Read the fix, exclude and accept decisions for the ERC and DRC violations, coupler Z1 first, and say which you disagree with.

## Out of scope
- Changing widths, mask, footprints or placement, and the order to the fab: findings only.
- Coupler Z1 as an RF part (`brd-04`), supply ripple (`brd-06`), test access (`brd-12`).
- 3D parameter studies, and parts with no geometry: they are screened again after the Step 6 layout pass.

## Rules
- Start the EM runs as soon as step 4 is written and carry on with the other steps while they run. The domain build reads their cached results and must stay inside its 180 s budget.
- The board file is opened read-only. Nothing under `kicad/` or `checks/` is written, and `checks/run_checks.sh --record` is not run.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/layout/*`
- `./run uv run pytest *`
- `./run --sim python3 analysis/layout/*`
- `./run checks/run_checks.sh`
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
