# Project status

**As of 2026-12-01.** A hand-kept overview across every goal and directive: where we are, what is
waiting on whom, and what comes next. Live directive states come from `friday status`; the change
record is `docs/board-changes.md`; part choices are `docs/par-03-choices.md`. The plan itself
(phases, gates, scope) is `PLAN.md`. This page links to those and does not repeat them.

## Where we are

Two boards come out of this work (see `docs/goals/parts.md`):

| Board | Project | What it is | Order state |
|---|---|---|---|
| **1-RX** | `kicad-1rx/` | One receive chain, AD9237 ADC, JLC-stocked parts only, 3 boards | Design analysed (rx1-02, rx1-05). Schematic changes not applied yet. The 2026-11-27 order target **has slipped** |
| **2-RX** | `kicad/` | Full upstream design, LTC2292 ADC and a few sourced parts, 3 boards | Parts chosen (par-03). Schematic changes not applied yet. Sourced parts expected late Dec / early Jan |

Progress by review-plan phase (`docs/references/pcb-review-plan.md`):

| Phase | Goal | State | Directives |
|---|---|---|---|
| 0. Repo, tools, report pipeline | `foundation` | **done** (PR #1 merged) | 9/9 |
| 1. Parts and availability | `parts` | **running** | 12/19 done (par-13 accepted 2026-12-01), par-14 being redone in the Rev A layout, rx1-05 awaiting your review, 5 approved and queued |
| 2. RF chain level plan<br>3. Impedance and 50 Ω | `rf-review` | proposed (plan not approved) | rf-01, rf-02 |
| 4. Testability, bring-up<br>5. ERC/DRC and layout checks | `layout-review` | proposed (plan not approved) | lay-01, lay-02, lay-03 |
| 6. SPICE<br>7. Spurs | `sim-spurs` | proposed (plan not approved) | sim-05, sim-01 .. sim-04 |

## Waiting on you (the user)

1. **Review and accept** (`friday accept <id>`). The rest of `parts` runs in goal order behind them:
   - **par-14**: availability check and report, revised 2026-12-01 to the Rev A layout; running
     now, then your review.
   - **rx1-05**: 1-RX power sequencing. **Choices needed:** see "Decisions open" below.
   - par-13 (final parts deck and report, Rev A) accepted 2026-12-01: `reports/13_parts_final_ppt.pdf`
     is the record of every parts decision; its follow-up slides are the open items per part.
2. **1-RX layout** after rx1-03 applies the schematic changes: footprint changes (L5-L7, U45,
   U26/U27, U21), the EN reroutes for U24/U23, the new caps and resistors, and any rx1-05 fixes you
   pick. rx1-04 blocks until you say the layout is done and saved.
3. **Purchases**: the 2-RX JLC sourcing order (LTC2292IUP#PBF, PL133-37TI-R, 5400BL15B0050001E x9,
   ADL5802ACPZ-R7 x3; LT6232CGN x3 bought 2026-11-30, due within a week) and the DigiKey CONSMA003.062 order (15 + spares;
   the 1-RX six must arrive with the 1-RX boards). Details: `docs/par-03-choices.md`, bottom.
4. **Approve the next goal plans** (`friday approve --goal <g>`) when you want them to start:
   `rf-review`, `sim-spurs`, `layout-review`.

## Decisions open

| Decision | Board | Options | Where |
|---|---|---|---|
| FPGA rail order at power-up (1V0 before 1V8) | 1-RX | F1b 4.7u delay cap (timing) / F1c 1V0 supervisor (design) / none | rx1-05, `reports/15_rx1_powerup_ppt.pdf` |
| AD9237 CLK pin over AVDD + 0.3 V in steady state | 1-RX | F3a R15 68 Ω + 680 Ω shunt / none | rx1-05 |
| AD9237 VIN clamp current at 12 V removal (fails 16/16) | 1-RX | F4a series R (costs gain and settling) / F4b Schottky clamps to 3V0 / none | rx1-05 |
| Power-off order (F2a/F2b) | 1-RX | No circuit forces it; accept as timing or not | rx1-05 |
| VCO HMC431LP4E stock: JLC had 22 on 2026-12-01, both boards need 10 (5 each) | both | Buy 5 for the 2-RX into the JLC library with the 1-RX order / watch | par-14 mockup, item 4 |
| 1-RX mixer spares (3 bought for 3 boards) | 1-RX | Add 2 to the 2-RX JLC sourcing order / accept none | par-13 item 8, par-14 |
| R19 part (10 nF 0402 DC cut) | both | Reuse CL05B103KB5NNNC (already on the board) / another 10 nF | par-12, rx1-03 |
| Controlled-impedance stackup for the 2-RX order | 2-RX | Decide after rf-02. The 1-RX orders on upstream's JLC stackup before rf-02 runs (decided 2026-11-22, goal notes) | rf-02 |
| Test pads / RF taps before the 2-RX order | 2-RX | Add (rework is the only later fix) or build as-is | PLAN.md Phase 4, lay-03 |
| TX harmonic filter footprint before the TX SMA | both | Add a footprint or not | PLAN.md Phase 7, sim-04 |
| Target band 5.60-5.90 GHz and 25 dBm extend past the ISM band | both | Regulatory, yours | `docs/board-changes.md` open findings |
| Antennas, licence (GPLv3 use) | both | — | PLAN.md, open questions |

Decided so far, for reference: XC7A100T-1FTG256I on both boards, KiCad 10, JLC assembly with the SMAs
hand-soldered, ADL5802 on both boards, APS0650M330A for L5-L7, TPS7A4901 for U21 (fallback recorded),
YAT-3A+ for U12. Full list: `docs/par-03-choices.md`.

## What comes next

Queued in `parts`, in goal order (all approved, all `Accept: user`):

1. **par-04**: write MPN / DigiKey / LCSC fields into both schematics (KiCad closed).
2. **par-12**: apply the 2-RX part changes (L5-L7, Y2, R19, U21, U12).
3. **rx1-03**: apply the 1-RX schematic changes in `kicad-1rx/`, then **your 1-RX layout**.
4. **par-05**: ordering BOMs that DigiKey and JLCPCB ingest directly.
5. **rx1-04**: 1-RX fab and JLC order package. **You place the order.**

1-RX critical path: accept rx1-05 → par-04 → par-12 → rx1-03 → your layout → par-05 → rx1-04 →
order.

2-RX after `parts`: your layout for the par-12 changes; the sourced parts arrive; the reviews
(`rf-review`, `sim-spurs`, `layout-review`) should settle before you order (PLAN.md: Phases 4
and 7 must be decided first). **Gap:** no directive builds the 2-RX fab and order package yet (the
counterpart of rx1-04). Plan one when the 2-RX layout is near done.

Suggested order of the later goals: `rf-review` first (rf-01 feeds sim-01 and the TX-power
finding), then `sim-spurs`, then `layout-review` (lay-03 bring-up also checks the 1-RX power-up
on hardware).

## Risks and open findings

- **TX power** is 0.7-1.7 dB short of 25 dBm with the QPA9501 (par-07). rf-01 checks the drive.
- **AD9237 at 12 V removal**: CLK, VIN and PDWN go over the limit in every corner. The datasheet
  gives no tolerated clamp current. rx1-05 fixes are partial (above).
- **1-RX power-up margin**: CLK and PDWN are 13 mV inside the limit, and that margin rests on an
  assumed LD39200 PG behaviour at low VIN.
- **12 V rail 10 µF caps** derate about 80 % at 12 V. sim-01/sim-02 must use the derated value.
- **FB4 (BLM18KG221)**: sim-01 must confirm no new resonance. If one appears, fall back to the
  original part.
- **Fit checks you'll meet in layout**: U21 TPS7A4901 is tight (C85 or C102 may move about 1 mm);
  U12 YAT-3A+ needs about 0.2 mm between R11 and C300.
- **Stock drift**: JLC stock moved under us twice (PAT1220, LT6232CGN). Re-run par-14's check on
  order day. rx1-04 requires `jlc_short == 0` that day.

## Keeping this page current

- Update it when a directive changes state (accepted, blocked, landed), a decision in "Decisions
  open" is made, a goal is approved, or an order is placed. Move decided items to the "Decided so
  far" line or to `docs/par-03-choices.md` / `docs/board-changes.md`, where the detail belongs.
- Change the **As of** date with each edit. Check the directive counts against `friday status`.
