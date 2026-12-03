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
| 2. RF chain level plan<br>3. Impedance and 50 Ω | `rf-review` | **approved** 2026-12-02, run 2026-12-03 | rf-01, rf-02 both awaiting review; reworked by ana-03 and lay-04 |
| Requirements, then one analysis per subsystem (replaces 6 and 7) | `analysis` | **proposed 2026-12-03** (plan awaiting your approval) | spec-01, ana-01 .. ana-09 |
| 4. Testability, bring-up<br>5. ERC/DRC and layout checks | `layout-review` | proposed; refreshed while `analysis` runs | lay-01, lay-02, lay-03, lay-04 to come |
| 6. SPICE<br>7. Spurs | `sim-spurs` | **replaced** by `analysis` 2026-12-03 | sim-01 .. sim-04 became ana-05, ana-01/ana-04, ana-06, ana-08; sim-05 not planned |

**Plan revised 2026-12-03** (your decisions after the design review): analyses first on the frozen
schematics, then change passes, iteratively; both boards continue; requirements first (spec-01);
the old plan's open directives are not polished. The order is in `PLAN.md`, "Order of work".

## Waiting on you (the user)

0. **Approve the `analysis` plan** (spec-01, ana-01 .. ana-09; on the branch `friday/analysis`), then
   the requirements session (spec-01, with you). The review behind it:
   `reports/temp/design_plan_review_2026-12-03.md` (untracked). Two of its findings change items
   below: rf-02's 0.15 mm recommendation and fab text are not to be used (the RF tracks have
   solder-mask openings the analysis did not read; lay-04 redoes it), and the rx1-05 regulator
   start-up times are too fast (the LD39200 bypass capacitors C96, C97, C99 were not modelled;
   ana-02 redoes it).
1. **Reviews (2026-12-03)**, `friday accept <id>` each. Agreed 2026-12-03: accept par-17, par-16
   and rf-01 (its margins are typical-case; ana-03 reworks them) and rf-02 with a note that its
   0.15 mm recommendation and fab text are withdrawn until lay-04. Details:
   - par-17 `reports/19_schematic_changes_ppt.pdf`; par-16 `reports/20_adc_2rx_apply_ppt.pdf`
     (its step commits start before the Log's base dc0c03d; the unattributed cbeee5e is the
     if_max_hz target, explained in the Log).
   - rf-01 `reports/17_rf_chain_ppt.pdf` (seven decisions: the ADF4158 PFD at 40 MHz over its
     32 MHz maximum, the LO with the PA off, the max-range target first).
   - rf-02 `reports/18_impedance_ppt.pdf` (0.17 mm tracks read 47.1 ohm on JLC06161H-3313, inside
     +-10 %; 0.15 mm for 50 ohm on redrawn layouts; six decisions).
2. **par-19 stays blocked for now** (decided 2026-12-03: option (a), accept the two known gaps, but
   no work on it until the `build` goal is planned; the canonical analyses bring their own
   runbooks). par-05, rx1-06, rx1-04 and par-18 wait with it and move to `build`.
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
4. **Purchases** (list given 2026-12-03, from the stock check of 2026-12-03 03:32; you are placing
   them): into the JLC parts library HMC431LP4E (both boards; JLC 22, DigiKey 0), AD9238BSTZ-65
   (2-RX), AD9237BCPZ-40 (1-RX); sourced or from DigiKey 5400BL15B0050001E x9 plus spares,
   ADL5802ACPZ-R7 x3 for the 2-RX (plus the 1-RX spares if wanted), PL133-37TI-R x3 plus spares,
   CONSMA003.062 x15 plus spares. Already bought: ADL5802 x3 (1-RX), YAT-3A+ x10, QPA9501 x8,
   LT6232CGN x3. Not to pre-buy, because a finding may change them: L5-L7, U17, U39. Details:
   `docs/par-03-choices.md`, bottom.
5. `layout-review` is refreshed and approved later, while `analysis` runs.

## Decisions open

| Decision | Board | Options | Where |
|---|---|---|---|
| VCO HMC431LP4E stock: JLC had 22 on 2026-12-03, DigiKey 0; both boards need 6, 10 with two spares each | both | On the 2026-12-03 purchase list; the quantity is yours | "Waiting on you", item 4 |
| Requirements and capabilities (use, range, chirp, IF band, antennas, ambient) | both | Set in the spec-01 session | `PLAN.md`, "Order of work" |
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

Revised 2026-12-03 (PLAN.md, "Order of work"):

1. **spec-01**: requirements and capabilities, in a session with you; the derived limits; the
   findings register seeded from the review.
2. **ana-01 .. ana-08**: one analysis per subsystem, both boards, on the frozen schematics (power
   tree, sequencing, RF chain, IF and ADC, supply noise, clock and PLL, FPGA I/O, spurs). They
   are reviewed independently and do not wait for you one by one.
3. **ana-09**: the design review: compliance against the requirements, the findings, the firmware
   requirements and the first change list. **Yours to review and decide.**
4. **layout-review** (refreshed, with lay-04): today's layouts, impedance, testability, bring-up.
5. **Change passes** (`changes`), then **layout once per board, checks, BOMs and fab packages**
   (`build`: rx1-06, par-18, par-05, rx1-04 and a 2-RX fab package). Neither goal is planned yet.

No layout work (Update PCB, rx1-06, par-18) before the first change pass: the layout steps listed
under "Waiting on you" item 2 wait for it.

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
