# Audit of analysis/31_power (ana-01, ana-10, ana-12), 2026-12-12

Auditor: independent read-only review, following `RUBRIC.md`. Netlist exported fresh with `kicad-cli sch export netlist
--format kicadxml` from `kicad/fmcw3.kicad_sch` (scratchpad copy). No tracked file was changed.

## Summary

1. The whole power tree is covered: every converter, regulator, bead and load on the netlist has a row. But all the
   converters and regulators are judged with datasheet equations only. The one true circuit simulation in 31_power is
   the 12 V hot plug (LTspice).
2. No model checks the loop stability of any regulator. That includes the three LMR51420 bucks, which run with 33 uH,
   4 to 10 times the validated 3.3 to 8.2 uH (P18). It also includes the four LD39200, whose datasheet stability plot
   rules out ceramic capacitors while the check table still says "Meets".
3. The 12 V input ripple is computed on one local 10 uF part per buck (`input12v.py`, `local` within 8 mm). The netlist
   puts six capacitors on `/power/12V`. The figure is neither the node's ripple nor a clean bound, and
   35_supply_noise carries the 15.4 dB gap between the two views as a one-sided uncertainty in P33. The hot-plug
   "central 42 V" is also a one-part case: C64 alone, with the bead FB11 treated as open.
4. The thermal headline ("every part over its limit at 70 C"; 11 of 13 parts over even at the typical case) rests on
   a constant film coefficient of 10 W/m^2 K. At the 140 C board temperature the model predicts, radiation alone is
   about 11 W/m^2 K. The stated 7 to 15 range probably sits below the real value.
5. The headline arithmetic reproduces: on-time, ripple ratio, rail capacitance, board rise, hot plug against LTspice.
   The prose and the data disagree in one place: U25's headroom is a Gap (-7 mV) in `build/checks.csv`, but the
   summary, P10 and the deck all say "two regulators" (U22, U24).

## A. Whole-board coverage

### A.1 Every converter, regulator and protection part on the power tree (from the netlist)

The power sheet has U17, U18 and U19 (LMR51420YFDDCR bucks: 12 V to 1V0, 3V8 and 5V6), U20 (LP5907-3.0, 3V8 to 3V0)
and U21 (TPS7A4901, 12 V to 10 V for the tune amplifier U7). It has U22, U23 and U24 (LD39200 adjustable: 5V6 to 5 V,
3V8 to 1V8, 3V8 to 3V3A) and U25 (LD39200PU33R, 3V8 to 3V3D). It has U50 and U51 (TPS3808 supervisors, 1V0 to U23 EN
and 1V8 to U25 EN), the jack CON2, the bead FB11 and the inductors L5 to L7. The 12 V capacitors are C64 on the jack
side, and C60, C61, C62, C70, C71 and C89 on the rail. It also has the LEDs D1, D3 and D7 with R24, R25 and R27, and
the test points P5, P7 and P8. U39 (LP5907-3.0, 3V8 to the ADC 3V0) sits on the adc sheet. Downstream beads: FB1 to
FB8, FB12 to FB14.

"Sim" below means a circuit simulation of that part (switching, averaged, behavioural SPICE, any analysis).

