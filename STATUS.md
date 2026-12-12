# Project status

**As of 2026-12-12.** A hand-kept overview across every goal and directive: where we
are, what is waiting on whom, and what comes next. Live directive states come from
`friday status`; the change record is `docs/board-changes.md`; part choices and the purchase list
are `docs/par-03-choices.md`. The plan itself (order of work, gates, scope) is `PLAN.md`. This
page links to those and does not repeat them.

**Requirements set 2026-12-08** (spec-01): [`docs/requirements.md`](docs/requirements.md) numbers
them REQ-01 to REQ-11 (band 5.60-5.90 GHz, IF band 20 kHz to 2 MHz with 3 MHz as the goal, TX power
24.4 dBm, ambient 0 to 70 C with -40 to 85 C as the goal, 12 V +/-5 %, the board grows 10-20 mm per
edge, 3 boards). What the board gives the user's own link budget is
[`docs/board-parameters.md`](docs/board-parameters.md) (provisional until ana-09); the 67 findings
are [`docs/findings.md`](docs/findings.md); the limits derived from the requirements are
`analysis/targets/limits.yaml`.

## Where we are

One board goes forward. **The 1-RX was shelved by the user on 2026-12-08**: goal `rx1-shelved`
holds rx1-07, rx1-06 and rx1-04, `kicad-1rx/` is frozen as it is, and all work goes to the 2-RX.

| Board | Project | What it is | State |
|---|---|---|---|
| **2-RX** | `kicad/` | The full upstream design, two receive chains, **LTC2292 ADC** (decided 2026-12-03; the AD9238 change of par-16 is undone by par-20 and kept as the fallback) | Schematic changes of par-04, par-12 and par-17 applied. par-20 (ADC back) awaits your review. The PCB is not updated; layout waits for the change pass |
| 1-RX | `kicad-1rx/` | Shelved 2026-12-08; frozen. Its power-sequencing fixes (F3a, F4e, the 3V0 enable order) are carried to the 2-RX through ana-02 step 6 | Schematic changes of rx1-03 and par-17 applied; nothing further planned |

The plan was revised on 2026-12-03 (design, analysis and plan review of that day, then your
decisions). The work now runs in this order (`PLAN.md`, "Order of work"):

