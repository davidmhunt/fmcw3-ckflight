# fmcw3-ckflight plan

**As of 2026-12-13** (reset of the analysis approach recorded; the phases below date from 2026-12-08, the `analysis` rows and the findings count from 2026-12-13). The current plan of record. It replaces `docs/references/pcb-review-plan.md`
(the original 7-phase plan of 2026-11-18). That file stays unchanged as the historical starting
point. This page records what the plan is now, after the decisions made since then.

- **PLAN.md** (this page): what we're doing and why, phase by phase, and the gates before each order.
- **STATUS.md**: where we are today, what's waiting on whom, what's next.
- **`docs/goals/`, `docs/directives/`**: the executable detail (friday).
- **`docs/board-changes.md`**: every board change and its evidence. **`docs/par-03-choices.md`**:
  the part choices.

**Revised 2026-12-03** after the design, analysis and plan review
(`reports/temp/design_plan_review_2026-12-03.md`, untracked). The user's decisions that day:

1. **Analyses first**, on the schematics as they stand after par-16 and par-17 (frozen), then
   change passes, iteratively.
2. **Both boards continue.** Every analysis covers both; going on with only one stays possible.
3. **Requirements first**: the first step is an agreed, final set of requirements and
   capabilities (spec-01).
4. **No polishing of the old plan's open directives.** The pending reviews follow the review's
   recommendations, and unfinished work is folded into the new goals.
5. **Sourcing rule**: parts can be bought through JLC global sourcing, so a part is replaced only
   when neither JLC nor DigiKey has it in stock or the design needs the change. From that, the
   2-RX ADC goes back to the LTC2292 (par-20; the AD9238 work is the fallback) and the 1-RX
   baluns and clock buffer become the 2-RX parts (rx1-07). The schematic baseline for the
   analyses is the state after par-17, par-20 and rx1-07.
6. **Temperature**: every analysis is judged at the cold and hot ends of the required ambient,
   and ana-01 audits the rated range of every fitted part.
7. **Board outline**: the board grows a little for room, as a once-per-board setup at the start
   of the layout pass (`build`).
8. **Goals regrouped**: `parts` ends at the schematic baseline and the sourcing report (par-21);
   its layout, ordering-BOM and fab-package directives and par-19 moved to `build`.

