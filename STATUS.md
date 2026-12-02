# Project status

**As of 2026-12-02.** A hand-kept overview across every goal and directive: where we are, what is
waiting on whom, and what comes next. Live directive states come from `friday status`; the change
record is `docs/board-changes.md`; part choices are `docs/par-03-choices.md`. The plan itself
(phases, gates, scope) is `PLAN.md`. This page links to those and does not repeat them.

## Where we are

Two boards come out of this work (see `docs/goals/parts.md`):

| Board | Project | What it is | Order state |
|---|---|---|---|
| **1-RX** | `kicad-1rx/` | One receive chain, AD9237 ADC, JLC-stocked parts only, 3 boards | Schematic changes applied (rx1-03, awaiting review); the PCB is not updated yet (your Update PCB and layout). The 2026-11-27 order target **has slipped** |
| **2-RX** | `kicad/` | Full upstream design, LTC2292 ADC and a few sourced parts, 3 boards | Schematic fielded (par-04) and changed (par-12), both awaiting review; the PCB is not updated yet (your Update PCB). Sourced parts expected late Dec / early Jan |

Progress by review-plan phase (`docs/references/pcb-review-plan.md`):

| Phase | Goal | State | Directives |
|---|---|---|---|
| 0. Repo, tools, report pipeline | `foundation` | **done** (PR #1 merged) | 9/9 |
| 1. Parts and availability | `parts` | **running** | 13/19 done (par-13, par-14 accepted 2026-12-01); rx1-05, par-04, par-12, rx1-03 awaiting review (2026-12-02); par-05, rx1-04 queued |
| 2. RF chain level plan<br>3. Impedance and 50 Ω | `rf-review` | proposed (plan not approved) | rf-01, rf-02 |
| 4. Testability, bring-up<br>5. ERC/DRC and layout checks | `layout-review` | proposed (plan not approved) | lay-01, lay-02, lay-03 |
| 6. SPICE<br>7. Spurs | `sim-spurs` | proposed (plan not approved) | sim-05, sim-01 .. sim-04 |

## Waiting on you (the user)

1. **Review and accept** (`friday accept <id>`). The rest of `parts` runs in goal order behind them:
   - **rx1-05**: 1-RX power sequencing with your fixes F1c, F1d, F3a, F4e, **awaiting review**
     (2026-12-02). `reports/15_rx1_powerup_ppt.pdf`: pick one spot per supervisor (U50, U51:
     bottom, far top spot at today's edge, or near top spot with the top edge up 1 mm; both cannot
     take the same top spot). New assumption A16 (U25 EN at 0.7-0.8 V for under 1 ms at start-up)
     is a lay-03 probe.
   - **par-04**: MPN / Manufacturer / DigiKey / LCSC / Assembly fields in both schematics,
     **awaiting review** (2026-12-02). Netlists equal apart from the new fields. **Note:** the agent
     added step 5 overnight and changed par-04's Verify to `bom.py --check --defer par-12` (the 7
     refs par-12 changes had no MPN yet; plan commit 76df4ae). Reject par-04 if you want another
     approach. On the 1-RX, 49 refs are deferred to rx1-03 the same way.
   - **par-12**: 2-RX schematic changes (L5-L7 APS0650, Y2, R19 to C308, U21 TPS7A4901 with
     R306 15k / R307 2k / C309, U12 YAT-3A+ on a new MC1630 footprint, U50 and U51 supervisors with
     R308), **awaiting review** (2026-12-02). Then **your step 9 in `kicad/`**: Update PCB from
     Schematic; move U12 0.75 mm west (otherwise RF-OUT lands on C300 pad 1) and nudge R11/C300;
     C98 2.02 mm east and C89 0.26 mm west for U21 (leads along Y, rot 180); reconnect the L5-L7
     track ends and refill; place U50/U51 (bottom spots near U23/U25, or one at the far top spot).
     New package mismatch found: SW1/SW2 B3U-1000P on the EVP-AWBA2A land pattern (keep, or new
     footprint: your choice). Details in the par-12 Log and `runs/par-12/notes.md`.
   - **rx1-03**: 1-RX schematic changes in `kicad-1rx/` (AD9237 on `adc`, receive chain 2 DNP on
     its own `rx2` sheet, the par-12 parts, U26/U27, U45, the U24/U23 EN from 3V0, and the rx1-05
     fixes U50, U51, R15 68, R997 680, D8/D9), **awaiting review** (2026-12-02). Then **your step
     7 in `kicad-1rx/`**: in the PCB Editor rename footprint R19 to C308 first, then Update PCB
     from Schematic with "Re-link footprints ... by reference designators" ticked (rx2 got fresh
     UUIDs). Fit notes and the parts to place are in `runs/rx1-03/notes.md` and the Log.
   - par-14 (availability check and report, Rev A) accepted 2026-12-01.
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
| VCO HMC431LP4E stock: JLC had 22 on 2026-12-01, both boards need 10 (5 each) | both | Buy 5 for the 2-RX into the JLC library with the 1-RX order / watch | par-14 mockup, item 4 |
| 1-RX mixer spares (3 bought for 3 boards) | 1-RX | Add 2 to the 2-RX JLC sourcing order / accept none | par-13 item 8, par-14 |
| SW1/SW2 Omron B3U-1000P sit on the Panasonic EVP-AWBA2A land pattern (0.4 mm span difference; par-12 scan) | both | Keep / footprint to the B3U pattern | par-12 Log, step 3 |
| Supervisor spots U50 (F1c) and U51 (F1d), and whether the top edge moves up 1 mm | 1-RX | Bottom / far top / near top (+1 mm) per part | rx1-05 review |
| Controlled-impedance stackup for the 2-RX order | 2-RX | Decide after rf-02. The 1-RX orders on upstream's JLC stackup before rf-02 runs (decided 2026-11-22, goal notes) | rf-02 |
| Test pads / RF taps before the 2-RX order | 2-RX | Add (rework is the only later fix) or build as-is | PLAN.md Phase 4, lay-03 |
| TX harmonic filter footprint before the TX SMA | both | Add a footprint or not | PLAN.md Phase 7, sim-04 |
| Target band 5.60-5.90 GHz and 25 dBm extend past the ISM band | both | Regulatory, yours | `docs/board-changes.md` open findings |
| Antennas, licence (GPLv3 use) | both | — | PLAN.md, open questions |

