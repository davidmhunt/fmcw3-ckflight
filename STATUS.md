# Project status

**As of 2026-12-29.** Current state across goals, analyses, purchases, and decisions waiting on you.
The plan of record (architecture, rules, waves, open engineering decisions, gates) is [`PLAN.md`](PLAN.md);
live directive state comes from `friday status`; the change record is [`docs/board-changes.md`](docs/board-changes.md);
part choices and the purchase list are [`docs/par-03-choices.md`](docs/par-03-choices.md).

- **Active board:** **2-RX** (`kicad/`, LTC2292 ADC + LP5907 at U39; schematic changes of `par-04`, `par-12`, `par-17`, `par-20` applied; PCB layout waits for Step 6; **4 boards**).
- **Shelved board:** **1-RX** (`kicad-1rx/`, shelved 2026-12-08, frozen; `docs/history/goals/rx1-shelved.md`).
- **Requirements:** `REQ-01`..`REQ-11` in [`docs/requirements.md`](docs/requirements.md) (`5.60–5.90 GHz`, IF `20 kHz–2 MHz` / `3 MHz` stretch, `24.4 dBm`, `0–70 °C` / `-40–85 °C` goal, `12 V ±5 %`, `10–20 mm` edge growth, 4 boards); derived limits in `spec/limits.yaml`; provisional board link-budget outputs in [`docs/board-parameters.md`](docs/board-parameters.md).

## Live snapshot

<!-- status:begin -->
*Generated from `docs/goals/`, `docs/directives/`, `analysis/index.yaml`, `spec/evaluations.yaml`, and `spec/findings.yaml` by `tools/render_status.py` — do not edit this block by hand.*

### Live goals

| Goal | Status | Directives |
|---|---|---|
| [`analysis-breadth`](docs/goals/analysis-breadth.md) | running | 13/15 done |
| [`build`](docs/goals/build.md) | blocked: par-19 | 0/3 done |

Finished, superseded, and shelved goals live in [`docs/history/README.md`](docs/history/README.md).

### Analysis & findings snapshot

| Register | Snapshot | Details |
|---|---|---|
| Domains (`analysis/index.yaml`) | 12 domains (11 breadth, 1 empty); 1071 survey rows (541 flagged); 11/11 audited | [`analysis/INDEX.md`](analysis/INDEX.md) |
| Evaluations (`spec/evaluations.yaml`) | 86 planned evaluations: 10 done, 71 flagged, 0 not evaluated, 5 planned | [`docs/evaluations.md`](docs/evaluations.md) |
| Findings (`spec/findings.yaml`) | 140 findings (83 open, 36 confirmed, 15 corrected, 6 closed) — severity A: 6, B: 74, C: 60 — 134 non-closed without Step 5 disposition | [`docs/findings.md`](docs/findings.md) |
<!-- status:end -->

## Where we are

| Step | Scope | State |
|---|---|---|
| **0–3** | Parts close-out (`pre-reset-2026-12-14`), repo reset, `analysis/power/` prototype slice (58 rows, 19 flagged, `P10` headroom deep dive), Option A cycle removal, audit-prevention guards, blind `verifier` calibration (`4/4` recall, `0/24` FP) | **done 2026-12-14/15** (merged into `falcon_development`) |
| **4** | **Breadth** (`analysis-breadth`, `brd-01`..`brd-13` on branch `friday/analysis-breadth`): 11 standalone domains in waves (`## Waves` in [`docs/goals/analysis-breadth.md`](docs/goals/analysis-breadth.md)), `system` (`brd-11`) convergence sweep & ranked Depth Backlog, and `brd-13` close-out removing `archive/` | **active — `brd-01` (`power`) is next** (goal & directives approved 2026-12-15) |
| **5** | **Depth** (`analysis-depth`): deep dives selected from the Breadth backlog, Order-Gate finding dispositions, `docs/bringup-procedure.md` bench checklist, `docs/firmware-requirements.md`, Schematic Change List #1 | not planned yet |
| **6** | **Changes & Build** (`changes`, `build`, 2-RX only): apply accepted schematic changes, re-verify via `tools/analyze.py --all`, outline resize, single layout pass, post-layout checks, ordering BOMs, fab package | not planned (`build` holds `par-18`, `par-05`; `par-19` superseded) |

