# Project status

**As of 2026-12-03.** A hand-kept overview across every goal and directive: where we are, what is
waiting on whom, and what comes next. Live directive states come from `friday status`; the change
record is `docs/board-changes.md`; part choices are `docs/par-03-choices.md`. The plan itself
(phases, gates, scope) is `PLAN.md`. This page links to those and does not repeat them.

## Where we are

Two boards come out of this work (see `docs/goals/parts.md`):

| Board | Project | What it is | Order state |
|---|---|---|---|
| **1-RX** | `kicad-1rx/` | One receive chain, AD9237 ADC, JLC-stocked parts only, 3 boards | Schematic changes applied (rx1-03, accepted 2026-12-02); the PCB is not updated yet (your Update PCB and layout). The 2026-11-27 order target **has slipped** |
| **2-RX** | `kicad/` | Full upstream design, a few sourced parts, 3 boards. ADC: AD9238BSTZ-65 option A2 (two buses), applied by par-16 (awaiting review) | Schematic fielded (par-04) and changed (par-12), both accepted 2026-12-02; par-17 and par-16 schematic changes awaiting review; the PCB is not updated yet (par-18, interactive). Sourced parts expected late Dec / early Jan |

Progress by review-plan phase (`docs/references/pcb-review-plan.md`):

| Phase | Goal | State | Directives |
|---|---|---|---|
| 0. Repo, tools, report pipeline | `foundation` | **done** (PR #1 merged) | 9/9 |
| 1. Parts and availability | `parts` | **running** | 18/25 done (par-15 accepted 2026-12-02); par-17 and par-16 awaiting review (2026-12-02); par-19 **blocked** 2026-12-03 (your scope call, below); par-05 waits behind it; rx1-06, rx1-04, par-18 queued |
| 2. RF chain level plan<br>3. Impedance and 50 Ω | `rf-review` | **approved** 2026-12-02, run 2026-12-03 | rf-01, rf-02 both awaiting review |
| 4. Testability, bring-up<br>5. ERC/DRC and layout checks | `layout-review` | proposed (plan not approved) | lay-01, lay-02, lay-03 |
| 6. SPICE<br>7. Spurs | `sim-spurs` | proposed (plan not approved) | sim-05, sim-01 .. sim-04 |

## Waiting on you (the user)

0. **Design, analysis and plan review (2026-12-03)**: `reports/temp/design_plan_review_2026-12-03.md`
   (untracked). It proposes: requirements first, the schematics frozen, one analysis per subsystem,
   one change pass, one layout; and asks whether the 1-RX board continues. Its findings change two
   items below: rf-02's 0.15 mm recommendation and fab text should not be used (the RF tracks have
   solder-mask openings the analysis did not read), and the rx1-05 regulator start-up times are too
   fast (the LD39200 bypass capacitors C96, C97, C99 were not modelled). The plan in this file and in
   `PLAN.md` is unchanged until you decide.
1. **Reviews (2026-12-03)**, `friday accept <id>` each:
   - par-17 `reports/19_schematic_changes_ppt.pdf`; par-16 `reports/20_adc_2rx_apply_ppt.pdf`
     (its step commits start before the Log's base dc0c03d; the unattributed cbeee5e is the
     if_max_hz target, explained in the Log).
   - rf-01 `reports/17_rf_chain_ppt.pdf` (seven decisions: the ADF4158 PFD at 40 MHz over its
     32 MHz maximum, the LO with the PA off, the max-range target first).
   - rf-02 `reports/18_impedance_ppt.pdf` (0.17 mm tracks read 47.1 ohm on JLC06161H-3313, inside
     +-10 %; 0.15 mm for 50 ohm on redrawn layouts; six decisions).
2. **par-19 is blocked** on a scope call: analyses 14 and 19 no longer rebuild after par-16/par-17,
   and the fix (14: crop at C308; 19: compare against the pre-par-16 state) changes analysis inputs,
   which par-19 forbids. Options: (a) accept the two known gaps and drop them from Verify,
   (b) a separate fix directive then rerun, (c) widen par-19. par-05 starts after this.
   Its runbook index also lacks 17_rf_chain and 18_impedance (a rerun picks them up).
2. **Accepted 2026-12-02**: rx1-05, par-04, par-12, rx1-03 (notes in each Log). Your layout steps
   that follow:
   - **2-RX (`kicad/`, par-12 step 9)**: Update PCB from Schematic; move U12 by hand with
     `kicad_ipc.py` together (otherwise RF-OUT lands on C300 pad 1) and nudge R11/C300; C98
     2.02 mm east and C89 0.26 mm west for U21; reconnect the L5-L7 track ends and refill; place
     U50/U51. Details in the par-12 Log and `runs/par-12/notes.md`.
   - **1-RX (`kicad-1rx/`, rx1-03 step 7)**: rename footprint R19 to C308 first, then Update PCB
     with "Re-link footprints ... by reference designators" ticked. U50/U51 on the bottom: U51 on
     L6; U50 SENSE/EN on L4 clear of the L6 12 V pour (y < 80.5), with stitching vias; R996
     pull-up from 3V0 (about 40 mm). A16 (U25 EN) is a lay-03 probe. Fit notes in
     `runs/rx1-03/notes.md`.
   - Wait for par-17 (U21 divider, SW1/SW2 footprint) before Update PCB if you want those in the
     same pass.