**Revised 2026-12-08** (the requirements session of spec-01 and the user's decisions that day):

1. **Requirements set**: `docs/requirements.md` numbers them REQ-01 to REQ-11; the board
   parameter sheet `docs/board-parameters.md` is what the board gives the user's own link budget
   (provisional until ana-09); the findings register is `docs/findings.md` (94 findings, 2026-12-13); the
   derived limits are `analysis/targets/limits.yaml`. Band 5.60-5.90 GHz, IF band 20 kHz to
   2 MHz (3 MHz goal), TX power 24.4 dBm, ambient 0 to 70 C (-40 to 85 C goal), 12 V +/-5 %,
   board growth 10-20 mm per edge, 3 boards. Range, antennas and the chirp stay the user's.
2. **The 1-RX is shelved** (the user): goal `rx1-shelved` holds rx1-07, rx1-06 and rx1-04;
   `kicad-1rx/` is frozen as it is; the analyses, `layout-review`, `changes` and `build` cover the
   2-RX only. This replaces decision 2 of 2026-12-03 ("both boards continue"). The 1-RX
   power-sequencing fixes (F3a, F4e, the 3V0 enable order) are carried to the 2-RX through ana-02
   step 6 and the first change pass.
3. **PSpice for TI is not available** (the user was not approved): TI's encrypted models are
   covered by datasheet equations and LTspice.

"Order of work" below is the revised order. The phase sections further down are kept as the record
of each phase's to-do list; each says where its open items went.

## Summary

Review and rebuild the upstream FMCW3 board (`ckflight/FMCW3-Kicad`, tested on hardware with the
XC7A100T) for our use. The open work is parts bookkeeping, a careful RF review and a few targeted
changes. It is not a redesign.

The plan changed on 2026-11-22 from one board to **two boards**, each its own KiCad project:

| Board | Project | Purpose | Parts rule | Qty | Order gate |
|---|---|---|---|---|---|
| 1-RX | `kicad-1rx/` | **Shelved 2026-12-08, frozen.** One receive chain, AD9237BCPZ-40 ADC, LT6231 op-amp, RX chain 2 not fitted | n/a | 3 were planned | None; goal `rx1-shelved` (rx1-07, rx1-06, rx1-04) is blocked by the user's decision |
| **2-RX** | `kicad/` | The full design: two receive chains, LTC2292IUP#PBF ADC (par-20; the AD9238 of par-16 is the fallback) | The sourcing rule below | 3 | The analyses and layout review decided, the change pass applied, one layout, post-layout checks, a 2-RX fab package, sourced parts in hand |

Both boards use KiCad 10, JLC fabrication and assembly, and SMAs hand-soldered by the user.

**Sourcing rule** (the user, 2026-12-03): parts are bought from JLC stock or, where JLC is short,
through JLC global sourcing from DigiKey stock, ordered early so they are on hand for assembly. A
part is replaced only when neither has it or the design needs the change. par-21 reports every
line by route and keeps the purchase list.

## Reset of the analysis approach (decided 2026-12-13; to be planned)

The report format was reworked into evidence cards (`tools/cardkit/`, `docs/cardkit.md`: one `cards.yaml` per
analysis gives the audit page, the deck and the report, with every number read from recorded data). Analyses 32 and 31
were moved to it on 2026-12-13. Each move's independent check found errors in the analysis underneath (limits, corner
labels, numbers from another board or case set, a model's range limit recorded as a result), not only in the pages. The
user therefore resets the approach. This section is the record of that decision; the goals and directives are not
written yet, and the phases below and `docs/directives/ana-06..08` describe the plan before the reset.

Order from here:

1. **Repo clean-up, done with the user.** Remove or archive stale and one-off reports and analyses and set up the
   organisation the finished work will have. The agent proposes a list (each analysis folder, report, doc and tool:
   keep, archive or remove, and what still reads it); the user decides. Some superseded folders (11, 12) are still
   inputs to current analyses, so those dependencies are untangled first.
2. **Prototype.** One vertical slice of one subsystem, from survey through one deep dive to rendered cards, accepted by
   the user before anything fans out. It fixes the schema, the organisation and the review rubric. The 32 cards the user
   saw on 2026-12-13 are the starting point.
3. **Breadth** (its own goal). Directives that survey every analysis subject and give a complete, organised picture:
   every part, rail, net and interface evaluated at survey depth, with the items needing more work flagged and not
   pursued.
4. **Depth** (its own goal). Probes the areas the breadth goal flagged.

Points agreed for the planning (2026-12-13):

- The breadth result gets an independent check before the depth goal starts, since depth work is chosen from it.
- A breadth row is shallow but auditable: its limit with datasheet and page, the case its worst value comes from, and
  the model's validity range (a value at the model's edge is shown as "at least", never as the result).
- Engineering data (`coverage.yaml`, `sim/*.json`, circuits, tests) and presentation (`cards.yaml`) stay separate; a
  format change is made once in the generator.

Reorganisation asked for by the user (2026-12-13), to be designed in the clean-up and proved by the prototype:

- **Analyses stand alone.** Today analyses read each other's data files (32 reads 11, 12 and 31; 33 and 35 read 31;
  35 reads 33), so one change forces checks across several folders and an agent has to understand them all. Target:
  each analysis reads only a small shared layer (requirements and limits, the netlist, datasheet constants, and a
  short published set of hand-over values with an owner), never another analysis's working files.
- **One agent per analysis.** An analysis must be small and self-described enough that a single mid-tier agent can
  survey or correct it quickly, in parallel with the others, from its own folder and the shared layer.