| Part | Function | Evaluated in 31_power by | Circuit simulation anywhere? | Second method | In report |
|---|---|---|---|---|---|
| U17 LMR51420 1V0 | buck | Datasheet equations: on-time, ripple ratio, peak current, output ripple; efficiency read from a graph (`bucks.py`) | Start-up only: behavioural averaged source with soft start, UVLO and current limit in 32_sequencing `powerup_*.cir`. **No switching model, no loop, no load step, no min-on-time behaviour** | Hand re-implementation of the same equations in `tests/test_power.py` (arithmetic check, not an independent method) | Yes, §4 and slides 13 to 17 |
| U18 LMR51420 3V8 | buck | Same | Start-up behavioural (32) only | Same | Yes |
| U19 LMR51420 5V6 | buck | Same | Start-up behavioural (32). Load step: 35_supply_noise `loadstep.py`, an averaged first-order lag (8 cycles, the sheet's rule of thumb), not the loop; LTspice netlists agree with numpy | numpy against LTspice (35) for the lag model | Yes (31); load step only in 35 |
| U20 LP5907-3.0 | LDO | Headroom, load and Cout range by datasheet (`regulators.py`) | Start-up behavioural (32). PSRR path from a datasheet curve (35, LTspice). **No stability model** | none | Yes, §5 |
| U39 LP5907-3.0 (adc sheet) | LDO | Same; Cout minimum "not checked yet" (no DC-bias curve) | Same as U20 | none | Yes |
| U21 TPS7A4901 10 V | LDO | Headroom (9 mV worst, Marginal), Cout (Gap), CIN against C89 only | Behavioural start-up `tps_u21.cir` (32); PSRR curve into U7 (35) | none | Yes |
| U22 LD39200 5 V | LDO | Headroom (Gap), load, Cout "Meets" | Behavioural start-up (32, fitted to Fig. 23/24); output impedance fitted to Fig. 26 in the 35 load step. **No stability model**; the ESR conflict in Fig. 20 is unresolved | numpy against LTspice (35) | Yes |
| U23 LD39200 1V8 | LDO | Headroom, load, Cout "Meets" with 67 uF typical, beyond the 22 uF edge of the plot | Behavioural start-up (32) | none | Yes |
| U24 LD39200 3V3A | LDO | Headroom (Gap), Cout "Meets" | Behavioural start-up (32) | none | Yes |
| U25 LD39200PU33R 3V3D | LDO | Headroom Gap (-7 mV) **in `checks.csv` only, not in the prose**; Cout "Meets" (70 uF typical) | 32 power-up only | none | Table only |
| U50, U51 TPS3808 | supervisors | Load current and rail range only | 32_sequencing | none | No (left to 32) |
| CON2, FB11, C64, C60-C62, C70, C71, C89 | 12 V input | Capacitance by DC-bias curve, ratings, reverse polarity, hot plug | **LTspice hot plug** (`sim/hotplug_*.cir`, 24 runs) | numpy charge integrator against LTspice, within 0.7 % | Yes, §8 |
| L5 to L7 (33 uH APS0650) | inductors | Saturation, ripple, DCR loss, current at temperature | none | hand | Yes |
| D1, D3, D7, R24, R25, R27 | LEDs | Load rows; D3 and R25 in the reverse-polarity check; ratings in the audit | none | n/a | Partly |
| Downstream beads FB1-FB8, FB12-FB14 | filters | DC drop (`rail_voltage.py`), current at temperature | 35 (vendor bead models) | n/a | Yes |
| Board thermal (13 hot parts) | heat | One copper plate with source superposition (`thermal.py`) | none (analytic) | anchor to the upstream board at 25 C (also modelled) | Yes, §6 |

Summary of the simulation status per converter:
- **Real circuit simulation in 31_power itself: the hot plug only.**
- **Behavioural start-up (32_sequencing): all bucks and LDOs.** These are ideal-source models with soft start and
  UVLO. They have no loop and no ripple.
- **Averaged load step: U19 and U22 only (35).** The buck is a first-order lag sized from the sheet's "8 cycles" rule,
  not its compensation.
- **Datasheet equations only, for everything that decides whether a converter works:** loop stability, phase margin,
  the U17 minimum on-time behaviour (pulse skipping or fold-back), inductor and output ripple, input ripple, and the
  stability of every LDO against its output-capacitor ESR.

### A.2 Core circuits not simulated although a simulation is feasible

TI's encrypted PSpice models cannot be used (not approved). The LMR51420XF model (SLUM825) also covers only the
500 kHz variant, not the 1.1 MHz Y part that is fitted (`build/cannot_show.csv`).

1. **The LMR51420 bucks: switching behaviour on the shared 12 V node (U17, U18, U19).**
   - Model: a behavioural peak-current-mode switch in LTspice. It needs:
     - a clock at fsw (0.95 / 1.10 / 1.25 MHz);
     - a comparator on the inductor current plus a slope ramp;
     - a 70 ns minimum on-time with pulse skipping;
     - ideal switches with the sheet's Rds(on);
     - L5 to L7 with their DCR.
   - Put all three converters on one 12 V node: the six capacitors (DC-bias table, ESR, ESL), C64 behind an FB11 vendor
     model, and a trace inductance between the capacitors estimated from `sim/part_positions.json` (12 to 30 mm,
     roughly 0.5 to 1 nH/mm).
   - This needs no loop data: an outer voltage loop with any stable assumed compensation sets the duty.
   - What it adds:
     - the real 12 V ripple with all three converters and all six capacitors, which settles the "local against six"
       question below;
     - the true U17 behaviour at the minimum on-time (P1);
     - output and inductor ripple as a cross-check of eq. 12 and 13;
     - the RMS current in the input capacitors (P21).
   - Effort: medium.
2. **The LMR51420 loop stability with 33 uH (P18).**
   - Model: an averaged current-mode model in LTspice (Ridley or Tan-Middlebrook small-signal form, or LTspice's
     averaged switch). The internal type-II compensation (gm, Rc, Cc) and the slope ramp are fitted so the model
     reproduces the datasheet's load-step and start-up figures at the validated L and C (p18 to p23). Then L is set to
     33 uH and C to the board's derated output capacitance (15 to 178 uF, `build/bucks.csv`).
   - A second, quicker look: an ADI LTspice model of a comparable internally compensated 2 A, 1 MHz current-mode buck,
     run with 3.3 uH and then 33 uH. That shows the direction of the change, not this part's numbers.
   - What it adds: a phase-margin estimate with an honest error bar, and the case for a different inductor (P2) before
     layout instead of on the bench. The current design hangs a core decision (inductor value) on "cannot be shown".
   - Effort: medium to large; the fit is the work.
3. **The LD39200 stability with ceramic capacitors (U22, U23, U24, U25).**
   - The ST model is a pending user-fetch (`docs/user-fetch.md`, id st-ld39200-model). Once fetched, an AC/transient
     run per regulator with its real output net is small.
   - Without it, a behavioural two-pole LDO (error amplifier, pass device, load pole, ESR zero) fitted to Fig. 20 and
     Fig. 26 would show whether 3 to 10 mohm ESR with 5 to 70 uF is inside the plot's stable region. Effort: medium.
   - This matters because the four regulators feed the mixer, the PA, the FPGA 1V8 and the 3V3D rail, and
     `checks.csv` marks their output capacitance "Meets".
4. **The LP5907 (U20, U39) and TPS7A4901 (U21) stability.**
   - TI models are encrypted. A behavioural LDO (gm stage, pass device, internal pole, output-capacitor ESR) adds
     little unless its poles are known. The sheets give only a Cout and ESR window.
   - Recommendation: keep these as datasheet window checks and say so in the coverage table. U21's Cout Gap (1.46 uF
     against 2.2 uF) is better settled by adding the capacitor than by a model. Effort: small (wording).