No layout work (`Update PCB`, `par-18`) runs before Step 6's first change pass. Layout notes from `par-12` and `par-17` stay in `runs/<id>/notes.md` for `par-18`.

## Waiting on you

0. **Unattended run stopped (2026-12-19) after wave 5, as planned.** Waves 3-5 are done: brd-04, brd-05, brd-06, brd-03, brd-10 (drafted by Antigravity as a whole lane), brd-12. brd-11 and brd-13 were not started. Nothing stopped the run early. Every new finding and rating below is mine and marked for your review; the A findings are P38 and P39 (brd-03). Rows on stand-in models are listed per directive. Not done: `./peer-sync.sh push` (skipped after two failures; the laptop is behind) and nothing was pushed to GitHub.
   - **Wave 5, brd-12 bringup** (`docs/bringup-procedure.md` generated from the power, sequencing, clocks and digital_io hand-overs and the board file; three review rounds, 18 gaps fixed):
     - **No staged power-up is judged safe beyond S0:** S1 (1V0) cannot be turned off safely as judged (removal not screened); from S2 turning the supply off pulls U23's ADJ below ground (P27, B); from S5 U21 is held 6.4 V OUT over IN on removal (P39, A); entering full power breaks P3, P23, P26 (B). BU7 (B) and BU4 (B).
     - **Severity ruling (for your review):** BU4, BU6, BU7 stay B: the damage mechanisms in those states are rated where they arise (P24, SQ5 B; P38, P39 A), bringup cites them.
     - **Isolation options (none recommended):** none of the three creates a state judged safe (BU4, BU5, BU6, B). Option (b) as worded ("one break between RF/PA and digital") was modelled as one break at the 12 V node; isolating the 3V0 RF rail would need a second break at U20's input: your reading.
     - **Board file behind the schematic (BU3, C, for your review):** U50, U51, R306-R308, C308, C309 have no footprint; U21 sits on the old LP2985A SOT-23-5 footprint (pin 1 on 12 V where the TPS7A4901 needs 10V; pads 6, 8, 9 missing); U12 lacks pads 4-7; R19 sits where C308 is. Rated C because Update PCB + DRC in the layout pass cannot be skipped; it would be fatal if it were.
     - **Test access:** no rail has a dedicated test point (BU1, C); 24 control nets only at fine-pitch IC pads or over the 5 mm ground-reach screen, which is the analysis's own assumption (BU2, C); 13 of 16 RF reading points have no u.FL tap (BU9, B); 18 of 39 bench measurements in other findings name no point the survey can screen (BU10, C); three values unpublished (BU8, C).
     - **Report tool:** the PDF running header overlaps the title in every domain (cardkit).
1. **Directives to review:** None right now (`analysis-breadth` `brd-01`..`brd-13` approved 2026-12-15; `brd-01` and `brd-07` are marked for your report review as they set the Step 4 pattern).
2. **Purchases (4 boards, ordered 2026-12-14):**
   - **In transit (JLC global sourcing `COB202612150136857`, ETA `2027-01-07`):** 17 baluns, 4 `LTC2292`, 3 `ADL5802` (6 total with 3 held), 4 `PJ-102AH`, 6 `PL133-37TI-R`.
   - **In JLC library (complete):** 4 `HMC431LP4E`, 8 `MLG1005S0N6BT000`, `U30` (`XC7A100T-1FTG256I`, bought 2026-12-08).
   - **Awaiting quote / decision:** 1 `LT6232CGN#PBF` on JLC pre-order (awaiting quote; 3 held + 1 pre-order = 4 boards, no spare `U45`).
   - **Left to buy:** 15 `CONSMA003.062` SMAs from DigiKey (`./run parts/sourcing_routes.py` generates the latest order pack in `parts/out/orders/<date>/`). All inventory is tracked in `parts/inventory.csv`.