- **Fast checks.** Each analysis has one check that runs in about a minute; a one-line fix should cost about one line.
- **Full picture before depth.** Work that turns into a deep investigation during prototype or breadth is written
  down as a flagged item and left for the depth goal; it is not pursued on the spot.

State at the reset: 32 has a checked `cards.yaml` (the style the user accepted). 31 has a first `cards.yaml` whose
independent check found 13 open points (listed in `reports/temp/format_trial/PROGRESS.md`); the user stopped that rework
and will use 31 as the prototype. Both keep their old report sources (`deck.yaml`, `writeup.md`, `figures.py`); 33, 34 and 35 are on the old flow; ana-06, ana-07 and ana-08 stay paused and
will be re-planned under the breadth and depth goals. The working record of the format rework is
`reports/temp/format_trial/PROGRESS.md` (untracked).

## Order of work

```
foundation ─► parts ─► rf-review ─► analysis ─► layout-review ─► changes ─► build
  (done)   (sourcing,   (run,       (spec-01,    (today's        (schematic  (outline resize, layout
            schematic   in review)   ana-01..09)  boards)         passes,     once per board, checks,
            baseline)                                             iterative)  BOMs, fab packages, orders)
```

Why the order changed: the parts phase turned into redesign (ADC on both boards, sequencing,
clamps, regulators), and each change built its own partial model ahead of the analyses planned for
later. Layout was scheduled before the analyses that will change it, and most of the target set
was still assumed, so no analysis had a real limit to test against.

| Step | Goal | Directives | State |
|---|---|---|---|
| Repo, tools, report pipeline | `foundation` | fnd-01 .. fnd-09 | done |
| Parts, sourcing and the schematic baseline | `parts` | par-01 .. par-17, rx1-01 .. rx1-05, then par-20, par-21 | running. par-16 and par-17 accepted 2026-12-08; par-20 (2-RX ADC back to the LTC2292) and par-21 (sourcing report and purchase list) dispatched 2026-12-08. Schematics frozen after that until a change pass. rx1-07 moved to `rx1-shelved` |
| RF level plan and impedance, first pass | `rf-review` | rf-01, rf-02 | run 2026-12-03; reworked by ana-03 and lay-04 |
| **Requirements, then one analysis per subsystem** | `analysis` (replaces `sim-spurs`) | spec-01, ana-01 .. ana-09 | approved 2026-12-03; spec-01 done 2026-12-08; ana-01 to ana-05 done and audited 2026-12-12/13 (survey first, then deep dives); ana-06 to ana-08 paused by the user 2026-12-13 until the report format is reworked so every evaluation can be audited; ana-09 and ana-11 awaiting the user's review; 2-RX only |
| Layout, impedance and testability on today's board | `layout-review` | lay-01 .. lay-03, lay-04 (impedance rework), a room study for the resize | proposed; refreshed while `analysis` runs; 2-RX only |
| Change passes (schematic), iterative | `changes` | — | planned after each design review (ana-09 is the first); 2-RX only |
| Outline resize and layout, post-layout checks, BOM, fab package | `build` | par-18, par-05, par-19, and a 2-RX fab package to add | proposed as a holder for the directives moved out of `parts`; rewritten after the first change pass; 2-RX only |
| The shelved 1-RX | `rx1-shelved` | rx1-07, rx1-06, rx1-04 | blocked 2026-12-08 by the user |
| Firmware | firmware repo | — | out of this repo; `docs/firmware-requirements.md` (ana-09) is the hand-off |

The `analysis` goal, in run order:

