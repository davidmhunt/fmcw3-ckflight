# Project status

**As of 2026-12-15.** A hand-kept overview across every goal and directive: where we
are, what is waiting on whom, and what comes next. Live directive states come from
`friday status`; the change record is `docs/board-changes.md`; part choices and the purchase list
are `docs/par-03-choices.md`. The plan itself (order of work, gates, scope) is `PLAN.md`. This
page links to those and does not repeat them.

**Requirements set 2026-12-08** (spec-01): [`docs/requirements.md`](docs/requirements.md) numbers
them REQ-01 to REQ-11 (band 5.60-5.90 GHz, IF band 20 kHz to 2 MHz with 3 MHz as the goal, TX power
24.4 dBm, ambient 0 to 70 C with -40 to 85 C as the goal, 12 V +/-5 %, the board grows 10-20 mm per
edge, 4 boards since 2026-12-14). What the board gives the user's own link budget is
[`docs/board-parameters.md`](docs/board-parameters.md) (provisional until the Step 4 `system` directive, brd-11); the 94 findings (73 open)
are [`docs/findings.md`](docs/findings.md); the limits derived from the requirements are
`spec/limits.yaml`.

## Where we are

One board goes forward. **The 1-RX was shelved by the user on 2026-12-08**: goal `rx1-shelved`
holds rx1-07, rx1-06 and rx1-04, `kicad-1rx/` is frozen as it is, and all work goes to the 2-RX.

| Board | Project | What it is | State |
|---|---|---|---|
| **2-RX** | `kicad/` | The full upstream design, two receive chains, **LTC2292 ADC** (decided 2026-12-03; the AD9238 change of par-16 is undone by par-20 and kept as the fallback) | Schematic changes of par-04, par-12, par-17 and par-20 (ADC back) applied; par-20 accepted 2026-12-14. The PCB is not updated; layout waits for the change pass |
| 1-RX | `kicad-1rx/` | Shelved 2026-12-08; frozen. Its power-sequencing fixes (F3a, F4e, the 3V0 enable order) are carried to the 2-RX through ana-02 step 6 | Schematic changes of rx1-03 and par-17 applied; nothing further planned |

You reset the plan on 2026-12-14; the old order of 2026-12-03 is superseded and the plan of record
is `PLAN.md` (the previous one is `docs/history/PLAN-2026-12-13.md`). The work now runs in
this order (`PLAN.md`, section 4, "Order of Work"; Steps 0-3 are interactive with you, Steps 4-5 are Friday goals):

