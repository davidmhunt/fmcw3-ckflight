# Project status

**As of 2026-12-03 (evening).** A hand-kept overview across every goal and directive: where we
are, what is waiting on whom, and what comes next. Live directive states come from
`friday status`; the change record is `docs/board-changes.md`; part choices and the purchase list
are `docs/par-03-choices.md`. The plan itself (order of work, gates, scope) is `PLAN.md`. This
page links to those and does not repeat them.

## Where we are

Two boards come out of this work, each its own KiCad project, 3 boards each:

| Board | Project | What it is | State |
|---|---|---|---|
| **2-RX** | `kicad/` | The full upstream design, two receive chains, **LTC2292 ADC** (decided 2026-12-03; the AD9238 change of par-16 is undone by par-20 and kept as the fallback) | Schematic changes of par-04, par-12 and par-17 applied. par-20 (ADC back) proposed. The PCB is not updated; layout waits for the change pass |
| **1-RX** | `kicad-1rx/` | One receive chain, AD9237 ADC, LT6231 op-amp; baluns and clock buffer as on the 2-RX (rx1-07) | Schematic changes of rx1-03 and par-17 applied. rx1-07 proposed. The PCB is not updated; layout waits for the change pass |

The plan was revised on 2026-12-03 (design, analysis and plan review of that day, then your
decisions). The work now runs in this order (`PLAN.md`, "Order of work"):