| Directive | Subsystem | Absorbs | Folder |
|---|---|---|---|
| spec-01 | Requirements and capabilities agreed with the user; derived limits; findings register | the target set | `analysis/30_requirements` |
| ana-01 | Power tree: loads, bucks, regulators, thermal, 12 V input | par-11, power and thermal of par-15/par-16, the buck half of sim-02 | `analysis/31_power` |
| ana-02 | Power sequencing, up and down | rx1-05, the par-16 power-up check | `analysis/32_sequencing` |
| ana-03 | RF chain: TX, LO, receive to the mixer output | rf-01 | `analysis/33_rf_chain` |
| ana-04 | IF chain and ADC, to the decimated output | the IF half of sim-02, rx1-02, the par-15 input model | `analysis/34_if_adc` |
| ana-05 | Supply noise to the VCO, PLL, mixer, IF amplifier, ADC and clock | sim-01, the par-16 supply-rejection check | `analysis/35_supply_noise` |
| ana-06 | Clock and PLL | sim-03, the rx1-05 clock checks | `analysis/36_clock_pll` |
| ana-07 | FPGA I/O and digital interfaces | new; parts of par-16 | `analysis/37_digital_io` |
| ana-08 | Frequency plan and spur budget | sim-04 | `analysis/38_spurs` |
| ana-09 | Coverage check, firmware requirements, design review and the first change list | the "sim-06" consolidation draft | `analysis/39_design_review` |

Rules of the goal: schematics frozen; both boards from their own netlists; limits from
`analysis/targets/limits.yaml` before results; every check judged at worst case with capacitors
derated, at the cold and hot ends of the required ambient and at each part's local temperature
(ana-01 audits the rated range of every fitted part); one model per subsystem; tests against an independent calculation; every finding in
`docs/findings.md`. PSpice for TI (was sim-05) is not planned; it comes back only if the installer
arrives and a result needs it.

## Analysis set (decided 2026-12-02)

Analyses converge on one canonical, reproducible set, one per subsystem: power (rails, LDOs,
sequencing), clock and PLL, RF chain, IF and ADC, FPGA I/O, layout and impedance, spurs. Each
rebuilds from the current schematics and target set for both boards and has a runbook
(`analysis/NN_name/README.md`, par-19). The later-phase directives build these directly and reuse
the parts-phase models (par-11 rail loads, rx1-05 power-up, par-15/par-16 ADC input, thermal and
supply rejection, par-07 PA) rather than re-implementing them. Every `docs/board-changes.md` row
points to the analysis that verifies it on the current design; the original decision reports move
to `reports/archive/` as the record of why. ana-09 closes the `analysis` goal with the coverage
check (revised 2026-12-03; it was a consolidation directive at the end of sim-spurs), and a
rebuild-everything and coverage check runs before each order. Reports are review-ready (13/14
style). The default target set carries `if_max_hz` = 2 MHz (the user, conservative).

## Phase 0: Foundation (done)

Repo restructured into `kicad/`, Docker and native `./run` wrapper, report and deck pipeline with
target sets, simulation tools chosen (LTspice under Wine, PSpice for TI pending), KiCad IPC client,
`MANUAL.md`. Goal `foundation`, PR #1 merged.

## Phase 1: Parts and availability (goal `parts`, running)

Goal: every placed part has an orderable MPN stored in the schematic, known DigiKey and JLC status
for 3 boards, and a fetchable datasheet, on both boards.

**Decided** (detail in `docs/par-03-choices.md` and `docs/board-changes.md`):
- [x] FPGA U30: XC7A100T-1FTG256I (JLC C1521781), both boards.
- [x] ADC U8: 2-RX LTC2292IUP#PBF (I grade, sourced; decided 2026-11-23, changed to the AD9238 on
      2026-12-02, back to the LTC2292 on 2026-12-03 with the AD9238 as the fallback); 1-RX
      AD9237BCPZ-40 with new straps, VCMB bias, reference decoupling and a PDWN series resistor
      (rx1-02).