| # | Step | Goal / branch | State | Notes |
|---|---|---|---|---|
| 0 | Parts close-out and a clean base | `parts` (done, 23/23), `rf-review` (done, 2/2) | **done 2026-12-14**: par-20, par-21 and par-22 accepted 2026-12-14; `origin/friday/parts` merged into `friday/analysis`; board quantity 4; old `PLAN.md` replaced; `stash@{1}` dropped; PR #4 of `friday/analysis` merged into `falcon_development`; tag `pre-reset-2026-12-14` | par-21 takes "already bought" from your JLC library export of 2026-12-08 |
| 1 | Repo clean-up, Pillar 2 reorg, Pillar 1 polish | branch `reset` | **done 2026-12-14** | Target layout live with 11 empty domain folders, `parts/reports/{decisions,availability}/` + `parts/legacy/`, `spec/` + `analysis/_shared/`, guards & 4 cardkit fixes, Docker `xelatex` built, full pytest suite green |
| 2 | Prototype slice `analysis/power/` (rail voltage, P10) | branch `reset` | **done 2026-12-15** | Gate A (breadth: 58 rows, modular `models/`, breadth SPICE consistency check, cardkit HTML/PPTX/PDF upgrades) & Gate B (`P10` headroom deep dive: Option C recommended, settled 1.1 MHz ngspice + Murata `FB13` vendor model anchored to `0.1 dB`) accepted; independent rubric audit + PPT audit defects fixed; `docs/analysis-rubric.md` locked; post-Step-3 full build with PDF `~80 s` (`--no-pdf` `~25 s`, `--check` `~21 s`, `--set` `~2 s`; Rule 6 budget `180 s`) |
| 3 | Cycle removal, audit-prevention hardening, settle rules & live docs; merge `reset` | `reset` into `falcon_development` | **done 2026-12-15** | Rule 5 Option A cycle removed (`power` evaluates `ambient` + `rated_bound` non-placeholder, `thermal.yaml` seed removed, domain-level DAG enforced, `bringup` registered + 10 `HANDOVER_OWNERS`, thermal baseline `h=10/20` locked in `corners.yaml`); Step 2 audit-prevention guards landed (SPICE `uic` + mode-separated DC/ripple settling + `5*max_tau_s`, SPICE-vs-KiCad topology/MPN helper, cardkit anti-drift + `row_no_follow`, curve-aware `pypdf` table-text check over 151 constants, freshness input-coverage & CLI `--show`/`--set` guards, findings register Step 5 ranking & Order-Gate `disposition`); blind `verifier` calibration passed (**4/4 recall, 0/24 false positives**); live docs & `.claude/friday.json` settled; `reset` merged into `falcon_development` |
| 4 | **Breadth**: one analysis per domain, every part, rail, net and interface | Friday goal `analysis-breadth` | **next** (prepared 2026-12-15; goal in `docs/goals/analysis-breadth.md`, its 86 evaluations in `spec/evaluations.yaml`, status in `docs/evaluations.md`; directives `brd-01`..`brd-13` approved 2026-12-15; `brd-01` is next) | `brd-01`..`brd-12` in topological waves (11 standalone domains incl. `bringup` + `system` convergence sweep & ranked Depth Backlog). Wave 2, and `brd-03` with `brd-10` in Wave 4, run in parallel lanes (`tools/lane.py`); the rest one after the other. Findings use severity A (damages the board, or it will not work without rework), B, C; each directive checks its own findings against A |
| 5 | **Depth**: probe what breadth flagged | Friday goal `analysis-depth` | not planned yet | You select from the ranked Depth Backlog |
| 6 | Changes, re-check, build | `changes`, `build` | not planned; 2-RX only | `build` holds par-18, par-05 (par-19 is superseded) |
| - | Done before the reset | `foundation` 9/9 (PR #1 merged), `analysis-audit` 1/1 | **done** | |

The pre-reset goal `analysis` is **blocked: superseded** (8/13: spec-01, ana-01, ana-10, ana-02, ana-03,
ana-13, ana-04, ana-05 done; ana-06, ana-07, ana-08, ana-09, ana-11 and par-19 are marked superseded, and their scope
moves to PLAN.md Steps 1 and 4; par-19's runbooks become per-domain READMEs). Nothing about them waits on you any more.
The state of its finished work follows. **ana-01 to ana-05 are done and were audited on 2026-12-12/13 under the survey-first rule** (`docs/history/goals/analysis.md` Rules; record `docs/history/analysis-audit-2026-12-12.md`): each analysis opens with a whole-board survey (`coverage.yaml`: every part, rail and net of its subject in one row with its method, worst case, limit and status) and then deep dives of the flagged rows; worst cases are searched on the effect judged, in the unit of its limit, with one corner table each. The headlines, with finding ids (the register runs through P42, I14 and T7): **ana-01 power** (`31_power`, 89 rows, 32 Gap): in still air at 70 C 3 of 13 hot parts (U14, U20, U30) are over their junction limit at the typical case and all 13 at the worst case (P9, T1); the 12 V hot plug rings to 39.2 V at C64 against the 24 V jack, 13.6 to 47.2 V over the assumed cables, with no protection (P4, P22); the bucks' phase margin is 22 to 25 deg typical against 45 in a behavioural model, and at its worst corner the 1.0 V and 5.6 V load steps oscillate and the 3.8 V step does not settle in 1 ms (P18); the LD39200 stability is not shown (P36); U21 has 1.48 of 2.2 uF (P11); four rails sit outside a load's range (P14 to P17); U22, U24 and U25 have no headroom at the worst case (P10). **ana-02 sequencing** (`32_sequencing`, 53 rows, 18 Gap): 1V8 ramps in up to 59.2 ms against the FPGA's 50 ms, 18 % over (57.3 ms over 0 to 70 C; P3); the 3V3D ramp is 0.143 ms against 0.2 ms (P23); the FPGA rails fall in the wrong order at 12 V removal (1V8 4.2 ms after 1V0; P25); the PLL pins go 1.06 V above AVDD (P37) and the ADJ pins to -0.65 V (P27); U21's output stays 6.57 V over its input (P39); MUXOUT may drive the FPGA 3.51 V over VCCO (P40); U51's release margin is +5.8 mV at the rated temperature (P26, Marginal). **ana-03 RF chain** (`33_rf_chain`, 36 rows, 10 Gap): TX power 23.6 dBm typical (0.8 dB under the 24.4 dBm asked) and 7.0 dBm at the worst case (R16); the LO at the mixer is -3.3 dBm typical and -23.3 dBm at the worst case against its -10 dBm minimum (R6); the receiver tolerates 41 dB of TX-to-RX isolation typical and needs 52 dB at the worst case against the 40 dB placeholder (R4); the PLL arm of the splitter is unterminated and its impedance unpublished (R5, R10); the mixer outputs sit at 3.45 V against the 4.75 V asked (R8); PA pin 9 has no feed (R1); the antenna ports have no ESD part (R14). **ana-04 IF chain and ADC** (`34_if_adc`, 30 rows, 12 Gap): the decimator does not reject the folded band (-3.2 dB against 17.6 dB; the noise floor is 17.0 to 21.6 dB too high at 2.0 MSPS against the 5.0 asked); the TX leakage step at each ramp start reaches +32.0 dBFS at the 40 dB placeholder isolation and needs about 72.5 dB, or a firmware discard of the first samples (I9); U45 drives the converter's inputs to 3.47 V against 3.24 V (I12); U45, U8 and U39 run above their rated temperature (T2, T7); OVDD has 0.23 V of margin (I13); the FIR's output step is 2 LSBs (I14); the range is 940 m typical and 310 m worst for the 1 ms chirp (I10). **ana-05 supply noise** (`35_supply_noise`, 31 rows, 2 Gap): the tune-line spur is -38.0 dBm at the worst case at the 40 dB placeholder isolation (-38.7 to -28.0 dBm over the 12 V trace inductance 0.10 to 0.90 nH/mm), against a -129.3 dBm reference floor (P33); keying the PA puts a tone at -54.3 dBm in the IF band and peaks of 6.14 V on U22's input and 5.81 V on the PA supply (P35); VCCAUX sits at 1.949 V against 1.89 V (P16); the gain-block supply AM and the ADC and IF-amplifier supply ripple are at the floor within their uncertainties (P42, P34); the PLL programming caveat goes to the clocks domain (brd-08; notes in `docs/history/directives/ana-06.md`). ana-13 (shared analysis kit: `tools/deckkit.py` builds decks from `analysis/NN/review.yaml`, `tools/analysis_kit.py`, `tools/new_analysis.py` scaffold, `build_report --deck-only/--no-pdf`) landed 2026-12-12.

Other goals: `layout-review` (lay-01 .. lay-03, 0/3) is superseded, its scope folded into the `layout` domain of Step 4 (brd-07); `build` (0/3, 2-RX only) is blocked (par-19 superseded; PLAN.md Step 6 rewrites it); `rx1-shelved` (rx1-07, rx1-06, rx1-04) is blocked by your decision of 2026-12-08. `sim-spurs` is gone. Finished, superseded and shelved goals and their directives are in `docs/history/`.

## Waiting on you (the user)

1. **Nothing to review.** PR #4 (`friday/analysis` into `falcon_development`) is merged and tagged
   `pre-reset-2026-12-14`. No directive waits on your review: par-20, par-21 and par-22 were accepted
   2026-12-14, and ana-06 to ana-09, ana-11 and par-19 are superseded.
2. **Purchases, 4 boards (ordered 2026-12-14)**: through JLC global sourcing (order
   COB202612150136857, estimated 2027-01-07) 17 baluns, 4 LTC2292, 3 ADL5802 (6 with the 3 held),
   4 PJ-102AH, 6 PL133-37TI-R; into the JLC library 4 HMC431LP4E and 8 MLG1005S0N6BT000 (complete);
   1 LT6232CGN#PBF on JLC pre-order, **awaiting quote**. All in `parts/inventory.csv`. **Left to buy**: 15
   CONSMA003.062 SMAs from DigiKey. The order pack (`./run parts/sourcing_routes.py`,
   `parts/out/orders/<date>/`) lists what is left; the target set and REQ-09 say 4 boards (2026-12-14).
   `origin/friday/parts` (par-22) is merged into `friday/analysis` (2026-12-14). Also open: `LT6232CGN#PBF`
   quote above, and whether to buy a spare IF op-amp (U45: 3 held + 1 on pre-order = 4 boards, no spare).
3. **Still yours**: the regulatory position for 5.60-5.90 GHz at 24.4 dBm, the antennas (gain,
   spacing, beamwidth), the range and the chirp (your link budget).
4. **Decisions the analyses of 2026-12-13 leave you** (each a finding in `docs/findings.md` with its options; none
   is applied; the full list is "Decisions open" below):
   - The TX power requirement against what the chain gives: 23.6 dBm typical, 7.0 dBm at the worst case, against
     24.4 dBm (R16).
   - The buck loop fix (the sheet's inductor values or a feed-forward capacitor; P18), and a bench step or the
     ST model for the LD39200 regulators' stability (P36).
   - Housing and airflow (P9, T1); 12 V hot-plug protection (P4, P22).
   - The isolation: about 72.5 dB at the ramp start, or a firmware discard of the first samples of each ramp (I9).
   - U45's grade, rail and cooling (T2, T7); the FIR output width (I14).
   - A filter on U7's 10 V supply, or measure first (P33); PA keying with the ramp (P35); the U23 set point
     (P16); the gain-block supply (P42); a reverse diode on the 10 V regulator (P39); MUXOUT's power-on state (P40).
   - Placeholders to set: the TX-to-RX isolation (40 dB), antenna gain and VSWR, the target, the chirp, the spur limit.

## What comes next

1. **Step 1 on branch `reset` (done 2026-12-14)**: archived old `analysis/00..35` and 54 retired/1-RX/old-analysis tests to `archive/`, moved parts decks to `parts/reports/{decisions,availability}/` (rebuilt into `reports/parts/`), tidied `parts/legacy/` and `reports/`, created `spec/` + `analysis/_shared/` + 11 empty domain folders, added architecture/git-clean/doc-path guards, applied the 4 cardkit layout fixes, and rebuilt Docker `fmcw3-tools` with `xelatex`.
2. **Step 2 on branch `reset` (done 2026-12-15)**: prototype slice `analysis/power/` (rail voltage + `P10` headroom deep dive), shared `analysis/_shared/{parts,sim,handover}`, `tools/analyze.py` + `tools/handover.py`, cardkit upgrades, and `docs/analysis-rubric.md` accepted by you and verified after independent audit.
3. **Step 3 on branch `reset` (done 2026-12-15)**: broke the `power`↔`thermal` cycle (Option A: `power.yaml` publishes non-placeholder in one pass over `ambient` + `rated_bound`), registered `bringup` (`brd-12`) & all 10 `HANDOVER_OWNERS`, landed all automated defect-prevention guards (`runner.py` settling/`uic`, `netlist.py` topology/MPN, cardkit anti-drift/`row_no_follow`, curve-aware `pypdf` datasheet check, freshness/CLI guards, findings modernization), passed blind `verifier` calibration (`4/4` recall, `0/24` false positives), settled `CLAUDE.md`, `MANUAL.md`, `README.md`, `.claude/friday.json`, `analysis/README.md`, `docs/analysis-rubric.md`, `STATUS.md`, and `PLAN.md`, and merged `reset` into `falcon_development`.
4. **Step 4, breadth (next)** (Friday goal `analysis-breadth`, 11 standalone domains in topological waves `brd-01`..`brd-10` + `brd-12` `bringup` + `brd-11` `system` convergence sweep + `brd-13` close-out; the schedule is in the goal file), then
   **Step 5, depth** on the backlog you select, ending in the design review, the firmware requirements, updated `docs/bringup-procedure.md` (`verify_on_bringup` checklist), zero un-dispositioned non-closed findings, and Schematic Change List #1. **Yours to review and decide.** The report format is the evidence cards (`tools/cardkit/`).
   Requirements still hold: the cold and hot ends of the required ambient (0 and 70 C, the -40 and 85 C goal
   reported too), with a temperature audit of every fitted part. TI's encrypted models cannot be run (PSpice for TI
   is not available to you); they are covered by datasheet equations and LTspice.
5. **Step 6**: change passes (`changes`), then **`build`**: outline resize, Update PCB and layout once on
   the 2-RX, post-layout checks, ordering BOMs, fab package.

No layout work (Update PCB, par-18) before the first change pass. The layout notes of
par-12 and par-17 (U12 moved by hand, C98 and C89 for U21, L5-L7 track ends, SW1/SW2 shift) are in
their Logs and `runs/<id>/notes.md` and are read by par-18; the 1-RX ones (U50/U51 on the bottom)
wait with `rx1-shelved`.

## Decisions open

| Decision | Board | Options | Where |
|---|---|---|---|
| ~~Requirements and capabilities~~ **Done 2026-12-08**: use, band, IF band, TX power, ambient, 12 V, growth, speed, quantity set; range, antennas and the chirp are your link budget | 2-RX | [`docs/requirements.md`](docs/requirements.md); open items listed there; spec-01 accepted | `docs/history/directives/spec-01.md` |
| ~~Whether the 1-RX stays a separate design~~ **Decided 2026-12-08: shelved** (goal `rx1-shelved`; `kicad-1rx/` frozen) | 1-RX | The sequencing fixes go to the 2-RX via ana-02 step 6 | `PLAN.md` |
| ~~Buy the FPGA now~~ **Done 2026-12-08**: U30 XC7A100T-1FTG256I bought by you (par-21's records may still say needs-replacement) | 2-RX | Bought | Purchase list |
| rf-01 decisions 2-7 and rf-02 decisions (LO with the PA off, range target, RX compression margin, trace widths) | 2-RX | Reworked in ana-03 and lay-04 | rf-01, rf-02 |
| ~~Controlled-impedance stackup~~ **Decided 2026-12-15**: JLC's standard 6-layer 1.6 mm, JLC06161H-3313 | 2-RX | - | `PLAN.md` section 7 |
| Final PLL phase-detector rate. Breadth judges the as-built 40 MHz with 20 MHz as a special case (2026-12-15) | 2-RX | 20 MHz, or another rate up to the ADF4158's 32 MHz | Step 5 |
| Housing. Breadth judges still air and a vented case, the likely one on the drone (2026-12-15) | 2-RX | Yours | `PLAN.md` section 7 |
| Test pads and RF taps | 2-RX | Before the layout pass | lay-03 |
| TX harmonic filter footprint before the TX SMA | 2-RX | Add a footprint or not | ana-03, ana-08 |
| Regulatory position: the 5.60-5.90 GHz band and 24.4 dBm extend past the 5.725-5.875 GHz allocation | 2-RX | Yours; the cited texts are `spec/regulatory.md` | spec-01 |
| Antennas (gain, spacing, beamwidth), licence (GPLv3 use) | 2-RX | Yours | `PLAN.md`, open questions |

Decided so far, for reference (full list: `docs/par-03-choices.md`):
- Parts: XC7A100T-1FTG256I, QPA9501 PA, ADL5802 mixer, APS0650M330A for L5-L7, TPS7A4901 for U21
  (divider 150k/20k), YAT-3A+ for U12, Epson TCXO with C308, LMR51420 at 1.1 MHz; KiCad 10; JLC
  assembly with the SMAs hand-soldered; SW1/SW2 on the B3U-1000P footprint.
- Power sequencing (2026-12-01): supervisors U50 (1V0) and U51 (1V8) on both boards; on the 1-RX
  the CLK divider and two BAT54C clamps to 3V0. 2026-12-08: the 1-RX is shelved and these fixes
  (F3a, F4e, the 3V0 enable order) are carried to the 2-RX through ana-02 step 6 and the first
  change pass.
- **2026-12-08, requirements and the 1-RX**: requirements set (`docs/requirements.md`); the 1-RX
  shelved; PSpice for TI is not available to you, so TI's encrypted models are covered by datasheet
  equations and LTspice.
- **2026-12-03, sourcing**: parts can be bought through JLC global sourcing, so a part is replaced
  only when neither JLC nor DigiKey has it or the design needs the change. From that: the 2-RX
  ADC is the **LTC2292IUP#PBF** again with the LP5907 at U39 (par-20; the AD9238 work stays as
  the fallback); the 1-RX baluns are the Johanson part again and its U6 the industrial grade
  (rx1-07); the 1-RX keeps the AD9237 and the LT6231 for now (a quad op-amp there would bring
  back two unused amplifiers to bias). U21 TPS7A4901 and U12 YAT-3A+ stay, with the original
  parts now usable fallbacks that need no layout change. Two more ADL5802 go on the sourcing
  order as 1-RX spares.
- **2026-12-03, plan**: analyses first on frozen schematics, then change passes; both boards
  continue; requirements first; every analysis at both ends of the required ambient, with a
  temperature audit of every fitted part; the board outline grows a little, as a once-per-board
  setup at the start of the layout pass.
- 2026-12-03, ADF4158 ("for now"): PFD 20 MHz by R = 1 with RDIV2. The fitted loop filter is
  stable at 20 MHz (about 410 kHz and 44 degrees against 690 kHz and 32 degrees at 40 MHz), so
  new values are a phase-noise and chirp-settling choice for ana-06.

## Risks and open findings

The review of 2026-12-03 (`reports/archive/temp/design_plan_review_2026-12-03.md`, untracked) lists 23
findings; spec-01 put them in `docs/findings.md` with seven more (N1-N7: 30 in all), the analyses
have added more (94 in all, 73 open, as of 2026-12-13), and each analysis answers its own. The ones
most likely to change the board:

- **PA U14 pin 9 (VCC3) has no DC feed** (checked against the 2-RX netlist; the 1-RX TX chain is
  the same); ana-03.
- **Still air at 70 C**: the power analysis (ana-01, corrected by ana-12 and audited 2026-12-12) finds 3 of 13 hot
  parts (U14, U20, U30) over their junction limit at the typical case and all 13 at the worst case; it needs a film coefficient of 22 to 53 W/m^2 K (regulators, converters, ADC), 248 (FPGA) and 670 (PA), against 10 in
  still air; the housing and airflow decision is yours (finding P9; the upstream board in open air is predicted to run hot, unmeasured).
- **Rails outside a load's recommended range**: 5 V (mixer), 3V3A (ADF4158), 1V8 (the FPGA's VCCAUX) and 3V0 (the
  gain blocks), findings P14 to P17 (ana-12 step 3); read the four rails on the first board.
- **1.0 V buck U17** runs at its minimum on-time, and the 33 uH inductors give far less ripple
  than the regulator's recommended range (62 ns worst-case on-time, 76 ns typical, against 70 ns); ana-01. Loop stability with
  the 33 uH needs a bench measurement (P18): the model gives 22 to 25 deg typical against 45, and at its worst corner the
  1.0 V and 5.6 V load steps oscillate and the 3.8 V step does not settle in 1 ms.
- **Regulator start-up** is tens of ms with the LD39200 bypass capacitors, not the 0.1-0.3 ms
  rx1-05 modelled; ana-02 redid the sequencing (done, audited 2026-12-09 and 2026-12-12/13): 1V8 takes up to
  59.2 ms against 50 ms, 18 % over, 57.3 ms over 0 to 70 C (P3), the 3V3D ramp (0.143 to 0.149 ms) is under the FPGA's
  0.2 ms at every corner (P23), the FPGA rails fall in the wrong order at a sudden 12 V loss (P25), and U51's release margin
  is +5.8 mV at the rated temperature (P26, Marginal); the clamp-current criterion for the ADC's pins is yours (P24). The
  audit also raised the ADJ pins below ground (P27), USB back-power (P28), the ADC's OVDD above VDD (P29), the RF enables
  during configuration (P30, for ana-07), the plug-in current (P31), what the ported fixes add (P32), the PLL pins above
  AVDD (P37), VP below AVDD (P38), U21's output above its input (P39), MUXOUT before VCCO (P40) and PA_EN above the PA
  supply (P41).
- **RF track impedance**: rf-02 assumed solder mask over tracks that have mask openings; its
  0.15 mm recommendation is withdrawn; lay-04.
- **Phase noise on the TX leakage** probably sets the receive noise floor, above thermal; ana-06.
- **Firmware decimation filter** has no low-pass: the folded band raises the noise floor by 17.0 to 21.6 dB at 2.0 MSPS,
  and the FIR keeps 16 of 32 bits (I14); ana-04 and the firmware requirements.
- **TX leakage at the ramp start** steps the converter to +32.0 dBFS at the 40 dB placeholder isolation and needs about
  72.5 dB or a firmware discard (I9); ana-04.
- **Supply noise on the tune line**: the 12 V buck tones give a spur of -38.0 dBm on the TX leakage at the worst case
  (placeholder isolation 40 dB; -38.7 to -28.0 dBm over the 12 V trace inductance, which must come from the layout review or a bench reading at U21's input), 91 dB above the reference floor (P33);
  ana-05.
- **TX power**: the requirement is 24.4 dBm (lowered from 25 dBm by you, 2026-12-08); the chain gives 23.6 dBm typical
  (0.8 dB short, within the table-gain uncertainty) and 7.0 dBm at the worst case, 17.4 dB short (R16, N7); the LO at the mixer is
  -3.3 dBm typical and -23.3 dBm at the worst case against its -10 dBm minimum (R6); ana-03.
- **12 V rail 10 uF capacitors** derate about 80 % at 12 V; every analysis uses derated values.
- **LTC2292 stock**: DigiKey 334 on 2026-12-03, JLC 0. Buy now; the AD9238 is the fallback.
- **Stock drift**: JLC stock moved under us twice (PAT1220, LT6232CGN). par-21 re-checks; the
  check is repeated on order day.

## Keeping this page current

- Update it when a directive changes state (accepted, blocked, landed), a decision in "Decisions
  open" is made, a goal is approved, or an order is placed. Move decided items to the "Decided so
  far" list or to `docs/par-03-choices.md` / `docs/board-changes.md`, where the detail belongs.
- Change the **As of** date with each edit. Check the directive counts against `friday status`.