5. **The hot plug with FB11 between C64 and the rail.**
   - The committed circuit has two cases: jack node (C64 alone, bead open) and whole input lumped (bead shorted).
   - Murata/TDK publish SPICE models for the MPZ2012S101A. At the ring frequency (around 100 kHz for 1 uH and 2 uF)
     the bead's reactance is of the order of C64's, so neither case is right.
   - Adding the vendor bead model gives one central number instead of 31 against 42 V. Effort: small.
6. **Thermal with a film coefficient that depends on temperature.**
   - Use radiation 4 eps sigma T^3 at the solved surface temperature plus a free-convection correlation, iterated.
     This is not SPICE, but it is the missing physics behind the headline (see C.2). Effort: small.

### A.3 Things on the board in this subject that the analysis never mentions

- **Three free-running converters (0.95 to 1.25 MHz each) share one 12 V node.** 31_power never treats their
  combined ripple or their interaction. Each buck is treated alone on its own local capacitor.
- **C95 (10 nF, U21 NR/SS) and C103/C104 (DNP).** C95 is not in 31_power at all. Soft start belongs to 32, but the
  noise-reduction role of C95 is part of U21's noise. Low.
- **P5, P7, P8 (test points)**: no electrical role. Not needed.
- **EN of all three bucks and of U21 is tied straight to 12 V**, so the only turn-on threshold is the internal UVLO.
  The 31 report does not say this. The 32 analysis covers it.