- [x] PA U14: TQP5525 is discontinued, replaced by QPA9501TR13 (pin-compatible, 8 bought).
- [x] Mixer U29: ADL5802 on both boards (ADL5801 declined).
- [x] Buck inductors L5-L7: APS0650M330A, load check passed on every rail (par-11).
- [x] Bucks U17-U19: LMR51420YFDDCR, 1.1 MHz fixed frequency (FPWM).
- [x] TCXO Y2: Epson TG2520SMN 40 MHz clipped sine; R19 becomes a 10 nF DC-cut cap.
- [x] U21 10 V LDO: TPS7A4901DGNR (fallback recorded if it doesn't fit).
- [x] U12 3 dB pad: YAT-3A+ (both boards); U3: PAT1220-C-6DB-T5.
- [x] Baluns: Johanson 5400BL15B0050001E (sourced) on both boards (2026-12-03; the 1-RX had the
      TDK HHM1907B1 from rx1-03, rx1-07 puts the Johanson part back).
- [x] Clock buffer U6: PL133-37TI-R (-40 to 85 C) on both boards (2026-12-03, rx1-07).
- [x] Op-amp U45: 2-RX LT6232CGN; 1-RX LT6231CS8 dual.
- [x] USB-C USB4105-GF-A, FB4 BLM18KG221SN1D, LEDs KT-0603R, J2 and CON2 parts.
- [x] SMAs: CONSMA003.062 from DigiKey, hand-soldered.
- [x] Datasheets and simulation models fetched (par-02, par-06, par-08); stock watch (par-10).
- [x] 1-RX power-up / power-down analysed and simulated (rx1-05, accepted 2026-12-02).
- [x] Decided 2026-12-02: U21 divider 150k/20k on both boards; SW1/SW2 to the B3U-1000P footprint;
      U50/U51 on the bottom (1-RX).
- [x] Decided 2026-12-03: the sourcing rule (top of this page); 2-RX U39 is the LP5907-3.0 again
      with the LTC2292.

**Remaining**, in goal order:
- [x] Accept par-13 (final parts report; Rev A layout, accepted 2026-12-01).
- [x] Accept par-14 (availability report; Rev A layout, accepted 2026-12-01).
- [x] Accept rx1-05 (F1c, F1d, F3a, F4e; supervisors U50/U51 both on the bottom; accepted
  2026-12-02).
- [x] par-04: MPN / DigiKey / LCSC fields into both schematics (accepted 2026-12-02).
- [x] par-12: apply the 2-RX part changes (L5-L7, Y2, R19, U21, U12, F1c and F1d supervisors,
  package scan) (accepted 2026-12-02; then the user's Update PCB in `kicad/`, U12 moved by hand
  through `kicad_ipc.py`).
- [x] rx1-03: apply the 1-RX schematic changes (accepted 2026-12-02); then the user's 1-RX layout.
- [x] par-15: 2-RX ADC change study for the AD9238 (accepted 2026-12-02; now the fallback record).
- [x] par-17: `--defer` removed; U21 divider 150k/20k (C25755/C25765) and SW1/SW2 B3U-1000P
  footprint on both boards (accepted 2026-12-08).
- [x] par-16: AD9238 A2 applied in `kicad/` (accepted 2026-12-08 as done; undone by par-20, kept as
  the fallback).
- [ ] par-20: 2-RX ADC back to the LTC2292IUP#PBF, U39 the LP5907 again (dispatched 2026-12-08,
  tmux `friday-parts`, laptop node).
- [ ] rx1-07: moved to `rx1-shelved` on 2026-12-08 (1-RX baluns, U6); not planned.
- [ ] par-21: stock check, every line by route (JLC stock, buy now through JLC global sourcing,
  needs a replacement), the purchase list, reports 13 and 14 brought up to date; narrowed to the
  2-RX; "already bought" comes from the user's JLC library export of 2026-12-08 (dispatched
  2026-12-08).
- [ ] User: the purchases of `docs/par-03-choices.md` (bottom): HMC431LP4E now; through JLC global
  sourcing the LTC2292, the Johanson baluns, the ADL5802 and the PL133-37TI-R; the SMAs from
  DigiKey.

Moved to `build` on 2026-12-03: par-19 (runbooks backfill, blocked), rx1-06 and par-18 (outline
resize, Update PCB and layout), par-05 (ordering BOMs), rx1-04 (1-RX fab package). On 2026-12-08
rx1-06 and rx1-04 moved on to `rx1-shelved` with rx1-07; par-18 and par-05 stay in `build` for
the 2-RX.