| # | Step | Goal | State | Directives |
|---|---|---|---|---|
| 0 | Repo, tools, report pipeline | `foundation` | **done** (PR #1 merged) | 9/9 |
| 1 | Parts, sourcing and the schematic baseline | `parts` | **running** | 18 done; par-17 and par-16 awaiting review; **par-20, rx1-07, par-21 proposed** (your approval) |
| 2 | RF level plan and impedance, first pass | `rf-review` | run 2026-12-03 | rf-01, rf-02 awaiting review; reworked by ana-03 and lay-04 |
| 3 | Requirements, then one analysis per subsystem | `analysis` | **approved 2026-12-03** | spec-01, ana-01 .. ana-09; none started |
| 4 | Layout, impedance and testability on today's boards | `layout-review` | proposed; refreshed while `analysis` runs | lay-01 .. lay-03; lay-04 to come |
| 5 | Change passes (schematic), iterative | `changes` | not planned; after ana-09 | — |
| 6 | Layout once per board on the resized outline, checks, BOMs, fab packages | `build` | proposed as a holder; rewritten after the first change pass | rx1-06, par-18, par-05, rx1-04, par-19 |

`sim-spurs` is gone: `analysis` replaces it.

## Waiting on you (the user)

1. **Approve three new `parts` directives** (they carry out your decisions of 2026-12-03):
   par-20 (2-RX ADC back to the LTC2292), rx1-07 (1-RX baluns back to the Johanson part, U6 to
   the industrial grade), par-21 (sourcing report by route, with the purchase list).
2. **Publish the `analysis` plan**: `friday approve --goal analysis` (your command; it lets the
   listed commands run without a prompt).
3. **Reviews**, `friday accept <id>` each (agreed 2026-12-03):
   - par-17: `reports/19_schematic_changes_ppt.pdf`.
   - par-16, as done, with a note that par-20 undoes it and it stays as the fallback:
     `reports/20_adc_2rx_apply_ppt.pdf`. (Accepting rather than rejecting keeps the later `parts`
     directives startable.)
   - rf-01, with a note that its margins are typical-case and ana-03 reworks them:
     `reports/17_rf_chain_ppt.pdf`.
   - rf-02, with a note that its 0.15 mm recommendation and fab text are withdrawn until lay-04:
     `reports/18_impedance_ppt.pdf`.
4. **Purchases** (list of 2026-12-03 in `docs/par-03-choices.md`, bottom; stock from the check of
   2026-12-03 03:32). Buy now: HMC431LP4E (JLC is the only source), and through JLC global
   sourcing the LTC2292IUP#PBF, the Johanson baluns, the ADL5802 for the 2-RX and the
   PL133-37TI-R; the SMAs from DigiKey. Tell me what has been bought since 2026-11-30 so
   `parts/inventory.csv` is right before par-21 runs.
5. **Close KiCad** (both projects) before par-20 and rx1-07 run: they change schematic files.
6. **The requirements session** (spec-01), after a capability brief I prepare.

## What comes next

1. **par-20, rx1-07** (schematic baseline), then **par-21** (stock check, routes, purchase list,
   parts reports). The schematics are frozen after that until a change pass.
2. **spec-01**: requirements and capabilities, in a session with you (use, range, chirp, IF band,
   antennas, ambient range, mechanical envelope, whether the 1-RX stays a separate design); the
   derived limits; the findings register seeded from the review.
3. **ana-01 .. ana-08**: one analysis per subsystem, both boards, at the cold and hot ends of the
   required ambient, with a temperature audit of every fitted part in ana-01. Reviewed
   independently; they do not wait for you one by one.
4. **ana-09**: the design review: compliance against the requirements, the findings, the firmware
   requirements and the first change list. **Yours to review and decide.**
5. **layout-review** (refreshed, with lay-04 and a room study for the resize).
6. **Change passes** (`changes`), then **`build`**: outline resize, Update PCB and layout once per
   board, post-layout checks, ordering BOMs, fab packages.

No layout work (Update PCB, rx1-06, par-18) before the first change pass. The layout notes of
par-12, rx1-03 and par-17 (U12 moved by hand, C98 and C89 for U21, L5-L7 track ends, U50/U51 on
the bottom of the 1-RX, SW1/SW2 shift) are in their Logs and `runs/<id>/notes.md` and are read
by rx1-06 and par-18.

## Decisions open

| Decision | Board | Options | Where |
|---|---|---|---|
| Requirements and capabilities (use, range, chirp, IF band, antennas, ambient range, mechanical envelope) | both | Set in the spec-01 session | `docs/directives/spec-01.md` |
| Whether the 1-RX stays a separate design (AD9237, LT6231), now that sourced parts can be ordered | 1-RX | Keep / converge on the 2-RX parts / one board only | spec-01 session |
| Buy the FPGA now (XC7A100T-1FTG256I: JLC 59, DigiKey 0; 6 needed) | both | Now / at the assembly order | Purchase list |
| rf-01 decisions 2-7 and rf-02 decisions (LO with the PA off, range target, RX compression margin, trace widths) | both | Reworked in ana-03 and lay-04 | rf-01, rf-02 |
| Controlled-impedance stackup | both | After lay-04 | `layout-review` |
| Test pads and RF taps | both | Before the layout pass | lay-03 |
| TX harmonic filter footprint before the TX SMA | both | Add a footprint or not | ana-03, ana-08 |
| Target band 5.60-5.90 GHz and 25 dBm extend past the ISM band | both | Regulatory, yours | spec-01 |
| Antennas, licence (GPLv3 use) | both | — | `PLAN.md`, open questions |

Decided so far, for reference (full list: `docs/par-03-choices.md`):
- Parts: XC7A100T-1FTG256I, QPA9501 PA, ADL5802 mixer, APS0650M330A for L5-L7, TPS7A4901 for U21
  (divider 150k/20k), YAT-3A+ for U12, Epson TCXO with C308, LMR51420 at 1.1 MHz; KiCad 10; JLC
  assembly with the SMAs hand-soldered; SW1/SW2 on the B3U-1000P footprint.
- Power sequencing (2026-12-01): supervisors U50 (1V0) and U51 (1V8) on both boards; on the 1-RX
  the CLK divider and two BAT54C clamps to 3V0.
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
findings; spec-01 puts them in `docs/findings.md`, and each analysis answers its own. The ones
most likely to change the board:

- **PA U14 pin 9 (VCC3) has no DC feed** (checked against the 2-RX netlist; the 1-RX TX chain is
  the same); ana-03.
- **1.0 V buck U17** runs at its minimum on-time, and the 33 uH inductors give far less ripple
  than the regulator's recommended range; ana-01.
- **Regulator start-up** is tens of ms with the LD39200 bypass capacitors, not the 0.1-0.3 ms
  rx1-05 modelled; ana-02 redoes the sequencing.
- **RF track impedance**: rf-02 assumed solder mask over tracks that have mask openings; its
  0.15 mm recommendation is withdrawn; lay-04.
- **Phase noise on the TX leakage** probably sets the receive noise floor, above thermal; ana-06.
- **Firmware decimation filter** has no low-pass (7-10 dB of noise floor); ana-04 and the
  firmware requirements.
- **TX power** is 0.7-1.7 dB short of 25 dBm with the QPA9501 (par-07); ana-03.
- **12 V rail 10 uF capacitors** derate about 80 % at 12 V; every analysis uses derated values.
- **LTC2292 stock**: DigiKey 334 on 2026-12-03, JLC 0. Buy now; the AD9238 is the fallback.
- **Stock drift**: JLC stock moved under us twice (PAT1220, LT6232CGN). par-21 re-checks; the
  check is repeated on order day.

## Keeping this page current

- Update it when a directive changes state (accepted, blocked, landed), a decision in "Decisions
  open" is made, a goal is approved, or an order is placed. Move decided items to the "Decided so
  far" list or to `docs/par-03-choices.md` / `docs/board-changes.md`, where the detail belongs.
- Change the **As of** date with each edit. Check the directive counts against `friday status`.