- **Stability of every LDO**: only the bucks get a "what cannot be shown" table (`build/cannot_show.csv`). The LD39200
  ESR conflict is in the ana-01 Log and in a JSON `esr_note`, not in the writeup or the deck.

## B. Order of the report

Writeup headings in order:
1. Summary
2. 1.1 Every check against its limit (the 56-row `checks.csv`)
3. 2. How it was checked
4. 3. The load on every rail
5. 4. The buck converters U17 to U19
6. 5. The linear regulators
7. 6. Heating
8. 7. Temperature audit
9. 8. The 12 V input
10. 9. Findings
11. 10. Parameter sheet rows
12. 11. What this report does not cover
13. 12. How to reproduce

Deck order:
1. "Purpose and scope"
2. "How it was checked"
3. "System picture: the power tree and its findings"
4. "Corners" (two slides)
5. "Methods"
6. Seven method groups, each with "what was done / the calculation / results / how to run"
7. "Results and decisions"
8. "Bottom line: 7 gaps, 1 marginal, 1 not known yet" (two slides)
9. "Decisions"
10. Item slides ("In still air no part holds its limit at 70 C" through "The rest meets its limits")
11. "Risks and actions"
12. Backup

Verdict: **mostly whole-board first, but the coverage is of checks, not of circuits and methods.**
- Good:
  - The writeup opens with every check against its limit (§1.1) before any deep dive.
  - The deck shows the whole tree (`build/tree.png`) as slide 4, with a finding badge on each block.
- Missing:
  - Neither the writeup nor the deck says per circuit how it was evaluated (datasheet equation, behavioural model,
    SPICE) and what was not evaluated at all (loop, LDO stability, input ripple).
  - The only "cannot show" table is about the bucks, and it sits inside §4.
  - The tree shows no status for blocks without findings, and leaves out U50/U51 and the bead chain.
  - U25 shows only badge 1, although its headroom is a Gap in `checks.csv`.
- To add, right after "System picture" (deck) and after §1.1 (writeup): a "Coverage by circuit" table with one row per
  part of A.1. Columns: method, simulated yes/no, second method, result status, and "not evaluated: why, what settles
  it". The hot plug would be the only "simulated" row in 31 today. That makes the gap visible on page one instead of
  in a register row (P18).
- Order inside the deck: the seven "Methods" groups (about 30 slides) come before "Results and decisions". A reviewer
  sees how before what. The standard asks for this order (methods first), so this is not a fault of the analysis. But
  the system result should carry the per-block status itself, so the deck can be read whole-board first.

## C. Correctness and stability of the numbers

### C.1 Headline numbers reproduced by hand