## Phase 2: RF chain level plan (rf-01)

Goal: the power, noise figure and compression margin at every RF node, from datasheet numbers at
5.8 GHz, for the target set in `analysis/targets/` (5.60-5.90 GHz, 25 dBm).

Known already:
- HMC431 VCO about +2 dBm; about -4 dBm at U12 after the 6 dB resistive splitter (R9/R11/R12).
- PA drive about -7.2 dBm, so 25 dBm needs 32.7 dB of gain. The QPA9501 measures about 31 dB:
  **about 1.7 dB short** (par-07). A smaller pad before the PA could close it; that's a user choice.
- LO comes off the PA through the 15 dB coupler Z1 and the 6 dB pad U3, so TX power sets the mixer
  LO drive.

To do:
- [ ] Level plan for TX, LO and both RX chains: gain, NF, P1dB per stage, running power total.
- [ ] Key check: PA out − 15 dB − 6 dB − balun loss lands in the ADL5802 LO drive range, at the
      power actually run, PA enabled and not.
- [ ] ADF4158 RFIN level in range on the PLL branch.
- [ ] RX cascade NF (Friis); strongest return plus TX→RX leakage below TRF37A73 and mixer P1dB.
- [ ] DC-block caps (18 pF) and bias chokes (L1/L3) at 5.8 GHz from vendor S-parameters.
- [x] 1-RX: no longer differs here; it uses the Johanson balun again (rx1-07).
- [ ] Carry-overs: ADF4158 PFD 40 MHz against the firmware's 32 MHz comment (rf-01 finding 1;
      decided 2026-12-03: 20 MHz by R = 1 with RDIV2, loop values in sim-03); IF and ADC numbers
      from the firmware as design intent.

## Phase 3: Impedance and 50 Ω (rf-02)

Goal: every RF trace's impedance from the real layout geometry and a real fab stackup (JLC 6-layer,
one design).

First-pass numbers (2026-11-18): the 0.23 mm traces are about 50 Ω only as grounded coplanar
waveguide with a 0.2 mm gap. As microstrip they are 43-45 Ω.

| Trace width | Microstrip, εr 4.5 | Microstrip, εr 4.1 | CPWG 0.2 mm gap, εr 4.5 | CPWG 0.2 mm gap, εr 4.1 |
| --- | --- | --- | --- | --- |
| 0.17 mm | 50.3 Ω | 52.4 Ω | 56.8 Ω | 59.2 Ω |
| 0.20 mm | 46.3 Ω | 48.2 Ω | 51.7 Ω | 53.9 Ω |
| 0.23 mm | 43.0 Ω | 44.7 Ω | 47.5 Ω | 49.6 Ω |

To do:
- [ ] Measure the real gap to the top pour along each RF trace; where it widens, that stretch is
      microstrip.
- [ ] Recompute with JLC's stackup εr and prepreg thickness (the board file uses KiCad's
      defaults, εr 4.5 and tan δ 0.02); set them in Board Setup → Physical Stackup.
- [ ] Stitching vias along RF pours (every 1-2 mm); LO layer change at F1/F2; bottom-layer LO run
      (57-59 Ω computed).
- [ ] Balun-to-mixer 0.4 mm traces (about 32 Ω), the same on both boards since rx1-07.
- [ ] Pad necks and the SMA launch (CONSMA003.062).
- [ ] Decide controlled impedance for the 2-RX order. The 1-RX is ordered on upstream's JLC
      stackup before rf-02 runs (decided 2026-11-22).
- [ ] Optional: openEMS on the SMA launch and LO via.

## Phase 4: Testability and bring-up (lay-03)

Replanned 2026-12-03: stays in `layout-review`, which runs after `analysis` on today's boards and
gets a refresh first (current parts, the requirements, lay-04 for the impedance rework).