3. **1-RX layout** after rx1-03 applies the schematic changes: footprint changes (L5-L7, U45,
   U26/U27, U21), the EN reroutes for U24/U23, the new caps and resistors, and any rx1-05 fixes you
   pick. rx1-04 blocks until you say the layout is done and saved.
4. **Purchases**: the 2-RX JLC sourcing order (LTC2292IUP#PBF only if the ADC stays, PL133-37TI-R, 5400BL15B0050001E x9,
   ADL5802ACPZ-R7 x3; LT6232CGN x3 bought 2026-11-30, due within a week) and the DigiKey CONSMA003.062 order (15 + spares;
   the 1-RX six must arrive with the 1-RX boards). Details: `docs/par-03-choices.md`, bottom.
5. **Approve the next goal plans** (`friday approve --goal <g>`) when you want them to start:
   `sim-spurs` (a refresh is drafted for your review first in `reports/temp/sim_spurs_refresh.md`,
   untracked: current parts, the 20 MHz PFD, sim-05 last, a sim-06 consolidation into the
   canonical analysis set), `layout-review`. `rf-review` was approved
   2026-12-02.

## Decisions open

| Decision | Board | Options | Where |
|---|---|---|---|
| VCO HMC431LP4E stock: JLC had 22 on 2026-12-01, both boards need 10 (5 each) | both | Buy 5 for the 2-RX into the JLC library with the 1-RX order / watch | par-14 mockup, item 4 |
| 1-RX mixer spares (3 bought for 3 boards) | 1-RX | Add 2 to the 2-RX JLC sourcing order / accept none | par-13 item 8, par-14 |
| rf-01 decisions 2-7 and rf-02 decisions (LO with the PA off, range target, RX compression margin, trace widths) | both | See each report's decisions section | rf-01, rf-02 |
| Controlled-impedance stackup for the 2-RX order | 2-RX | rf-02 reads both boards on JLC06161H-3313 (awaiting review). The 1-RX orders on upstream's JLC stackup before rf-02 runs (decided 2026-11-22, goal notes) | rf-02 |
| Test pads / RF taps before the 2-RX order | 2-RX | Add (rework is the only later fix) or build as-is | PLAN.md Phase 4, lay-03 |
| TX harmonic filter footprint before the TX SMA | both | Add a footprint or not | PLAN.md Phase 7, sim-04 |
| Target band 5.60-5.90 GHz and 25 dBm extend past the ISM band | both | Regulatory, yours | `docs/board-changes.md` open findings |
| Antennas, licence (GPLv3 use) | both | — | PLAN.md, open questions |

Decided so far, for reference: XC7A100T-1FTG256I on both boards, KiCad 10, JLC assembly with the SMAs
hand-soldered, ADL5802 on both boards, APS0650M330A for L5-L7, TPS7A4901 for U21 (fallback recorded),
YAT-3A+ for U12, R19 = CL05B103KB5NNNC on both boards (2026-12-01). Power sequencing (2026-12-01,
rx1-05): F1c TPS3808G09 supervisor on 1V0 and F1d TPS3808G18 supervisor on 1V8 to the U25 EN (both
boards; 2-RX via par-12), F3a CLK divider and F4e two BAT54C clamps to 3V0 (1-RX); FPGA power-off
order accepted as is; F1b, F2a/F2b, F2d, F5a, capacitor changes and a 3.3 V AVDD declined.
2026-12-02: U50/U51 on the bottom (1-RX); U21 divider 150k/20k (C25755/C25765) and SW1/SW2 to the
B3U-1000P footprint on both boards (par-17); par-04 accepted with `--defer` to be removed (par-17);
2-RX AVDD stays 3.0 V with U39 RT9013-30GB(Z00) C130823 if the AD9238 is chosen.
2026-12-03 (the user, "for now"): ADF4158 PFD 20 MHz by R = 1 with RDIV2 set (rf-01 decision 1; the
datasheet maximum is 32 MHz, today's firmware runs 40 MHz). RDIV2 over R = 2 for the 50 % PFD duty
cycle (cycle slip reduction possible). Same N (280-295), phase noise (about +1.4 dB in band) and loop
gain (about half) as R = 2. Corrected 2026-12-03 (design review): the fitted loop filter stays stable
at 20 MHz and is better damped than today (crossover about 410 kHz and phase margin about 44 degrees,
against about 690 kHz and 32 degrees at 40 MHz; RSET R1 is 5.49k, so 4.36 mA at code 14), so new
values are a phase-noise and chirp-settling choice for the PLL analysis, not a stability need.
The firmware (`FREQ_PFD`, R2 register, ramp words) changes in the firmware repo. The reference
doubler is ruled out (REFIN 40 MHz above its 16 / 30 MHz limit). Full list:
`docs/par-03-choices.md`.

## What comes next

Queued in `parts`, in goal order (all approved, all `Accept: user`):

1. **par-17, par-16**: done, awaiting your review.
2. **par-19**: blocked on your scope call (above).
3. **par-05**: ordering BOMs; stops at step 4 for your DigiKey and JLC uploads.
4. **rx1-06** (proposed): 1-RX Update PCB and layout, interactive.
5. **rx1-04**: 1-RX fab and JLC order package. **You place the order.**
6. **par-18** (proposed): 2-RX Update PCB and layout (A2 around U8), interactive.

1-RX critical path: par-17 accept → rx1-06 (your Update PCB and layout) → par-05 → rx1-04 → order.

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