| Headline | Inputs | Hand result | Verdict |
|---|---|---|---|
| U17 on-time 76 ns typ / 62 ns worst; fold-back from 11.1 V (`build/bucks.csv`) | 1.008 V / (12 V x 1.10 MHz) = 76.4 ns. Worst: Vout min 0.977 V / (12.6 V x 1.25 MHz) = 62.0 ns. Fold-back 0.977 / (70 ns x 1.25 MHz) = 11.16 V; typical frequency 1.008 / (70 ns x 1.1 MHz) = 13.1 V | 76 / 62 ns, 11.2 / 13.1 V | Reproduces. Worst direction correct (min Vout, max Vin, max fsw). The 70 ns limit is typical only, as stated |
| U18 ripple ratio 3.6 % of 2 A | (12 - 3.809)(3.809/12) / (33 uH x 1.1 MHz) = 71.6 mA; / 2 A | 3.58 % | Reproduces |
| 12 V rail capacitance 7.3 uF worst / 12.3 typ against 16.3 asked | 5 x 1.88 + 1.0 (C89 typ) + 1.88 (C64) = 12.28. Worst: 5 x 1.21 + 0 (C89, no curve) + 1.21 = 7.26. Asked: 3 x 4.7 + 2.2 = 16.3 (`sim/input12v.json`) | 12.3 / 7.3 / 16.3 | Reproduces. Wording is inconsistent, see C.2 |
| Board rise 72 C typ at 7.2 W (`sim/thermal.json`) | 7.2 W / (10 W/m^2K x 2 x 4952 mm^2) = 72.7 C | 72.7 C | Reproduces with the stated h. The h is the question (C.2) |
| Hot plug 42 V central (13 to 48) | LTspice 42.31 V against model 42.41 V at 1 uH, 0.1 ohm, jack node (`docs/findings.md` P22, `sim/hotplug_ltspice.json`) | Checked by a second method | Reproduces. The cable is assumed and C64 is alone (C.2) |
| U22 headroom -274 mV | 5V6 min 5.294 V - 5 V out max 5.318 V - 0.250 V max dropout | -274 mV | Reproduces arithmetically. The dropout term is applied at a different condition (C.2) |

### C.2 How the worst cases are built: faults found

1. **A bound from one component when the netlist puts several on the node: the 12 V input ripple.** Confirmed.
   - `input12v.py` lines 184 to 204 take `loc`, the capacitors within `LOCAL_MM = 8.0` mm of each converter. That is
     exactly one part each: C60 for U17 (3.7 mm), C61 for U18 (3.9 mm), C62 for U19 (3.5 mm), C89 for U21 (2.5 mm).
   - `ripple_in_pp` is then evaluated on 1.88 uF typ / 1.21 uF worst. Result: U18 144 / 217 mV p-p, U19 134 / 207 mV,
     U17 38 / 57 mV (`sim/input12v.json`).
   - The netlist puts C60, C61, C62, C70, C71 and C89 on `/power/12V`: 10.4 uF typ, 6.05 uF worst. C64 (1.88 uF) is
     behind FB11.
   - The local figure is neither the node ripple nor a safe bound:
     - for one converter on all six capacitors, charge balance gives about 26 mV typ / 43 mV worst for U18 (144 x
       1.88/10.4; 217 x 1.21/6.05);
     - if the three converters' ripples line up on the shared node, about 57 / 96 mV;
     - the truth depends on the trace inductance between capacitors 12 to 30 mm apart (`sim/part_positions.json`).
       At about 1.1 MHz, 10 to 20 nH is 0.07 to 0.14 ohm, the same order as one derated 10 uF (about 0.08 ohm).
   - 35_supply_noise already uses all six for its model value (12.0 mV fundamental) and keeps the local figure (70.7
     mV) as a one-sided "isolated layout" bound. That 15.4 dB is the largest term in P33's 20 dB uncertainty.
   - The ripple estimate is also not in the 31 writeup or deck. It sits in JSON and in the ana-01 Log with an older
     value (U17 "20 / 30 mV", before the FPGA core current changed). So readers of 31 never see it, and 35 inherits
     it unexamined.
2. **The same pattern in the hot plug.**
   - The 42 V "central estimate" in the summary, P4 and `checks.csv` is the jack node: C64 alone, with FB11 treated
     as open. The whole input lumped (FB11 shorted) gives 31.4 V at the same cable.
   - The range "13 to 48 V" mixes the low end of the lumped case (12.6 V) with the high end of the jack case (47.7 V).
   - The conclusion (above 25 V) holds in both cases, so this is a wording and modelling gap, not a wrong verdict.
     Fix: the bead's vendor model (A.2 item 5).
3. **The same pattern, reversed, in the regulator output capacitance.**
   - `regulators.out_caps` sums every capacitor on the output net: U23 1V8 67 uF typ, U25 3V3D 70 uF typ, including
     FPGA decoupling across the plane.
   - It then marks "Meets" against a 1 to 22 uF plot whose upper edge "is not a stated maximum".
   - The minimum side counts only the 10 uF parts with a curve (U23: 6.58 uF min against 67 typical). The spread from
     worst to typical is 10x, so the minimum is a convention, not an estimate.
   - Status "Meets" for U22 to U25 hides the unresolved ESR conflict (Fig. 20 needs ESR above about 21 mohm; ceramics
     are 3 to 10 mohm; ana-01 Log step 3). It should read "Not shown".