What exists: IF jumpers JP9-JP12 and JP5-JP8, JTAG jumpers JP1-JP4, the J2 GPIO header, the SMAs,
LEDs, buttons and SD card. There are no rail test points and no RF taps between stages.

To do:
- [ ] Decide the test points, **before the 2-RX order**: a pad or 0 Ω link per regulator output;
      a u.FL tap on `/LO` and at the PA output; probe pads on ADF4158 MUXOUT and VTUNE.
- [ ] Bring-up procedure, each step passing before the next: rail shorts; current-limited 12 V
      and rail voltages; FT2232 → JTAG → bitstream (100T); ADF4158 lock and VTUNE ramp; TX on a
      spectrum analyser; TX → attenuator → RX loop, IF tone at the jumpers, then ADC samples;
      antennas and a corner reflector.
- [ ] 1-RX: scope capture of the power-up and power-down order against the rx1-05 simulation.
- [ ] Equipment list: bench supply, scope, meter, 6 GHz spectrum analyser, 20-30 dB SMA pads,
      ideally a VNA.

## Phase 5: ERC/DRC and layout checks (lay-01, lay-02)

ERC/DRC gate and baseline: `checks/` (2-RX ERC 1 error, DRC 4 clearance errors, 0 unconnected, 0
parity; warnings mostly library and cosmetic). The 1-RX has its own baseline.