Decided so far, for reference: XC7A100T-1FTG256I on both boards, KiCad 10, JLC assembly with the SMAs
hand-soldered, ADL5802 on both boards, APS0650M330A for L5-L7, TPS7A4901 for U21 (fallback recorded),
YAT-3A+ for U12, R19 = CL05B103KB5NNNC on both boards (2026-12-01). Power sequencing (2026-12-01,
rx1-05): F1c TPS3808G09 supervisor on 1V0 and F1d TPS3808G18 supervisor on 1V8 to the U25 EN (both
boards; 2-RX via par-12), F3a CLK divider and F4e two BAT54C clamps to 3V0 (1-RX); FPGA power-off
order accepted as is; F1b, F2a/F2b, F2d, F5a, capacitor changes and a 3.3 V AVDD declined. Full
list: `docs/par-03-choices.md`.

## What comes next

Queued in `parts`, in goal order (all approved, all `Accept: user`):

1. par-04, par-12 and rx1-03: done overnight 2026-12-02, awaiting your review (above); then
   **your Update PCB and layout** on both boards.
2. **par-05**: ordering BOMs that DigiKey and JLCPCB ingest directly.
3. **rx1-04**: 1-RX fab and JLC order package. **You place the order.**

1-RX critical path: accept rx1-05, par-04, par-12, rx1-03 → your Update PCB and layout → par-05 → rx1-04 →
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
- **AD9237 at 12 V removal**: with F3a and F4e (BAT54C, model fitted to the Nexperia curves)
  rx1-05 shows no clamp current into the AD9237 except the stacked weak-diode plus strong-clamp
  corner (about 25 uA, accepted). Bring-up (lay-03) measures the real waveforms.
- **1-RX power-up**: with F1c and F1d the FPGA order holds in all 114 simulated runs, including
  the LD39200 PG-at-low-VIN case (A6); VCCO - VCCAUX at most 1.50 V. Open: A16, the U25 EN at
  0.7-0.8 V for under 1 ms (a lay-03 probe).
- **12 V rail 10 µF caps** derate about 80 % at 12 V. sim-01/sim-02 must use the derated value.
- **FB4 (BLM18KG221)**: sim-01 must confirm no new resonance. If one appears, fall back to the
  original part.
- **Fit checks you'll meet in layout** (par-12 step 5, 2-RX; the 1-RX is the same placement):
  U21 TPS7A4901 needs C98 2.02 mm east and C89 0.26 mm west (more than the 1 mm par-03 expected;
  no IC moves); U12 YAT-3A+ needs about 0.34 mm between R11 and C300 for clear courtyards; L6 is
  0.14 mm from the C77/C80 pad envelopes; Y2's Epson terminals overhang the ECS pads' inner edge
  by 0.075 mm on every pin.
- **Stock drift**: JLC stock moved under us twice (PAT1220, LT6232CGN). Re-run par-14's check on
  order day. rx1-04 requires `jlc_short == 0` that day.

## Keeping this page current

- Update it when a directive changes state (accepted, blocked, landed), a decision in "Decisions
  open" is made, a goal is approved, or an order is placed. Move decided items to the "Decided so
  far" line or to `docs/par-03-choices.md` / `docs/board-changes.md`, where the detail belongs.
- Change the **As of** date with each edit. Check the directive counts against `friday status`.