4. **A number in the data that the prose drops: U25.**
   - `build/checks.csv` gives "U25: input headroom ... 379 / -7 mV, Gap". `sim/regulators.json` gives -0.6 mV even at
     `local_typ`.
   - The summary, P10, the deck slide "Two regulators lose headroom at the worst case" and the tree's badge 4 name
     only U22 and U24.
   - The bottom-line count is therefore inconsistent with its own table.
5. **A spec at one condition applied at another: the dropout.**
   - The worst headroom uses the LD39200's 250 mV maximum dropout at 2 A, at every load. U24 carries 50 mA (2.5 % of
     rated). The prose calls it a bound.
   - But the headline "U24 is 179 mV short" is driven by that bound. On the typical curve it is -14 mV.
   - The stated result's spread (-14 to -179 mV) is far larger than any margin quoted. The finding should say "not
     shown", not "short".
6. **A reference value worded as a limit.**
   - Two items are judged as "Gap" against design guidance, not limits:
     - "4.7 uF or higher" input capacitance (LMR51420 9.2.2.6, application section);
     - the "20 to 60 %" ripple ratio (p18).
   - Both are recommendations of the application section. A Gap against a recommendation should be worded
     "outside the sheet's recommendation". The consequence (noise, stability) is what needs the evidence.
   - The slide "The 12 V rail holds 7.3 uF, 16.3 uF are asked" also says "Capacitors within 8 mm of a converter".
     The 7.3 uF is the whole rail plus C64, not the local sum (3 x 1.21 + 0 = 3.6 uF). It compares a total with a sum
     of per-converter local minimums. The per-converter line on the same slide (1.21 against 4.7 uF) is the right
     comparison.
7. **A stated uncertainty that misses the dominant factor: the film coefficient.**
   - `plate_physics.py` takes h = 10 W/m^2K "free convection plus radiation (radiation 6 to 9 W/m^2K at 25 to 85
     C)", with a spread of 7 to 15.
   - The model's own typical board runs at 70 + 72 = 142 C average. At about 415 K, radiation with eps 0.9 is 4 x
     5.67e-8 x 0.9 x 415^3 ≈ 14.6 W/m^2K at the surface temperature. Linearised against ambient (343 K), it is still
     about 12.
   - Free convection for a 5 cm plate at a 70 K difference adds roughly 6 to 9.
   - So h is plausibly 18 to 22 at the model's own operating point. That is above the stated 15 ceiling. It would
     roughly halve the board rise (72 → about 35 to 40 C typical).
   - The writeup says junctions above 150 C "are not predictions" and offers the h that meets each limit. That
     mitigates the absolute numbers but not the headline counts. The counts change: 11 of 13 parts over at the
     typical case come in at 145 to 155 C against 125 to 150 C limits (`checks.csv`), and those are exactly the parts
     a 35 C lower board would bring inside.
   - The FPGA and PA verdicts (h needed 248 and 670) would survive. The "every part" headline may not.
8. **Worst cases that stack independent extremes.** Stated in most places:
   - The board's worst 12.6 W takes every load at its maximum at once, the FPGA core current at 2x process allowance
     (884 mA) and the PA floor.
   - The 35 load step says it adds static and dynamic worst cases. 31 does not say it of the 12.6 W.
   - Low.
9. **Checked and fine.**
   - The on-time worst-case direction is right.
   - The input-ripple worst at 12.6 V is right overall. D(1-D) is about 5 % larger at 11.4 V for U18, but the
     capacitance is about 11 % larger there.
   - The ripple ratio uses the right reference (2 A rated).
   - The hot-plug model agrees with LTspice to 0.7 %.
   - The temperature clamp at 155 C for the dividers is applied.

### C.3 How the headline numbers moved between rounds (git log, directive Logs)

