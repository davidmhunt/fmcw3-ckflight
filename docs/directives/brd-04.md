# brd-04: rf_chain, TX, LO and both receive chains to the mixer output
Status: done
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

### 2026-12-19
Commits:
- 4b42ce7 brd-04 step 12: STATUS lists the wave 3 findings and stand-ins for review; PLAN marks wave 3 done
- 27fb6e9 brd-04 step 12: audit record, calibration plus seven review rounds, 44 gaps all fixed
- 0a7101b brd-04 step 11: survey, coverage, handover and freshness rebuilt (review round 6)
- 763dbae brd-04 step 10: findings R4 R21 R22 carry the roll-off, the 1 % R302 and the 1.8 V XADC limit (review round 6: NUMBER, SOURCE, EVIDENCE)
- 9b149d7 brd-04 step 7: worst-case mixer IIP3 less 3.2 dB of 5.9 GHz roll-off (ADL5802 p18 Fig 56), cascade IIP3 -15.35, IM3 -33.50 (review round 6: NUMBER)
- 775c9e7 brd-04 step 5: R302 tolerance 1 % (7th code F), pa_detector no-damage limit DS181 p57 1.8 V with the extrapolated 1.3 V at P1dB (review round 6: SOURCE, EVIDENCE)
- 33512da brd-04 step 10: findings R6 R17 R18 R19 N7 carry the capped LO high; N7 corner 5.7 GHz; R19 old port lines 75 to 83 ohm (review round 4: NUMBER)
- 7c29987 brd-04 step 11: survey, handover and freshness rebuilt after the pa_src cap; corner fixed-a1 wording (review round 4: file-phase wording, LO high)
- 8913b34 brd-04 step 4: PA source wave capped at P1dB less the output line, independent of the S22 phase search; LO high -0.09 dB (review round 4: pa_src cap; test docstring Hammerstad 58 ohm is t=0)
- 86de7d7 brd-04 step 11: survey, handover and freshness rebuilt on the rerun Z1 meshes (review round 3)
- 38b56ac brd-04 step 10: findings R6 R16 R18 R19 N7 R4 R17 from the rerun EM and the S22 rule; ADL5802 p5 Table 2 20 dBm cited (review round 3: NUMBER, EVIDENCE)
- 5f8e276 brd-04 step 4: PA S22 counted once in the LO solver (pa_src), PA output phase searched in the worst cases, rows say so (review round 3: S22 twice, reference plane)
- b1a2a14 brd-04 step 3: Z1 EM tests: honest verdict on the rerun meshes, port lines 45 to 58 ohm (review round 3: EM port impedance)
- e824d2a brd-04 step 3: Z1 EM port current probes span the strip thickness (line Z 80 -> 52 ohm), three meshes rerun (review round 3: EM port impedance)
- d8cd33c brd-04 step 11: survey, coverage, cards and handover rebuilt (LO open case at every phase with PA S22, IF load note, harmonic label note) (review round 2)
- 5c76dbd brd-04 step 10: findings R6 R18 renumbered with the open port at every phase and the PA S22, N7 numbers, R14 shunts, T6 upper bound, R12 IF load (review round 2: NUMBER x2, EVIDENCE x2, T6)
- bd65037 brd-04 step 5: LO line sum ends at U26's input, PA S22 in the LO worst case, R302 +5 %, stability test wording, IF load note, harmonic label note (review round 2: 6a 6b 6e 4 5)
- 98d942e brd-04 step 3: Z1 LO cases search the open TX port at every phase and add the PA S22 re-reflection (review round 2: NUMBER open case, S22)
- 8e7ef27 brd-04 step 11: cards, charts, handover and index rebuilt (R18 text agrees with B, no-vendor-file model text, shorter LO note, RFC-07 labels, ESD format) (review round 1: B3 B4 B5)
- 18a7290 brd-04 step 10: findings rewritten from the final survey, R1 rated A, R18 rated B, R14 note, stale numbers regenerated (review round 1: A9 and severities)
- 5437a64 brd-04 step 9: harmonic ceiling made a ceiling, third-harmonic reason fixed; rows, limits for RFC-10/11/12, no-vendor-file flags, tests, survey and coverage (review round 1: A7 A10 B1 B2)
- 1c899c1 brd-04 step 8: PA stability over all 31 in-band file points, sheet p2 guarantee as the limit (review round 1: A6)
- 0fc2694 brd-04 step 7: gain block OP1dB limit read over the band, minimum 8.5 dBm at 5.9 GHz (review round 1: A12)
- 4269b39 brd-04 step 6: RX: 0.5 pF shunt inside the LNA match, balun loss inside the mixer gain, NF table-versus-figure conflict stated (review round 1: A2 A4a A4c)
- deffa0c brd-04 step 5: IF pull-up leg current is an upper bound (choke rating), IF_VS cites Table 1 (review round 1: A8)
- 9ea2bac brd-04 step 4: LO level: open case in the worst, incident wave into Z1, PAT1220 tolerance, no U26 loss (inside the ADL5802 specs), real balun datasheet id (review round 1: A1 A4b A5 A11)
- ed0c028 brd-04 step 5: detector curve, LO balun, mixer IIP3 span, Psat estimate, ADL5802 p3 citations (audit G5-G9)
- a1cf268 brd-04 step 12: second verifier calibration, recall 4/4, 0 false positives on clean rows
- 239cad0 brd-04 step 11: figure test docstring no longer names the card file (brd-14 guard)
- 8c6e683 brd-04 step 4: TX power at the SMA and LO level from the Z1 EM result (finest mesh, not settled; worst case over the mesh envelope), hand checks and cards updated
- 621678c brd-04 step 10: R16 R18 R19 R6 rewritten from the Z1 EM result (finest mesh, not settled); R18 and R19 rated C
- 2bbb589 brd-04 step 3: Z1 finest mesh (0.035 mm), convergence over three meshes
- 70a2ca7 brd-04 step 11: cards and report of rf_chain, chain picture and charts per evaluation
- fc14cd0 brd-04 step 3: Z1 EM model fixed (port lines ended open at the port start, never absorbed; pour shorted port 1), fine and coarse results
- 948687c brd-04 step 10: findings R1 R4 R5 R6 R8 R10-R19 R21-R24, N7, T6 rewritten from rf_chain; no new R; P7/P30 old-analysis mention removed
- beefd75 brd-04 step 9: models/harmonics.py (RFC-12), RFC-04 LO rows, rows and hand-check tests for steps 7 to 9, rf_chain.yaml published
- 9d8a156 brd-04 step 8: models/ports.py and models/stability.py, ESD and DC return at the SMAs, K and mu of the PA file (RFC-08, RFC-10)
- f11c96c brd-04 step 7: models/levels.py, TX leakage, compression, isolation needed, IIP3 and IIP2 with a strong target (RFC-07, RFC-09)
- b640b98 brd-04 step 6: graph readings re-read from the datasheets, archive references removed
- 29ece47 brd-04 step 6: models/receive.py, RX1 and RX2 SMA to mixer output and isolation (RFC-05, RFC-11); survey, views, coverage, freshness, README
- 1bbb8a9 brd-04 step 5: models/bias.py, PA supply, pin 9, detector, mixer pull-ups and resistor power at local temperature (RFC-02, RFC-06)
- 26df602 brd-04 step 4: models/cascade.py, TX and PLL arm as one S-parameter network (RFC-01, RFC-03), phase search on the final quantity
- 9d79e6c brd-04 step 3: coupler_z1.py, openEMS four-port model of Z1 and the LO level code (EM run started)
- 124250f brd-04 step 2: inputs read from power, thermal, layout, chirp and targets, gaps named
- 33b3e2c brd-04 step 1: rf_nets.yaml, 39 RF nets in six chains selected from the netlist
Notes:
- step 3 EM run started 2026-12-18 on the sim image: `./run --sim python3 analysis/rf_chain/sim/coupler_z1.py --run`, shell PID 110523 (docker container of image fmcw3-sim), log runs/brd-04/coupler_z1.log.
- Order: coarse mesh first (235x121x52 = 1.48M cells, about 130 timesteps/s, four driven ports), then fine (detail 0.035 mm, about 4x the cells at roughly half the time step). Expected: coarse about 40 to 60 minutes, fine several hours. Results land in analysis/rf_chain/sim/em/coupler_z1_{coarse,fine}.json (commit them when both exist). `--show` prints them; the cache is keyed by the parameter set and stackup, a rerun skips what is stored.
- if the process dies: rerun the same command; `--plan` first if the board, stackup or script changed (it rewrites analysis/rf_chain/build/em_jobs/coupler_z1.json, gitignored).
- inputs gaps (step 2): layout.yaml has no segment for the U12 nets Net-(U12-RF-IN) and Net-(U12-RF-OUT) (U12 and C300 are in layout's no_geometry_parts: board net names differ from the netlist's), and none for the four IF nets (brd-05's). thermal.yaml local temperatures are large (U14 158.7 C still air typical at 25 C ambient, 284 C hot corner): used as read, a thermal-domain matter.
- Johanson: the .s3p header reads 'JTI P/N: 5400BL15B050'; the sheet of the fitted 5400BL15B0050001E prints 'Legacy P/N: 5400BL15B050' on every page, so the file is the fitted part (test_rf_nets).
- netlist crosses the RX channels: RX1 (U27) feeds U29 RF2+/RF2-, RX2 (U28) feeds RF1+/RF1-; the IF1 pair is therefore RX2's.
- step 3 EM run, fixed 2026-12-18: the first run (PID 110523) was stopped. Cause: the port lines ended at the port start (an open end in the PML-backed slab, ports are unterminated, Feed_R inf), so the waves reflected and rang for ever; plus the drawn F.Cu pour reached the idealised port-1 line (shorted it), and every layer's pour formed trapped cavities. Fixes: lines run on to the domain edge; F.Cu pour cleared 0.3 mm round port lines; ground = In1 solid plane + F.Cu pour + GND vias F.Cu-In1 (In2..B.Cu dropped); dielectric F.Cu-In1 only; smaller domain; max timesteps 200k.
- coarse (detail 0.07): 647k cells, 307 s for four ports. fine (detail 0.047, 1.5x): 1.29M cells, 1151 s. Both stored in analysis/rf_chain/sim/em/. Coarse vs fine in band: through 0.07 dB apart, coupling 0.81 dB apart, directivity 3.5 dB apart (not settled). Coupling about -17.9 dB (fine), not the nominal -15; directivity 11-12 dB; return loss 11-13 dB.
- port 2's real In1 has a cutout beyond x=4.6 mm (SMA launch); idealised as solid In1 in this model. No run is in progress.

cardkit notes (step 11)
- Top-level `literal:` must be used on two or more cards; a literal used on one card, or on none, is an error. Put single-card literals on the card, and an unused one fails the check.
- `--strict-numbers` reads every typed number with a unit in prose, equations and visual notes (also "1 dB", "50 m"); only templates, `names:` and `literal:` pass.
- A card with two wide panels (1x2 subplots) is squeezed in the PPTX picture slot; draw figures near 4:3, stacked panels, and keep one picture per card where the equation panel sits under it.
- Equations sit under the picture in the PPTX; a figure taller than about 4:3 overlaps them.
- `analyze.py` runs the domain tests before the cards; one failing hand-check test (here test_rfc07 after the EM cache appeared) stops the card build, so `--skip-tests` was used to build and look at the pages. Not a way to pass the step: the full run must pass once the EM state is final.
- A card template pulls `note` or `reason` of a row; where the row has no reason the lead is empty (tx_power_sma uses `reason`).
- `analyze --check` reports stale freshness as soon as any listed input (cascade.py, coupler_z1.py, sim/em/*.json) changes, so the cards cannot be checked clean while the EM work is in progress.
- step 3 finest mesh (detail 0.035 mm, 2.37M cells, 2933 s for four ports; log runs/brd-04/coupler_z1_finest.log). At 5.75 GHz coarse/fine/finest: coupling -18.64/-17.84/-18.20 dB, through loss 0.45/0.39/0.50 dB, return loss S11 -10.83/-11.71/-10.36 dB, directivity 8.8/11.7/10.6 dB.
- convergence is an oscillation, not a monotone approach: no metric settles by the honest rule (fine-to-finest within 0.3 dB and monotone-shrinking). Coupling fine-to-finest 0.38 dB (not settled, no Richardson estimate: steps alternate in sign); read it as -18.2 dB, envelope -18.7 to -17.8. Through loss steps 0.07 then 0.12 dB (inside 0.3 dB, trend not monotone, so flagged). Return loss 1.4 dB step. Directivity range 8.7 to 12.4 dB (not settled). Likely cause: the 0.14 mm gap and copper-edge staircasing, not resolved by uniform refinement.
- round 3 (2026-12-19), EM port impedance: the cached Z1 lines read 82.5/82.5/79.5/79.2 ohm (finest) against 49.7 to 52.3 ohm in layout.yaml. Cause: openEMS's MSLPort current probe is a zero-height loop at the port's start height (the substrate top, strip underside); with the 0.035 mm thick F.Cu strip the loop closes inside the copper cell and misses the top-surface current, so I is too small and Z_ref = V/I too large. A straight-line test with the same mesh gave 79.8 ohm with the stock port and 51.9 ohm with probes spanning the strip; a numpy 2D Laplace check of the modelled cross-section (h 0.107, er 4.1, w 0.169, t 0.035, mask 3.8) gives 51.9 ohm with mask and 55.7 ohm without. Not the substrate, the ground or the mask. Fix: _enclose_strip in sim/coupler_z1.py (params port.current_loop), caches invalidated, all three meshes rerun (coarse 282 s, fine 1060 s, finest about 2900 s; log runs/brd-04/coupler_z1_round3.log).
- round 3 EM at 5.75 GHz before (coarse/fine/finest): line Z 75.9-79.9 / 76.9-80.2 / 79.2-82.5 ohm; coupling -18.64/-17.84/-18.20 dB; through loss 0.45/0.39/0.50 dB; S11 -10.83/-11.71/-10.36 dB; directivity 8.8/11.7/10.6 dB. After: line Z 49.4-51.9 / 50.1-51.3 / 51.1-52.8 ohm; coupling -18.43/-16.90/-17.44 dB; through loss 0.07/0.11/0.09 dB; S11 -32.9/-25.7/-34.4 dB; directivity 24.9/11.4/13.4 dB. Not settled by the rule (coupling fine-to-finest 0.55 dB, alternating); through loss steps 0.043 and 0.025 dB, inside 0.3 dB but sign not monotone.
Verify: PASS 2026-12-19: analyze --check --breadth-only --strict-numbers rf_chain OK (605 s); pytest guards + analysis/rf_chain/tests 109 passed; tools/audit.py --check rf_chain ok; tools/steps.py --check brd-04 ok
Independent review: verifier calibration (4/4 seeded defects, 0/37 false positives) + round-1 numbers and steps reviews + five round-2 rechecks; 44 gaps, all fixed (analysis/rf_chain/audit.yaml); Z1 EM port-impedance error found and fixed (lines 80 -> 52 ohm, three meshes rerun, not settled: R19)