| # | Step | Goal | State | Directives |
|---|---|---|---|---|
| 0 | Repo, tools, report pipeline | `foundation` | **done** (PR #1 merged) | 9/9 |
| 1 | Parts, sourcing and the schematic baseline | `parts` | **running**, 20/22; par-16 and par-17 accepted 2026-12-08; par-20 and par-21 await your review | par-21 takes "already bought" from your JLC library export of 2026-12-08 |
| 2 | RF level plan and impedance, first pass | `rf-review` | **done**, 2/2 | rf-01, rf-02 accepted; reworked by ana-03 (done) and lay-04 |
| 3 | Requirements, then one analysis per subsystem | `analysis` | **running**, 6/13 (spec-01, ana-01, ana-10, ana-02, ana-03, ana-13 done); approved 2026-12-03, requirements set 2026-12-08 | spec-01 accepted; ana-01 (power tree) built, then corrected after the audit of 2026-12-08 by ana-12 (thermal model, corners, rail voltages at every load, loads, what-if runs, the deck with its Methods section): cooling, 12 V protection, U17, U22 and the four rails outside a load's range are yours to decide; ana-02 (power sequencing) done 2026-12-09 and audited the same day (corners searched, 48 cases, LTspice read-back, the items first left out), done; yours to decide: C97 at 100 nF (1V8 up to 60.8 ms, 22 % over 50 ms), the three ported fixes (F3a, F4e, 3V0 enables, evaluated and not applied) and what they add (P32), the 3V3D ramp (P23), the removal order (P25), a clamp-current criterion for the converter's pins (P24: the sheet's 100 mA is a latch-up test, not a rating), the U51 release margin (P26) and the ADJ pins below ground (P27) are yours; ana-03 (RF chain, 2-RX, with worst cases; `analysis/33_rf_chain`) done after five independent review rounds: the TX power has no margin at the typical case and is 9 dB short hot with a matched splitter, 16.8 dB with every extreme at once (R16), the receive overload needs at least 52 dB of TX-to-RX isolation (R4; a lower bound, the PA's saturated power is unpublished), the splitter arm into the PLL has no termination and its impedance is unpublished, so at the worst case the PLL input is 0.1 dB under its -10 dBm minimum, within the uncertainty (R5, R10), the coupler Z1 computes to 20.9 dB, not 15, so the LO is -3.9 dBm typical and up to 11.8 dB under the mixer's minimum at the worst case (R6), the mixer outputs sit at 3.45 V against the 4.75 V asked (R8), PA pin 9 has no feed (R1), and the antenna ports have no ESD part (R14); the choices are yours (deck `reports/33_rf_chain_ppt.pdf`); ana-13 (shared analysis kit: `tools/deckkit.py` builds decks from `analysis/NN/review.yaml`, `tools/analysis_kit.py`, `tools/new_analysis.py` scaffold, `build_report --deck-only/--no-pdf`) landed 2026-12-12 and ana-04 .. ana-08 are written on it; ana-04 .. ana-09 and ana-11 approved, not started |
| 4 | Layout, impedance and testability on today's boards | `layout-review` | proposed; refreshed while `analysis` runs; 2-RX only | lay-01 .. lay-03; lay-04 to come |
| 5 | Change passes (schematic), iterative | `changes` | not planned; after ana-09; 2-RX only | — |
| 6 | Layout once per board on the resized outline, checks, BOMs, fab packages | `build` | proposed as a holder; rewritten after the first change pass; 2-RX only | par-18, par-05, par-19 |
| — | The shelved 1-RX | `rx1-shelved` | blocked by your decision of 2026-12-08 | rx1-07, rx1-06, rx1-04 |

`sim-spurs` is gone: `analysis` replaces it.

## Waiting on you (the user)

1. **Reviews**, `friday accept <id>` each:
   - par-20: the 2-RX ADC back to the LTC2292IUP#PBF in `kicad/` (schematic changes).
   - par-21: the sourcing report by route for the 2-RX (in JLC stock, buy now, purchase list).
2. **Purchases** (list of 2026-12-03 in `docs/par-03-choices.md`, bottom; stock from the check of
   2026-12-03 03:32). Buy now: HMC431LP4E (JLC is the only source), and through JLC global
   sourcing the LTC2292IUP#PBF, the Johanson baluns, the ADL5802 for the 2-RX and the
   PL133-37TI-R; the SMAs from DigiKey. par-21 reads what is already bought from your JLC library
   export of 2026-12-08, so `parts/inventory.csv` no longer waits on you.
3. **Still yours**: the regulatory position for 5.60-5.90 GHz at 24.4 dBm, the antennas (gain,
   spacing, beamwidth), the range and the chirp (your link budget).

## What comes next

1. **par-20, par-21** (awaiting your review; schematic baseline, then the stock check, routes, purchase list and
   parts reports). The schematics are frozen after that until a change pass.
2. **ana-04** (IF chain and ADC), **ana-05** (supply noise), **ana-06** (clock and PLL), **ana-07** (FPGA I/O)
   and **ana-08** (spurs), in that order from 2026-12-12 in the main checkout; then **ana-11** (archive the
   superseded analyses), which stops for your acceptance. One analysis per subsystem, 2-RX only, at the cold and hot ends of the
   required ambient (0 and 70 C, the -40 and 85 C goal reported too), with a temperature audit of
   every fitted part in ana-01. ana-02 step 6 sizes the carried-over sequencing fixes (F3a, F4e,
   the 3V0 enable order) against the LTC2292's pin limits. Reviewed independently; they do not
   wait for you one by one. TI's encrypted models cannot be run (PSpice for TI is not available
   to you); they are covered by datasheet equations and LTspice.
3. **ana-09** (after ana-11; stops for your acceptance): the design review: compliance against the requirements, the findings, the firmware
   requirements and the first change list. **Yours to review and decide.**
4. **layout-review** (refreshed, with lay-04 and a room study for the resize).
5. **Change passes** (`changes`), then **`build`**: outline resize, Update PCB and layout once on
   the 2-RX, post-layout checks, ordering BOMs, fab package.

No layout work (Update PCB, par-18) before the first change pass. The layout notes of
par-12 and par-17 (U12 moved by hand, C98 and C89 for U21, L5-L7 track ends, SW1/SW2 shift) are in
their Logs and `runs/<id>/notes.md` and are read by par-18; the 1-RX ones (U50/U51 on the bottom)
wait with `rx1-shelved`.

## Decisions open