3. **Open engineering decisions:** Tracked in one place at [`PLAN.md` §7](PLAN.md#7-open-engineering-decisions-yours).
   - **Locked for Step 4 on 2026-12-15:** stackup (`JLC06161H-3313`, [`docs/references/jlc-impedance-2026-12-15.md`](docs/references/jlc-impedance-2026-12-15.md)), cooling Breadth cases (still air `10 W/m²·K` + vented case `20 W/m²·K`), PLL PFD Breadth cases (as-built `40 MHz` main + `20 MHz` special case).
   - **Decided 2026-12-29 for `brd-11`:** the analyses give the board specification to your link budget (not the reverse); isolation 40 dB, VSWR 2:1, a 1 ms reference ramp and the 0.3 / 3 m leakage path are held for verdicts with published sweeps; power is cleared, only restricted and protected bands are judged (5.60–5.65 GHz, 5.895–5.925 GHz, harmonics in 15.205 bands). brd-11 was amended to match and needs your re-approval of the goal's plan.
   - **Still needed at Step 5:** TX power shortfall (`R16`), final housing & PLL PFD rate, and Step 6 physical/test-point/filter/GPLv3 choices.
4. **To fetch:** the ST `LD39200` SPICE model ([`docs/user-fetch.md`](docs/user-fetch.md)). Until then the stability of those regulators (`P36`) stays flagged; a bench step would also settle it.
5. **LTspice installer copy (decide):** ADI replaced the LTspice installer at the same URL on 2026-12-01. `software/manifest.yaml` now pins the new sha256 (`33b68384...`). Another swap will fail the `fmcw3-sim` image build. Decide whether to keep a copy of the installer.
6. **Simulation image not yet swapped (brd-15):**
   - `fmcw3-sim:candidate` is the pinned build: Ubuntu snapshot, hashed pip and openEMS build dependencies, and the openEMS commit.
   - `fmcw3-sim:latest` is still the unpinned 2026-11-20 image, because brd-15 compared only `fmcw3-tools`.
   - Swapping it needs a sim comparison run, for example the sim-marked tests and one openEMS case on both images. Say if you want that run before the depth goal. Until then, `--sim` runs use the old image.
7. **Findings to review (severities applied by the rubric, marked for you).** Details are in `docs/findings.md`.
   - **Wave 2c, brd-08 clocks:**
     - **R2 B:** the PLL loop is unstable at the as-built chirp start, typical case; the band is stable.
     - **N1 B, N2 B:** VCO band and tuning, and the PFD at 40 MHz is above the 32 MHz limit.
     - **N4 B:** ADC clock and REFIN above their absolute maximum / AVDD.
     - **CK1 B:** Y1 at 55 ppm vs the FT2232H's 30 ppm.
     - **CK2 C:** chirp flyback does not settle.
     - **CK3 B (raised from C in review):** Y2 can sit above the ADC's maximum fs, and C308 is under the TCXO's minimum.
     - **CK4 C:** charge-pump and CSR settings.
     - **The CLK-09 stray capacitance is an unsourced assumption:** 3 pF typical (A-STRAY).
     - **CLK-07 has no spur limit:** REQ-11 `spur_limit_dbm` is yours to set.
   - **Wave 2c, brd-09 digital_io:**
     - **IO1 B, IO4 B, IO6 B:** you confirmed these.
     - **IO2 B:** could be C by consequence (53 mV over the recommended VIN, inside the absolute maximum).
     - **IO3 C, IO5 C.**
     - **P7 B:** you decided this on 2026-12-18.
     - **P30 C:** corrected.
   - **Wave 3, brd-04 rf_chain** (second verifier calibration 2026-12-19: 4/4 seeded defects found, 0 false positives):
     - **R1 A:** QPA9501 U14 pin 9 (VCC3) has no DC feed (net {C306.2, C307.2, U14.9}); the PA's third stage is unpowered as built.
     - **R14 B:** antenna ports have no ESD part and no DC return. Kept at B to match your P7 call; read strictly by the rubric it would be A.
     - **R16 B, N7 B:** TX power 20.84 dBm typical at the SMA (21.04 at the PA output) against the 24.4 dBm requirement.
     - **R6 B, R18 B:** the mixer LO level follows Z1 and the TX-port load: -3.3 dBm typical, -22.2 to +15.4 dBm at the corners against -10/+10 dBm (p3); 4.6 dB under the 20 dBm absolute maximum (p5).
     - **R4 B:** receive overload margin is thin with the 40 dB isolation placeholder (worst cascade IIP3 -15.35 dBm, including a 3.2 dB roll-off read from Fig 56).
     - **R8 B, R13 B, T6 B (raised from C by the rubric):** IF bias through 49.9 ohm; gain blocks on 2.93-3.0 V below their range; R51-R54 and R302 over their 0402 rating (T6 unscreened).
     - **R5 B, R10 B, R11 B:** splitter arm into the ADF4158 unterminated, its RFIN impedance unpublished; mixer VSET voltage not given by the sheet.
     - **C:** R9, R12, R15, R17, R19 (the Z1 EM is not settled over three meshes: coupling -17.4 dB, envelope -18.6 to -16.8 dB, against -15 dB nominal), R21, R22 (the detector reaches 0.98 V against the 1 V XADC range), R23, R24.
     - **Stand-in models (rows that rest on an assumption, not a vendor model):** A-STAGE1, A-IF (45 mA is the choke rating, an upper bound), A-DELAY, A-TARGET, the 40 dB TX-to-RX isolation placeholder, the PA held at P1dB as an estimate (Psat unpublished), the LO reference plane at the U26 input, the S22 file phase assumed at the PA pins, the Fig 56 IP3 roll-off assumed equal at VSET 2 V, and every stage without a vendor S-parameter file (R24).
   - **Wave 4, brd-05 if_adc:**
     - **B:** N3 (IF flatness 3.96 dB typical, 5.76 worst, against ±1 dB), I1 (the as-built FIR is a high-pass: 2 MSPS against 5, alias rejection 0 dB against 17.6 dB).
     - **I7 B, I9 B (I7 raised from C):** at the 40 dB isolation placeholder U45 clips on every ramp (ramp-start step 3.4 V against 1 V); full scale needs 52 dB typical, 71 dB worst. Kept B because the isolation is a placeholder and nothing is damaged; if you take 40 dB as the expected isolation they read A.
     - **I12 B:** ADC pins up to 0.29 V over VDD + 0.3 V at the placeholder isolation; clamp current ≤ 11.9 mA against the sheet's 100 mA latch-up figure, no continuous rating on the sheet.
     - **C:** I3 (NF 35.9 dB as built against 6.4 dB ideal at 100 kHz; floor 2.5 dB under the reference at worst), I6 (ADC track settling 5.2 LSB at 2 MHz), I10 (range 474 m typical, 62 m worst), I11 (RX1-RX2 0.53 dB / 2.1° at 100 kHz, 20.6° at 2 MHz; no IF phase-match requirement exists: yours to state), I14.
     - **Placeholders used (yours to set):** target cross-section 1 m², detection SNR 13 dB, antenna gain 18 dBi (the working values of I10's text; `spec/targets.yaml` has none).
     - **Stand-ins:** mixer IF output resistance (unpublished, swept 120 ohm to open), U45 GBW at 3 V read from a curve, U45 noise current typical only, distortion and crosstalk curves at other supplies/gains, which 16 of the 32 FIR accumulator bits are output (A-OUTPUT-BITS), LTC2292 sampling switch from p16 Fig 2 (typical, swept), the Fig 56 roll-off assumption carried from rf_chain.
     - **Found after brd-04 closed (yours to decide):** the rf_chain receive cascade uses the mixer's SSB noise figure in a plain Friis cascade; with a real-IF homodyne the LNA's noise at the image sideband also converts, so the front-end NF (2.01 dB) is likely about 3 dB optimistic (about +1.4 dB on the ideal-decimator board NF, under 0.2 dB as built). brd-05 states it as a caveat; fixing rf_chain means reopening brd-04.
   - **Wave 4, brd-10 spurs** (drafted end to end by Antigravity as a whole lane; reviewed and fixed under the same gates, 27 gaps over three rounds; every level from its owner's hand-over; limits are the open `spur_limit_dbm` at each spur's own bin floor):
     - **Regulatory, every row "if this rule applies" (which rule applies is your position):** R9 (raised C to B): the VCO-sourced TX 2nd harmonic at 11.6 GHz lies in the FCC 15.205 restricted band 10.6-12.7 GHz, so 15.247(d) and 15.249 both point to 15.209 (500 µV/m at 3 m, -41.25 dBm EIRP); it is 9.8 dB over at 0 dBi with no harmonic filter footprint. SP6 (new, B): the fundamental is over FCC 15.249 (50 mV/m), 15.247(b)(4) (18 dBm conducted with the 18 dBi placeholder antenna, 2.8 dB over typical) and ETSI EN 300 440 (25 mW EIRP, 24.8 dB over); at the high power corner it is also 2.8 dB over the 15.247(b)(3) 1 W conducted limit whatever the antenna. FCC text was read from the Cornell LII mirror (eCFR unreachable) and quoted in `spec/regulatory-restricted-bands.md`; please confirm against the eCFR.
     - **In-band spurs:** the as-built tune-line spur is 6.2 dB over its bin floor at typical (P33, supply_noise owns it, B). SP1 (C, lowered from B): the 20 MHz PFD special case is 23.9 dB over at typical; not the board as built, so it would carry P33's B if 20 MHz is adopted. SP2 (C): load-edge and PA-keying spurs over only at worst bounds. SP3 (C): clock, USB (60/480 MHz lines drift inside the IF) and PFD spur levels unpublished. SP4 (C): `spur_limit_dbm` open. SP5 (C): TX 3rd harmonic and the PA's own harmonics unpublished.
     - **Stand-ins:** antenna gain 0 dBi and the 18 dBi placeholder at the harmonics; 40 dB isolation, NF and path placeholders inherited.
   - **Wave 4, brd-03 sequencing** (behavioural regulator models from the datasheets, no vendor models; four review rounds):
     - **Two A findings, for your review:** P38: on 12 V removal while transmitting, the ADF4158's VP (5V) falls 2.05 V below AVDD (3V3A) against -0.3 V; the 5V loads draw up to 0.5 A typical (0.84 A worst) back through U1's VDD-to-VP structure from 57 µF on 3V8/3V3A. P39: U21's output stays 6.43 V above its input on every removal (rating +0.3 V); 0.21-0.34 A through the OUT-to-IN structure, ~14 µC.
     - **The rating rule I applied (for your review):** A when the excursion happens at the typical corner on every cycle (12 V removal while transmitting counts as foreseeable handling), a source drives a credible path (a structure implied by a rating counts), and the peak current reaches 100 mA (the latch-up current in LTC2292 Note 3, applied to other parts as an assumption); else B, naming the condition that fails. It gives A for P38, P39 and B for P24, N6, P27, P37, P41, SQ3, SQ5.
     - **B:** P3 (1V8 ramp 51.9 ms vs 50 ms), P23 (3V3D ramp 0.17 ms vs 0.2 ms, raised from C), P26 (U51 release margin -3.9 mV at the rated bound), P24, N6, P27, P29, P37, P41 (breaks the QPA9501's written order: PA enable off before VCC), P28 (USB back-feed of 3V3D to 3.3 V through an assumed clamp), SQ3, SQ5, SQ6 (DM/DP 0.03 V under their limit). Several were raised from C (P23, P24, P27, P28, P29, P37, P39 to A, P41).
     - **C:** P25 (rail fall order inverted; 2.625 V rule met), SQ1 (start-up overshoot not evidenced), SQ2 (U23 can start before U50 holds it off), SQ4 (12 V node holds ~3.7 V for minutes after a wall switch-off, no bleeder assumed), SQ7 (FPGA reconfigures after any 0.3 ms dip).
     - **Closed as not applicable as built (please confirm):** P32 and N5 (no BAT54 fitted).
     - **Safe powered states for brd-12:** 33 states; safe: off, 1V0 alone, 1V0+1V8; the as-built running state is "not screened" (ADC clock pin at 0 % margin, P24).
     - **Stand-ins:** adapter bulk capacitance 100-2200 µF and no bleeder (A-ADAPTER), plug-in ramps 0.1-100 ms, assumed OUT-to-IN diodes and ADJ clamps, enable hysteresis 50 mV, VPOR 0.8 V, FPGA POR threshold from DS181 data-retention levels, USB VBUS 4.75-5.25 V (USB 2.0 standard value), sense-pin ripple from the bucks' output ripple.
     - **Outside the directive:** the U14 symbol value in the schematic still reads TQP5525 (fitted part QPA9501TR13); tools/cardkit/render_html.py crashes on a row-level `row_no_follow` (undefined `short_labels`).
   - **Wave 4, brd-06 supply_noise** (every limit here is a reference floor resting on the 40 dB isolation and NF placeholders; REQ-11 and its `spec/limits.yaml` entries are still open):
     - **P33 B:** 12 V buck tones through U21 and U7 put a VCO sideband of -46 dBc typical on the TX; on the leakage it is 6.2 dB over the floor at typical (worst is a stacked bound past the IF table end, an overestimate).
     - **R3 B:** phase noise on the leakage is 0.7 dB under the floor typical, 33 dB over worst; the floor needs 39 dB isolation typical, 73 dB worst.
     - **Severity rule applied (for your review):** a spur over the placeholder floor at typical is B; one over it only at a worst bound resting on assumptions is C. P5 went C to B and back to C by this rule; I8 lowered B to C (tones at the ADC at least 7.4 dB under).
     - **C:** P5 (FPGA load edge on 3V3D, an assumption, 35 dB over at worst), P34, P35 (PA keying: 5V worst 4.81 V with U22 in dropout; IF line 1.2 dB over at worst), P42 (LNA AM 0.8 dB over at worst), I8, SN1 (rejection curves end below the buck harmonics), SN2 (PLL supply sensitivity unpublished), SN3 (mixer and gain-block sheets do not cover the rails), SN4 (FB4 value BLM18PG181SN1D vs MPN BLM18KG221SN1D), SN5 (bead models used below their 1 MHz range at the FB1/FB6/FB13 resonances).
     - **P14 (brd-01's finding):** one evidence sentence appended: the 5VF node at the mixer reaches 4.753 V at the worst keying corner, 2.6 mV over the ADL5802 4.75 V minimum (static minimum 4.646 V already out of range). Severity unchanged.
     - **Stand-ins:** FPGA current edge (A-FPGA), MLCC ESR 50 mohm and 0.5 nH mounting loop, DC-bias curve of one 10 µF part for every class II capacitor, PA/LNA gain proportional to supply (no sheet curve), HMC431 pushing at Vtune 5 V only, TCXO and U6 supply sensitivity estimated (bench reading needed), LD39200 from plots (P36), IF gain held past 3 MHz.

## History

Pre-reset `analysis` headlines (`ana-01`..`ana-05`) and the 2026-12-01..2026-12-08 decision log were archived to [`docs/history/pre-reset-status-2026-12-14.md`](docs/history/pre-reset-status-2026-12-14.md). All finished, superseded, and shelved goals and directives are indexed in [`docs/history/README.md`](docs/history/README.md).

## Keeping this page current

- Refresh the live snapshot block whenever goals, directives, domains, evaluations, or findings change: `./run uv run python tools/render_status.py` (`--check` verifies in `tests/test_status.py`, auto-skipped inside `.lanes/` worktrees).
- Update the **As of** date and *"Waiting on you"* when an order is placed, a decision in `PLAN.md` §7 is made, or a milestone shifts.
