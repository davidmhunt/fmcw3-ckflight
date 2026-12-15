# brd-04: rf_chain, TX, LO and both receive chains to the mixer output
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers rf_chain && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/rf_chain/tests -q
Hardware: none

## Goal
`analysis/rf_chain/`, built from an empty folder, screens the TX path (VCO U10, splitter R9, R11 and R12, U12,
PA U14, coupler Z1, SMA U15), the PLL arm into U1, the LO path (Z1's coupled port, U3, balun U26, mixer U29) and
both receive chains (P1 and P2, U11 and U16, U9 and U13, baluns U27 and U28) to the mixer output, on the
`power`, `layout` and `thermal` hand-overs. It holds when the twelve evaluations below each have a result in
`coverage.yaml`, `rf_nets.yaml` lists every RF net, `rf_chain.yaml` publishes every `rf_chain.yaml` line of
`PLAN.md` Appendix A, the 21 findings named below rest on this domain alone, and the second verifier
calibration is recorded.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`, `layout`, `thermal`. Requirements: REQ-01, REQ-04. Creates: `analysis/_shared/rf_nets.yaml`.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| RFC-01 | VCO level, star splitter and the PLL arm | S-parameter cascade | calculation | R5†, R10 |
| RFC-02 | PA: drive, pin 9, first-stage feed, supply, enable, detector | datasheet, DC bias | calculation | R1, R21, R22 |
| RFC-03 | TX power at the SMA over band and temperature | cascade with corners | calculation | R16, R17, N7 |
| RFC-04 | Coupler Z1, LO path and LO level at the mixer, with the TX load as a corner | cascade on one coupler EM run made in this domain | simulation | R6, R18, R19, R23 |
| RFC-05 | RX1 and RX2: match, gain and noise figure to the mixer output | cascade | calculation | R12, R13, R24 |
| RFC-06 | Mixer bias, VSET, IF pull-ups and their resistor power | DC solve | calculation | R8, R11, T6 |
| RFC-07 | TX leakage, compression and the isolation the receiver needs | level plan | calculation | R4†, R15† |
| RFC-08 | ESD and DC return at the antenna ports | datasheet check | datasheet | R14 |
| RFC-09 | Linearity, IIP3 and IIP2, with leakage and strong targets | cascade | calculation | - |
| RFC-10 | Stability of the LNAs, gain blocks and PA | stability factor where a file exists, else flagged | calculation | - |
| RFC-11 | RX1-RX2 isolation through the shared mixer and LO | datasheet, cascade | calculation | - |
| RFC-12 | TX harmonic levels at the SMA, second and third | datasheet harmonics of the VCO, gain block and PA through the chain; flagged where no sheet gives one | calculation | - |

† A finding `PLAN.md` names as mandatory depth: it is screened here, stays flagged and cannot be closed in this step.
<!-- evaluations:end -->

## Steps
1. Shared input, as a new file: `analysis/_shared/rf_nets.yaml`, every RF net selected from the netlist, with its
   chain (TX, PLL arm, LO, RX1, RX2, IF), its parts in order, and single-ended or balanced with the reference
   impedance and page of each port's sheet.
2. Inputs, read and not recomputed: rail voltage at each RF pin (`power.yaml`), local temperature per part
   (`thermal.yaml`), line and via loss and leg impedance per segment (`layout.yaml`, by net), the chirp slope
   (`spec/chirp.yaml`), the isolation placeholder (`spec/targets.yaml`). U14 is the QPA9501 of its MPN (its value
   field reads TQP5525). Not on file, so the stage is behavioural from its sheet and flagged (R24): S-parameters
   of the SKY65404-31, ADL5802, HMC431LP4, PAT1220, YAT-3A+, the SMA and the RF DC blocks. Check the Johanson
   file's part number against the fitted 5400BL15B0050001E.
3. [heavy] RFC-04, `sim/coupler_z1.py`: one openEMS model of Z1 from its footprint in the board file and
   `analysis/_shared/stackup.yaml`, built with `analysis/_shared/sim/rf/em.py`: coupling, directivity, through
   loss and match over 5.6 to 5.9 GHz as a four-port file, and one coarser mesh to show it has settled.
   Heavy because: directivity is a small difference of two waves and the first thing a coarse mesh or a wrong port
   gets wrong; copper thickness, mask over the gap and the ground pour as drawn each move the coupling, and
   each is stated. Then the LO level at U29 with the TX port matched, at VSWR 2 at any phase and open (R18).
4. [heavy] RFC-01 and RFC-03, `models/cascade.py`: TX and LO as one S-parameter network: the VCO level from its
   sheet, the splitter, the PLL arm into U1 RFIN (impedance unpublished, R10), U12, U14 on its file, Z1 on the
   step 3 result, U15, with line loss from `layout.yaml` and gains at the local temperature; TX power at the SMA
   over the band and temperature against REQ-04, the RFIN level against the ADF4158's input range.
   Heavy because: the unknown reflections at worst phase dominate; search on the final quantity, and keep the
   all-extremes corner apart from the typical spread.
5. RFC-02 and RFC-06, `models/bias.py`: U14's drive, pin 9 (R1), VCC1 behind R302 (R21), the supply through FB4,
   /PA_EN and the detector into U30's XADC input against DS181 (R22); U29's VSET from R49 with R50 not fitted
   (R11), the IF pull-ups R51 to R54 (R8), and the power in R51 to R54 and R302 against their rating at the
   local temperature (T6). A current no sheet gives is a named assumption on a flagged row.
6. RFC-05 and RFC-11, `models/receive.py`: RX1 and RX2 from the SMA to the mixer output: input match, gain and
   noise figure, with U9 and U13 at their pin voltage (R13), the mixer over the VSET range (R11, R12) and the
   balanced legs from `layout.yaml` (R23); then RX1-RX2 isolation through the shared mixer and LO.
7. RFC-07 and RFC-09, `models/levels.py`: TX leakage at each LNA input from the TX power and the isolation
   placeholder, the PA-off level, the leakage delay and beat, each stage against its compression point, and
   the isolation the receiver tolerates (R4, R15); then IIP3 and IIP2 with the leakage and a strong target.
8. RFC-08 and RFC-10, `models/ports.py` and `models/stability.py`: ESD rating and DC return at P1, P2 and U15
   (R14); stability factor of U11, U16, U9, U13 and U14 where a file exists, else flagged.
9. RFC-12, `models/harmonics.py`: second and third harmonic at the SMA, from the VCO, gain block and PA sheets through
   the chain at those frequencies. The QPA9501 sheet gives none (R17), so the row is a stated bound or is flagged.
   Publish `rf_chain.yaml`: gain and noise figure per channel and case; the mixer core; TX power at the SMA,
   typical, high and low; TX harmonic levels, or "missing"; TX-to-RX
   leakage delay, beat, slope and isolation; the mixer IF source impedance and level.
10. Rewrite the evidence of the 21 findings named in the table from the new results, and confirm, correct or
    close each. R4, R5 and R15 stay open with a `next_step:`. New findings take the `R` prefix. Check every
    severity against its consequence.
11. Cards for every evaluation, with a chain picture, the equation and the verdict. Then run
    `./run uv run python tools/analyze.py rf_chain`, and look at every page of the PDF and the PPTX.
12. Second verifier calibration, by the main session after Verify passes and before the audit: copy the domain
    outside the tracked tree, seed three or four defects chosen then and written nowhere in the repository,
    and run the read-only `verifier` on the copy with the usual audit prompt. Record recall and false
    positives on clean rows in `analysis/rf_chain/audit.yaml`, delete the copy, then audit the domain itself.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a typical value, a worst case and its corner, and a limit with its datasheet page or requirement id.
- Every RF net in the netlist is in `rf_nets.yaml`, and every RF part is a stage of the cascade or excluded with a reason.
- Every stage without a vendor file says so on its row and in its card.
- The coupler result comes from a model and a run in `analysis/rf_chain/`, with the mesh check shown, and the cascade is checked by hand arithmetic on one path in a test that does not call the model.
- The calibration's recall and false-positive rate are in `audit.yaml`, and no seeded defect is named anywhere in the repository.
- The independent audit traces each number it samples to the netlist, the board file, a datasheet page, a vendor file, a hand-over or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/rf_chain/audit.yaml`.

## Out of scope
- Matching, pads, an ESD part, a harmonic filter or a PA change: findings only.
- Line impedance and loss (`brd-07`), the IF chain after the mixer output (`brd-05`), supply ripple (`brd-06`), harmonic spur levels against emission limits (`brd-10`).
- EM models other than Z1, 3D parameter studies and Monte Carlo (Step 5).

## Rules
- This directive changes only `analysis/rf_chain/`, `analysis/_shared/handover/rf_chain.yaml`, its findings in `spec/findings.yaml`, new files under `analysis/_shared/` (`rf_nets.yaml`) and `spec/`, and new entries in `datasheets/manifest.yaml`. No existing shared file is edited, `em.py` included.
- Start the EM run as soon as step 3 is written and carry on with the other steps while it runs. The domain build reads its cached result and must stay inside its 180 s budget.
- The board file is opened read-only. Nothing under `kicad/` is written.
- The seeded defects of step 12 are never written in the repository, in `runs/` notes, or in a prompt to the implementer.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/rf_chain/*`
- `./run uv run pytest *`
- `./run --sim python3 analysis/rf_chain/*`
- `./run tools/fetch_sources.py *`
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