| Decision | Board | Options | Where |
|---|---|---|---|
| ~~Requirements and capabilities~~ **Done 2026-12-08**: use, band, IF band, TX power, ambient, 12 V, growth, speed, quantity set; range, antennas and the chirp are your link budget | 2-RX | [`docs/requirements.md`](docs/requirements.md); open items listed there; spec-01 accepted | `docs/directives/spec-01.md` |
| ~~Whether the 1-RX stays a separate design~~ **Decided 2026-12-08: shelved** (goal `rx1-shelved`; `kicad-1rx/` frozen) | 1-RX | The sequencing fixes go to the 2-RX via ana-02 step 6 | `PLAN.md` |
| ~~Buy the FPGA now~~ **Done 2026-12-08**: U30 XC7A100T-1FTG256I bought by you (par-21's records may still say needs-replacement) | 2-RX | Bought | Purchase list |
| rf-01 decisions 2-7 and rf-02 decisions (LO with the PA off, range target, RX compression margin, trace widths) | 2-RX | Reworked in ana-03 and lay-04 | rf-01, rf-02 |
| Controlled-impedance stackup | 2-RX | After lay-04 | `layout-review` |
| Test pads and RF taps | 2-RX | Before the layout pass | lay-03 |
| TX harmonic filter footprint before the TX SMA | 2-RX | Add a footprint or not | ana-03, ana-08 |
| Regulatory position: the 5.60-5.90 GHz band and 24.4 dBm extend past the 5.725-5.875 GHz allocation | 2-RX | Yours; the cited texts are `analysis/30_requirements/regulatory.md` | spec-01 |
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

The review of 2026-12-03 (`reports/temp/design_plan_review_2026-12-03.md`, untracked) lists 23
findings; spec-01 put them in `docs/findings.md` with seven more (N1-N7: 30 in all), the analyses
have added more (59 in all, 50 open, as of 2026-12-09), and each analysis answers its own. The ones
most likely to change the board:

- **PA U14 pin 9 (VCC3) has no DC feed** (checked against the 2-RX netlist; the 1-RX TX chain is
  the same); ana-03.
- **Still air at 70 C**: the power analysis (ana-01, corrected by ana-12) finds every hot part over its junction
  limit; it needs a film coefficient of 22 to 53 W/m^2 K (regulators, converters, ADC), 248 (FPGA) and 670 (PA), against 10 in
  still air; the housing and airflow decision is yours (finding P9; the upstream board in open air is predicted to run hot, unmeasured).
- **Rails outside a load's recommended range**: 5 V (mixer), 3V3A (ADF4158), 1V8 (the FPGA's VCCAUX) and 3V0 (the
  gain blocks), findings P14 to P17 (ana-12 step 3); read the four rails on the first board.
- **1.0 V buck U17** runs at its minimum on-time, and the 33 uH inductors give far less ripple
  than the regulator's recommended range; ana-01. Loop stability with the 33 uH needs a bench measurement (P18).
- **Regulator start-up** is tens of ms with the LD39200 bypass capacitors, not the 0.1-0.3 ms
  rx1-05 modelled; ana-02 redid the sequencing (done and audited 2026-12-09): 1V8 takes up to
  60.8 ms against 50 ms (P3), the 3V3D ramp (0.143 to 0.149 ms) is under the FPGA's 0.2 ms at every
  corner (P23), the FPGA rails fall in the wrong order at a sudden 12 V loss (P25), and on a unit
  at the local-worst corner U51 may never release 3V3D (P26, -3.5 mV); the clamp-current criterion
  for the ADC's pins is yours (P24). The audit also raised the ADJ pins below ground (P27), USB
  back-power (P28), the ADC's OVDD above VDD (P29), the RF enables during configuration (P30, for
  ana-07), the plug-in current (P31) and what the ported fixes add (P32).
- **RF track impedance**: rf-02 assumed solder mask over tracks that have mask openings; its
  0.15 mm recommendation is withdrawn; lay-04.
- **Phase noise on the TX leakage** probably sets the receive noise floor, above thermal; ana-06.
- **Firmware decimation filter** has no low-pass (7-10 dB of noise floor); ana-04 and the
  firmware requirements.
- **TX power**: the requirement is 24.4 dBm (lowered from 25 dBm by you, 2026-12-08); the typical chain gives
  24.4 dBm, no margin, and the QPA9501 vendor file gives less (finding N7); ana-03.
- **12 V rail 10 uF capacitors** derate about 80 % at 12 V; every analysis uses derated values.
- **LTC2292 stock**: DigiKey 334 on 2026-12-03, JLC 0. Buy now; the AD9238 is the fallback.
- **Stock drift**: JLC stock moved under us twice (PAT1220, LT6232CGN). par-21 re-checks; the
  check is repeated on order day.

## Keeping this page current

- Update it when a directive changes state (accepted, blocked, landed), a decision in "Decisions
  open" is made, a goal is approved, or an order is placed. Move decided items to the "Decided so
  far" list or to `docs/par-03-choices.md` / `docs/board-changes.md`, where the detail belongs.
- Change the **As of** date with each edit. Check the directive counts against `friday status`.