To do:
- [ ] lay-01: a disposition for every violation type (GND PWR_FLAG; Z1 coupler clearance to
      exclude; isolated copper islands to remove; mask bridges against JLC's minimum web).
- [ ] lay-02: decoupling against each datasheet; exposed-pad via counts (QPA9501 most);
      buck switch nodes away from RF; continuous ground under RF traces on L2/L5; SMA spacing and
      isolation; overstress protection on FPGA pin M2 (ADF_DATA) and the mixer enable.

## Phase 6: Circuit simulation (sim-05, sim-01, sim-02)

Replanned 2026-12-03: `sim-spurs` is replaced by the `analysis` goal. sim-01 is ana-05, the buck
half of sim-02 is ana-01, its IF half is ana-04, sim-05 is not planned.

Power tree: 12 V → three LMR51420 bucks (1.1 MHz) → LDOs. 3V8 → LP5907 → 3V0 → beads → VCO,
LNAs, gain blocks; 3V8 → LD39200 → 3V3A → PLL, IF amp; 5V6 → LD39200 → 5V → beads → mixer, PA.

Done so far: rail loads and inductor margin (par-11); 1-RX ADC input, IF response and power
sequencing (rx1-02, rx1-05).

To do, each with its pass limit written before the run:
- [ ] sim-05: PSpice for TI under Wine (for the encrypted LMR51420 model).
- [ ] sim-01: buck ripple → LP5907 → bead and caps → VCO supply, and its spur level; 5 V branch
      with the BLM18KG221 model (FB4 falls back if a new resonance appears); 10 V rail noise
      into U7 (TPS7A4901); 12 V rail 10 µF caps at their derated value (about 2 µF).
- [ ] sim-02: buck with the APS0650M330A (ripple, loop stability); IF filter against the
      firmware's 2 MSPS per channel and 400 kHz HPF.

## Phase 7: Spurs and frequency plan (sim-03, sim-04)

Replanned 2026-12-03: sim-03 is ana-06 and sim-04 is ana-08 in the `analysis` goal.

Clocks now known: buck 1.1 MHz FPWM (above the 1 MHz decimated band but inside the 1.26 MHz analog
IF response), TCXO 40 MHz (shared by PLL, ADC and FPGA), PFD 40 MHz today (over the ADF4158's 32 MHz maximum,
rf-01), 1-RX ADC 40 MSPS, USB 12 MHz and 60 MHz.

Decided 2026-12-03 (the user, for now): PFD 20 MHz by R = 1 with RDIV2 (see STATUS.md, decided).

To do:
- [ ] sim-03: PLL loop for the 20 MHz PFD (R = 1, RDIV2; N 280-295; about half the loop gain; the
      fitted filter stays stable, about 410 kHz and 44 degrees against 690 kHz and 32 degrees at
      40 MHz, so filter values and charge-pump current are chosen on phase noise in the IF band
      and chirp settling; corrected 2026-12-03), with R = 3 and 4 for comparison; chirp
      linearity, lock time, reference and fractional spurs (ADIsimPLL). Firmware note for the
      firmware repo: `FREQ_PFD`, R2 (R 1, RDIV2 1) and the ramp words together.
- [ ] sim-04: every clock harmonic against the IF band (max beat = 2 × range × slope / c) and the
      carrier offsets; VCO supply ripple → FM sideband level; phase noise at the leakage offset;
      TCXO jitter against ADC SNR.
- [ ] Decide on a TX harmonic filter footprint before the TX SMA (11.6 GHz), **before the 2-RX
      order**.

## Later goals

- **`changes`** (both boards; not planned yet): apply the changes the user accepts at each design
  review (ana-09 first, then layout-review's list) to `kicad/` and `kicad-1rx/`, as schematic
  directives with `Accept: user`. Iterative: a pass per review. Plan it with `/friday:plan` after
  ana-09.
- **`build`** (both boards; `docs/goals/build.md`, proposed as a holder): per board, once: the
  outline resize (the user, 2026-12-03: a little more height for room; the SMA edge and the
  USB-C and jack edge stay; both boards are 103.96 x 47.69 mm today), then the interactive Update
  PCB and layout (rx1-06, par-18); the layout-dependent checks again (impedance, layout checks,
  ERC/DRC, rebuild everything and the coverage check); ordering BOMs (par-05); the fab packages
  (rx1-04 and a 2-RX counterpart, at new paths, never `production/`). par-19 is settled there.
  The directives are rewritten when the goal is planned, after the first change pass.
- **Firmware**: the decimation filter, the PLL settings and the AD9237 capture for the 1-RX (the
  2-RX keeps upstream's LTC2292 capture), in `davidmhunt/fmcw3-ckflight-fw`, from
  `docs/firmware-requirements.md`.

## Open questions

- [x] rx1-05 fixes (decided 2026-12-01): F1c TPS3808G09 supervisor on 1V0 on both boards (2-RX via
  par-12), F3a CLK divider and F4e two BAT54C clamps to 3V0 on the 1-RX; FPGA power-off order
  accepted as is.
- [x] Requirements and capabilities (spec-01, set 2026-12-08): `docs/requirements.md`. Range,
  antennas and the chirp are the user's link budget, not requirements; spec-01 awaits review.
- [x] Does the 1-RX stay a separate design? Decided 2026-12-08: shelved (goal `rx1-shelved`).
- [ ] TX power: the requirement is 24.4 dBm (the user lowered it from 25 dBm, 2026-12-08); the typical
  chain gives 24.4 dBm and the worst case is probably short (finding N7): accept, or change a pad
  before the PA (ana-03)?
- [ ] Regulatory: 5.60-5.90 GHz at 24.4 dBm extends past the 5.725-5.875 GHz ISM band (the user's
  position; `analysis/30_requirements/regulatory.md` quotes the texts).
- [ ] Test points and RF taps on the 2-RX (Phase 4).
- [ ] Controlled impedance for the 2-RX order (Phase 3).
- [ ] Antennas: which ones, their match and TX/RX isolation.
- [ ] Licence: upstream is GPLv3. Is that fine for how this board is used and shared?

Resolved since the original plan: FPGA (100T-I), KiCad version (10), assembly route (JLC plus
hand-soldered SMAs), target power and band (`analysis/targets/default.yaml`), LTC2292 grade (I).

## Changing this plan

Edit this page when scope, phases, gates or board strategy change: a new goal, a new board, a
decision that moves an order gate. Check a box when its directive is accepted, and change the
**As of** date. Day-to-day progress belongs in `STATUS.md`. Directive detail belongs in
`docs/directives/`.