| Number | ana-01 (2026-12-08) | ana-12 (2026-12-09) | Cause |
|---|---|---|---|
| U22 headroom | +18 mV at real load, then -112 mV with the 250 mV dropout, then -257/-258 mV (scaled dropout with unclamped local temperature) | +465 / -112 / -274 mV | Worst-case construction: dropout scaling, local temperature 195 to 215 C not clamped (audit items 2 and 8) |
| U24 headroom | +168 / -76 / -7 mV | +340 / -76 / -179 mV | Same |
| FPGA core current typ/worst | 96 / 475 mA | 363 / 884 mA | Model error: static current not carried to the junction (item 5) |
| 12 V budget typ/worst | 6.75 / 11.65 W, 1.02 A | 7.32 / 12.76 W, 1.12 A | Input error: inductor DCR subtracted from a graph that excludes it; 500 kHz efficiency curve for a 1.1 MHz part (items 3 and 4) |
| Board dissipation | 6.5 / 11.4 W | 7.2 / 12.6 W | Follows the above |
| Film coefficient needed, PA | about 450 | 556, then 670 W/m^2K | Package term at the swept h (item 1), PA RF subtracted at 24.4 dBm instead of 22 dBm (item 7) |
| Film coefficient needed, FPGA | "not reached at any h" | 143, then 248 W/m^2K | Item 1 |
| PA current at its 170 C limit | 127, then 124 mA | 69 mA | Item 7 |
| U21 output voltage | 10.10 V | 10.07 V | Two reference values in two files (item 6) |
| Hot plug | single 42.4 V | 12.6 to 47.7 V range, LTspice | The single cable was presented as the answer |
| U17 input ripple | 20 / 30 mV | 38 / 57 mV | Follows the FPGA current; the Log was never updated |

Every movement came from a model or construction error, not from new data. What would have caught each one before
review:
- a constants table with one value per datasheet figure (now `datasheet.py`);
- a rule that every "worst" is checked to be at least as bad as the typical, at a physical temperature;
- a second-method test that recomputes the budget from the efficiency graphs independently;
- a coverage table forcing every "single value" to show its spread.
The current hand tests in `tests/test_power.py` re-implement the same equations in the same structure. They catch
arithmetic slips, not modelling errors (none of items 1 to 8 of the 2026-12-08 audit would have failed them).

### C.4 Second methods

- Hot plug: an independent method (numpy charge integrator against LTspice, 0.7 %). This is the only real one in
  31_power.
- Bucks, regulators, rail capacitance, rail loads: own equations plus a hand re-implementation in the tests. Same
  method.
- Thermal: anchor to the upstream board at 25 C (`sim/thermal.json` `anchor`). That anchor is the same model at
  another ambient, not a measurement. It is no second method.
- Load transient and PSRR: second methods exist in 35, not 31.

## Recommended fixes

1. **High: buck loop stability is unevaluated on a core circuit.** Build the averaged current-mode LTspice model of
   the LMR51420 (A.2 item 2). Fit the internal compensation to the sheet's load-step figures at the validated L and C,
   then run 33 uH and the derated board capacitance for U17 to U19. Optionally add the comparable ADI-part proxy.
   Report the phase-margin estimate with its fit uncertainty beside P18. This should come before the inductor
   decision (P2). Effort: medium to large.
2. **High: the 12 V input node is not simulated, and the local one-capacitor ripple feeds P33's dominant uncertainty.**
   Build the switching behavioural model of the three bucks on the shared node, with the six capacitors, C64, the FB11
   vendor model and trace inductance from the part positions (A.2 item 1). Report the node ripple and each
   converter's fundamental. Replace `input12v.py`'s `ripple` field, or label it "isolated local capacitor, one
   converter", and put the result in the 31 report. Then 35 can drop or tighten its 15.4 dB one-sided bound.
   Effort: medium.
3. **High: LD39200 stability (U22 to U25) is reported "Meets" while the datasheet's ESR plot excludes the fitted
   ceramics.** Change the status to "Not shown". Get the ST model (user-fetch st-ld39200-model) and run an AC and
   load-step per regulator on its real output net. Without the model, use a behavioural LDO fitted to Fig. 20 and 26.
   Add an LDO row to the "cannot show" table. Effort: small (status) plus small or medium (model).
4. **High: the thermal headline rests on h = 10 W/m^2K at a 140 C board, where radiation alone is about 12 to 15.**
   Iterate h with temperature (radiation at the solved surface temperature plus a convection correlation). Re-state
   the "11 of 13 over at the typical case" and "every part" counts, and widen the stated h range to include the
   result. Keep the "h needed" table, which is the robust output. Effort: small.
5. **Medium: U25's -7 mV headroom Gap is missing from the summary, P10, the deck slide and the tree.** Add U25, or say
   why a -7 mV bound against the 2 A dropout at 538 mA is not a finding. The bottom-line counts must match
   `checks.csv`. Effort: small.
6. **Medium: the hot-plug "central 42 V" is C64 alone with the bead open.** Add the FB11 model between C64 and the rail
   in `hotplug_input.cir` and quote one central value. Quote the range per node, not 13 to 48 across two nodes.
   Effort: small.
7. **Medium: headroom "short by 179 mV" (U24) is a bound that applies the 2 A dropout at 50 mA.** Word it as "not
   shown, -14 to -179 mV". Same for U22 (-109 to -274 mV). Effort: small.
8. **Medium: recommendations worded as limits.** The 4.7 uF input capacitor and the 20 to 60 % ripple ratio are
   application guidance. Word them "outside the sheet's recommendation" and state the consequence separately. Fix the
   "12 V rail holds 7.3 uF" slide: it says "within 8 mm" but the number is the whole rail plus C64. Compare per
   converter (1.21 against 4.7 uF) or total against total, not mixed. Effort: small.
9. **Medium: add a "Coverage by circuit" table** (writeup after §1.1, deck after "System picture"). One row per part
   in A.1, with columns: method, simulated, second method, status, and not evaluated / what settles it. Badge every
   block in `tree.png` with a status, including Meets. Add U50 and U51. Effort: small to medium.
10. **Low: stale Log values and invisible estimates.** The ana-01 Log quotes U17 input ripple 20 / 30 mV against 38 /
    57 mV in the data. The input ripple and U21's CIN shortfall (C89 only, 12.4 mm from C62) appear in no report
    section. Either report them or drop them. Effort: small.
11. **Low: say in the report that the 12.6 W worst stacks every maximum at once** (FPGA 2x process, all loads at
    maximum, PA floor). Effort: small.

## What the next analyses should do differently

1. **Count what the netlist puts on the node.** Any capacitance, impedance or ripple figure states which parts it
   counts and why. A "local" subset is always reported beside the whole-node value, with the trace inductance between
   them named as the unknown. Never report one as "the" value.
2. **Simulate the core circuits, or say per circuit why not.** Each converter and regulator gets a row: switching or
   averaged model, loop, load step, start-up, ripple. Each row is either a simulation result or a reason (no model,
   encrypted, no data) plus the behavioural substitute considered. "Datasheet equation" is a method, not a pass.
3. **A status must not be "Meets" when the sheet's own stability condition is unresolved.** Use "Not shown".
4. **Evaluate physics at its own operating point.** A coefficient (h, ESR, dropout, PSRR) is taken at the temperature,
   current and frequency the result lands at. Iterate if the result moves the operating point.
5. **A spec given at one condition (dropout at 2 A, tON_MIN at 12 V and 2 A) is a bound elsewhere.** Headlines say
   "not shown, range X to Y", not "short by Y".
6. **Every count and refdes list in prose, deck and register is generated from the same check table.** A test fails
   when the summary's list differs from the table's Gap rows (the U25 case).
7. **Second methods must differ in method, not only in code.** A test that re-types the same equation does not count.
   Use SPICE against analytic, or an independent data path (graph against table).
8. **When a downstream analysis inherits a number, the upstream report must show it.** Name its construction (one
   part, one converter, which corner) so the downstream analysis does not carry an unexamined bound.
