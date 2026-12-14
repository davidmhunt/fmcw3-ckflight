# Audit: analysis/32_sequencing (directive ana-02), 2026-12-12

Auditor: independent read, no reruns. Netlist exported to
/tmp/claude-1000/s/052993908169/scratchpad/a32/net.xml (`kicad-cli sch export netlist`, `kicad/fmcw3.kicad_sch`).
Sources read: README.md, writeup.md, deck.yaml (slide titles), figures.py (`checks()`), sim/powerup_asbuilt.cir,
sim/facts.json, sim/startup_inputs.json, sim/options.json, sim/traces.json, seqdata.py, tests/test_sequencing.py,
docs/directives/ana-02.md `## Log`, docs/goals/analysis.md Rules, docs/findings.md P23 to P32, `git log -- analysis/32_sequencing`.

## Summary

1. The LTspice tree model is genuinely whole-board for power: all 3 bucks, all 7 linear regulators, both supervisors and all 12 rails are in one transient (sim/powerup_asbuilt.cir). But the verdicts only judge the FPGA rails, the LTC2292 (U8) pins and the ADJ pins. The 5V, 5VF, 3V0 (RF), 10V and 3V3A rails are simulated and never judged against the parts they feed.
2. The analysis never checks the second mixed-supply interface on the board: the FPGA (3V3D) drives the ADF4158 U1 (3V3A) on CE, DATA, LE, TXDATA and CLK, U6 (3V3D) drives U1 REFIN, and U1 MUXOUT drives FPGA bank 35. At 12 V removal the stored trace has 3V3D up to 0.95 V above 3V3A (sim/traces.json). That is the same fault class as the U8 headline, and it is unexamined.
3. The start-up models are validated where it matters most. The adjustable LD39200 model matches datasheet Figure 24 (56.65 ms model, 56.67 ms figure, 14 mV rms). U25 is fitted to Figure 23, so that check is circular. The bucks (LMR51420) and U21 (TPS7A4901) are ideal behavioural sources checked against no datasheet waveform.
4. The headline numbers reproduce by hand: tau 23.45 ms, 1V8 t90 42.9 / 60.3 ms, 3V3D ramp 0.141 ms, U51 release 1.737 V against 1.734 V. But two headlines rest on stacked extremes and on local temperatures of 145 to 155 C for 0402 divider resistors (input from analysis/31_power). The "22 % over" falls to about 5 to 11 % under other honest readings. P26 (3V3D never comes up, 4 of 48 cases) exists only at those temperatures.
5. Report order: the deck's system picture comes early, which is good. But there is no coverage table of every rail, part and interface with a status. "Every check against its limit" lists FPGA and ADC checks only and sits in the deck's Backup. Methods start with one regulator (Start-up) before the whole tree.

## A. Whole-board coverage

### A.1 / A.2 Every sequencing-relevant circuit on the 2-RX board

Rails and parts from the netlist. "Tree sim" means sim/powerup_asbuilt.cir and its corner variants (sim/powerup.json, 48 main cases plus 40 extra).

| Circuit / part (refdes) | Rail / role | Evaluated? | Method | Second method | Shown in report? |
|---|---|---|---|---|---|
| 12 V input, C60-C71, C89, FB11, CON2, LED R25/D3 | 12V | yes (ramp 1 ms assumed, instant removal, wall-off 1000 uF assumed) | tree sim: PWL source, switch, lumped 10.4 uF | inrush by hand from 31_power charge tables (uncovered.py) | yes (s.2, 8.1) |
| U17 LMR51420 + L5 | 1V0 (VCCINT, VCCBRAM) | yes: ramp 2.87 to 4.84 ms, order, fall | tree sim, **ideal behavioural source** (soft start 3.2/4.0/5.4 ms, UVLO, Dmax; no inductor, no loop) | hand 0.89 x tSS (reproduces) | yes |
| U18 LMR51420 + L6 | 3V8 (feeds U20, U23, U24, U25, U39, supervisors) | yes | same ideal source | 3V8 dip at U25 start by hand only (bound) | yes |
| U19 LMR51420 + L7 | 5V6 (feeds U22) | yes, as a rail | same | none | rail only, no verdict |
| U21 TPS7A4901 (C95 NR/SS, C309 FF) | 10V (U7 TLV172 loop amp) | simulated, not judged | behavioural, tSS = 1.4 ms/nF x C95; C309 feed-forward omitted | test_tps7a49_soft_start_by_hand (same equation) | circuit only; no verdict |
| U22 LD39200 adj (R43/R44, C96) | 5V, then 5VF via FB13 (mixer U29, PA U14 via FB4, U1 VP via FB2) | start-up yes; downstream pins no | behavioural LD39ADJ, validated on Fig. 24 | hand tau | ramp table and options; ADJ at removal (P27) |
| U23 LD39200 adj (R45/R46, C97) | 1V8 (VCCAUX, VCCADC) | yes: ramp, order, ADJ, U51 margin | LD39ADJ in tree, + hand | Fig. 24 anchor (typical), hand in tests | yes, headline (P3) |
| U24 LD39200 adj (R47/R48, C99) | 3V3A (U1 ADF4158, U45) | ramp yes; U1 pins no | LD39ADJ | hand | ramp, options, ADJ |
| U25 LD39200PU33R fixed | 3V3D (VCCO all 5 banks, U8 OVDD, U33, U40, U6 via FB1, U32) | yes: ramp 0.143 to 0.149 ms | LD39 fitted to Fig. 23 (typical only) | hand 0.141 ms from the same fit (not independent) | yes (P23) |
| U20 LP5907-3.0 | 3V0 RF (U10 VCO, U9/U13 LNAs, U11/U16 via FB3, FB5-FB8) | simulated as a rail, not judged | TI transient model (unencrypted, ttrn edited to 80/150 us) + body-diode wrapper | none | no verdict |
| U39 LP5907-3.0 | 3V0 ADC (U8 VDD) | yes | TI model | hand diode-drop check in test | yes |
| U50 TPS3808G09 (CT open) | holds U23 EN until 1V0 > 0.84 V | yes | behavioural, VIT, VHYS, td 12/20/28 ms from sheet | hand | yes |
| U51 TPS3808G18 (CT open) | holds U25 EN until 1V8 > 1.67 V | yes, incl. release margin | behavioural + analytic (timing.py) | test_u51_release_margin_by_hand | yes (P26) |
| U23 PG into U25 EN (R104) | enable chain | yes | tree sim | no | yes |
| U30 XC7A100T loads | 1V0/1V8/3V3D | yes, as constant resistors; DS181 Table 6 power-on currents as an option | tree sim | none | yes |
| FPGA VCCO - VCCAUX | DS181 p.8 | yes: 1.61 V vs 2.625 V | tree sim | test 1.4 to 1.7 V by hand | yes |
| U8 LTC2292: 4 analog inputs, CLK, MUX, OEA/B, SHDNA/B | 3V0 vs 3V3A/3V3D drivers | yes, headline | tree sim, clamp diodes **assumed** (weak/typ/strong) | loose band check in test (0.3 to 0.5 V) | yes |
| U8 OVDD (3V3D) vs VDD (3V0) | P29 | yes | tree sim (uncovered --runs) | none | yes, open |
| U45 LT6232 IF amp (on 3V3A), mixer IF network | drives U8 inputs | yes | ADI LT6231 model (same die; quad modelled as 4 singles), IF as peak envelope | test of envelope current | yes |
| U6 PL133-37 clock buffer (via FB1 on 3V3D) into U8 CLK | | yes | behavioural source, Ro 20 ohm assumed | hand divider (F3a) | yes |
| U6 CLK1 into U1 REFIN (R16) | 3V3D driver into 3V3A part | **no** | not at all | - | no |
| FPGA into U1 CE, DATA, LE, TXDATA, CLK (R130) | 3V3D driver into 3V3A part | **no** | not at all | - | no |
| U1 MUXOUT into FPGA bank 35 (K3) | 3V3A driver into 3V3D bank, while VCCO = 0 for tens of ms at power-up | **no** | not at all | - | no |
| U1 VP (5V via FB2) vs AVDD (3V3A) | supply relation | **no** | - | - | no |
| U7 TLV172 (10V) input on U1 CP; output into U10 VTUNE (R7) | 10V vs 5V (CP) and 3V0 RF (VCO VCC) | **no** | - | - | no |
| FPGA into U29 ENBL (5VF), into U14 PA_EN (5V via FB4) | logic state only (P30), not voltage vs supply | state: by hand; pin limits: **no** | hand | - | P30 only |
| U33 FT2232H, U32, U40 flash, U6 FPGA_CLK | all on 3V3D (same rail as VCCO) | USB back-power by hand (P28), flash vs TPOR by hand | hand | none | yes (8.1) |
| U33 internal 1V8 (FB12/FB14, VPHY/VPLL) | derived from 3V3D | no (same domain, low risk) | - | - | no |
| Brown-out / fast cycling | U50/U51 vs DS181 retention | yes | hand | test | yes |
| Monotonic ramp (UG470) | all FPGA rails | only "true by construction" (ideal bucks) plus hand dip bound | hand | - | yes, stated as a model limit |

### A.3 Core circuits not simulated although simulation is feasible

1. **ADF4158 interface (U1 against the FPGA and U6).** At removal, 3V3D stays up to 0.95 V above 3V3A (slow corner, sim/traces.json `u17s_u18s_ldos_if0_ti_none`, t = 151.85 ms: 3V3D 2.54 V, 3V3A 1.60 V). Any FPGA output held high, and U6 CLK1 on REFIN, then sits about 0.6 V over AVDD + 0.3 V. At power-up, 3V3A is up at 5 to 30 ms and 3V3D only at 58 to 129 ms (same file). If MUXOUT drives high in that window it back-feeds bank 35 against DS181's VIN limit (VCCO + 0.55 V). The tree model already has both rails. Adding clamp diodes on U1's five inputs and on one FPGA input, exactly as for U8, plus the ADF4158 absolute-maximum rows in limits.py, is **small** work. It adds a verdict on an interface of the same class as the headline U8 item. The fixes may also need to grow (series resistors, or the 3V3A enable order).
2. **The other cross-rail pins: U1 VP against AVDD, U7 input against 10V, VTUNE against the VCO's VCC, ENBL against 5VF, PA_EN against PA VCC.** All these rails are already in the tree run (V(v5v), V(v10), V(v3v0r) are saved). This is **small**: add sheet limits and post-process the saved waveforms. It turns "simulated, not judged" into verdicts for every rail.
3. **LMR51420 bucks with inductor and loop.** The TI model is encrypted, as the deck says. An LTspice averaged buck (L5 to L7 33 uH, the real output capacitors, a type-II loop and the soft-start ramp) is **medium** work. It would replace the "monotonic by construction" statement and the hand-bounded 3V8 dip at U25's start with a simulated result. It would also show how each buck behaves in dropout while 12 V falls, which sets the removal order (P25) that the report now takes from ideal sources.
4. **FPGA OE/SHDN as driven outputs at removal.** The model uses 10 kohm pull-ups to 3V3D (the PUDC_B pull-up, 3.3 V / 330 uA). After configuration these are push-pull outputs. If firmware holds one high, the clamp current is mA-level, not "well under 1 mA" (the test_stored_runs_pin_over_voltage claim). This is **small**: one more variant with a 30 to 50 ohm driver.
5. **TPS7A4901 feed-forward capacitor C309.** C309 is omitted from the U21 model. The effect on start-up is low and the 10V rail is not judged at all. This is **small**.
6. Not feasible without the bench or a vendor: U25 start-up spread (ST publishes one typical curve), LTC2292 clamp I-V, LD39200 ADJ protection diode. The report states each of these correctly.

### A.4 On the board in this subject and never mentioned

- The ADF4158 (U1) cross-domain pins in both directions (CE, DATA, LE, TXDATA, CLK, REFIN, MUXOUT). P30 names U1 CE only for its logic state during configuration.
- U1 VP (5V) against AVDD (3V3A), and the TLV172 (U7, 10V) input and output relative to the 5V and 3V0 RF rails.
- The 5V, 5VF, 3V0 RF and 10V rails have no sequencing verdict anywhere. In the deck they appear only as boxes in the system picture.
- PA_EN and MIX_ENBL against their parts' supplies at removal. Only their logic state during configuration is covered (P30).

## B. Order of the report

Writeup headings in order: 1 Summary; 1.1 Every check against its limit; 2 How it was checked; 2.1 The simulated circuits and their schematics; 3 Start-up of each regulator; 4 Power-up of the whole tree; 5 The pins of the converter; 6 The three ported fixes; 7 Options for the bypass capacitors; 8 Earlier numbers that change, and findings; 8.1 Further checks the audit added; 9 What this report does not cover; 10 How to reproduce.

Deck slide titles in order (main section): "Purpose and scope of the sequencing review", "How it was checked", "System picture: the enable chain as built", "System picture: timing at power-up", "System picture: timing at 12 V removal", three "Corners" slides, "Methods", then Start-up (4 slides), Timing (4), Whole tree (4), Fixes (4), Bypass options (4), Added checks (4), "Results and decisions", "Bottom line: 4 gaps, 2 marginal, 3 to decide", "Bottom line (2 of 2)", Decisions (3), item slides, "Risks and actions", Backup ("Every check against its limit (1 of 2)" ...).

Verdict: **partly whole-board first.** The system picture and the two timing diagrams come before any deep dive, and that is right. But:
- No slide or table gives every rail and interface a status. "Every check against its limit" (writeup 1.1, deck Backup) has 17 rows (figures.py `checks()`). All 17 are FPGA-rail, U51, U8-pin or ADJ checks. The rails 5V, 5VF, 3V0 RF, 10V and 3V3A, and the U1, U29 and U14 interfaces, have no row, so the reader cannot see that they were never judged.
- In the deck the check table is in Backup. It should sit right after the system picture.
- The Methods order runs from a single regulator (Start-up) to the whole tree. It should run the whole tree first, then the deep dives (start-up of U23 and U25, U51 margin, U8 pins, fixes, options).
- The writeup does the same: s.3 (one regulator) comes before s.4 (the whole tree).

To add or reorder: (1) a "Coverage" table and slide right after "How it was checked". It needs one row per rail (12V, 10V, 5V6, 5V, 5VF, 3V8, 3V0 RF, 3V0 ADC, 3V3A, 1V0, 1V8, 3V3D) with its regulator, enable source, model type and validation, the interfaces it drives into other rails, and a status (Meets / Gap / Not checked) at power-up and at removal; (2) move "Every check against its limit" from Backup to just after the system picture; (3) put Whole tree first among the Methods and in the writeup.

## C. Correctness and stability of the numbers

### C.1 Headline numbers by hand

| Number | Stated | Hand | Result |
|---|---|---|---|
| U23 tau typ (R45 x C97) | 23.45 ms (facts `hand_base_u23_tau_typ_ms`) | 49.9k x 470n = 23.45 ms | reproduces |
| 1V8 t90 typ to 1.62 V | 42.9 ms (`u23_t90_typ_ms`) | Vf = 0.5 (1 + 49.9/18.7) = 1.834 V; 23.45 x ln(1.334/0.214) = 42.9 ms | reproduces |
| 1V8 slow ramp | 60.8 ms sim, 60.3 hand, "22 % over" (`ramp_1v8_none_hi_ms`, `ramp_1v8_none_over_pct`) | slow corner of sim/startup_inputs.json (R1 48.76k, R2 19.13k, VREF 0.49, IADJ -100 nA, C 517 nF): Vf 1.734 V, 25.21 ms x ln(1.234/0.114) = 60.3 ms | reproduces; but see C.2 |
| 3V3D ramp | 0.143 to 0.149 ms (`ramp_3v3d_none_*`) | 61.5 us x ln(0.99/0.10) = 0.141 ms (tau fitted to Fig. 23, 34.5 us + 61.5 us x ln 10 = 0.176 ms ~ 0.18 ms) | reproduces, but from the same fit |
| U51 release vs lowest 1V8 | 1.737 V vs 1.734 V, -3.5 mV (`u51_release_max_v`, `v1v8_final_min_local_worst_v`) | 1.67 x 1.015 x 1.025 = 1.7374 V; 0.49 (1 + 48.76/19.13) - 100 nA x 48.76k = 1.734 V | reproduces |
| U8 analog pins 0.51 V over at power-up | `port_none_analog_up_margin_v` -0.507 V | depends on assumed diode Is/Rs and on how far 3V0 is lifted by the clamp current into Ravdd 38.5 ohm; not reproduced to the digit | inputs stated, but assumed |

### C.2 How the worst cases are built (fault patterns)

- **Stacked independent extremes, not called that.** The slow 1V8 corner sets R1 -1 % and R2 +1 %. It also gives them TCRs of opposite sign at 155 C (R1 -1.3 %, R2 +1.3 %), although they are the same 0402WGF type beside each other. On top come VREF -2 %, IADJ at 100 nA in the lowering direction and C97 at +10 %. The sign search (startup.py) maximises over every combination, which is correct as a bound, but nowhere is it called a stack of independent extremes. With TCRs that track, my hand search gives 56.0 ms. At 25 C it gives 55.3 ms (11 % over).
- **The threshold reading drives the size of the gap.** The ramp is measured to 90 % of nominal (1.62 V). The slow corner has the lowest final value (1.734 V), so the time is taken deep in the exponential tail. Measured to 90 % of the rail's own final value, the same corner gives 49.7 ms (inside), and the worst over all corners is 52.7 ms (5 % over; my hand search, R1 max, C max). The gap verdict (P3) holds under every reading I tried: 52 to 60 ms, all above 50 ms. "22 % over" is the most pessimistic reading, presented as the only one. The writeup should give the range and say which DS181 Table 7 reading it uses.
- **A dominant worst-case factor sits in no corner table: the local temperature.** startup_inputs.json gives R45 a local temperature of 144.5 C typical and 218.8 C worst (clamped to 155 C), and C97 220.1 C, out of its 85 C rating (from analysis/31_power/local_temperature.csv). These inputs decide P26: the U51 margin is +17.8 mV at ambient, -1.0 mV at local typical and -3.5 mV at local worst (`u51_margin_*`). "3V3D never comes up in 4 of 48 cases" exists only because of them. The deck's item slide does show all three margins, which is good. But a 0402 divider resistor at 145 C on a typical board is a thermal alarm in its own right. The sequencing headline is built on it without questioning it.
- **Stated uncertainty smaller than the real spread.** P23 (3V3D ramp) is called a Gap "at every corner" with 0.143 to 0.149 ms. No corner varies U25's start-up: Figure 23 is one typical curve and ISC is typical only. The true spread is unknown and could easily be larger than the 0.06 ms that separates 0.14 ms from the 0.2 ms limit. The writeup says "typical only", but the status should be "Gap at typical; spread not known". Likewise the U51 margin's "+-4.9 mV" is the IADJ term at its typical 100 nA. IADJ has no published maximum, so the uncertainty is not bounded.
- **A result compared with a reference but worded as a limit.** This is handled well for the LTC2292 100 mA (Note 3), which is typed as a latch-up test. But tests/test_sequencing.py `test_stored_runs_pin_over_voltage_matches_the_diode_drop` still asserts `all(p["i_ok"] ...)` against that 100 mA, so the code still judges against it while the writeup says it judges nothing. Minor, but it contradicts audit item A8.
- **Factors at different corners: none found.** The order, ramp and pin checks are each taken over the same case set.
- **Worst in the wrong direction: none found for the ramps.** The minimum-capacitor fast corner (145 nF, a bounded DC-bias loss) is stated as a bound.
- **Prose against data:** spot checks of the writeup numbers (1.737, 1.734, -3.5, 4.9 mV, 4.2 ms, 0.51 V, 60.8 ms) match sim/facts.json. Most prose numbers are fact placeholders, and a test searches the deck code for typed-in numbers. Good.

### C.3 How much the headline numbers moved between rounds (directive Log, 2026-12-09 audit A1 to A9)

| Number | First pass (step 4 to 7) | After audit | Cause |
|---|---|---|---|
| 1V8 slow ramp | 52.0 ms, 4 % over | 60.8 ms, 22 % over | worst-case construction: VREF +-2 % "was never applied"; corner taken as R1 max instead of searched over every sign; 155 C resistors |
| 1V8 fast t90 | 0.08 ms in sim (34.7 by hand) | 11.1 ms | input error: a capacitor with no DC-bias curve counted as 0 uF |
| 3V3D ramp | 0.08 to 0.25 ms | 0.143 to 0.149 ms | model error: corners scaled from an invented 0.1 / 0.3 ms instead of the only datasheet figure (Fig. 23) |
| U51 margin | not computed (audit expected +19 to +35 mV) | -3.5 mV, 3V3D never up in 4 cases (new P26) | missing check plus VREF tolerance |
| Removal order (P25) | 40 cases; 1V8 after 1V0 by 4.9 ms; 3V3D by 3.6 ms | 48 cases; 4.2 / 3.0 ms | corner set (mixed corners, Dmax in the buck) |
| C97 maximum | 594.6 nF | 517 nF | input error (class +15 % added on tolerance) |
| ADJ pins (P27) | absent | -0.57 to -0.65 V | missing check |
| LTC2292 100 mA | judged as a clamp limit | latch-up test, judges nothing | wording / limit type |
| "LTspice read the .asc back" | stated in the step 7 Log | was false; done in the audit | wrong process claim |

Every move came from worst-case construction or a missing input, not from simulator noise. What would have caught them before the review: (1) a datasheet-tolerance checklist per part (VREF +-2 % was on the sheet); (2) a coverage table, which would have shown U51's release margin and the ADJ pins as empty rows; (3) a rule that a missing curve gives a bounded figure, never 0; (4) no corner value that is not traceable to a datasheet figure.

### C.4 Second methods

- 1V8 ramp: the hand equation in tests matches LTspice. But the LTspice LD39ADJ is the same RC mechanism written as a behavioural source, so the agreement is not independent. The independent anchor is Figure 24 (typical, one curve), and it agrees. Adequate.
- 3V3D ramp: hand and sim both come from the Figure 23 fit. There is no independent check, and no spread.
- U51 margin: analytic (timing.py) and a hand test, with the tree sim showing the consequence. Same inputs throughout. Adequate as arithmetic; the inputs are the issue (C.2).
- U8 pin over-voltage: no second method. The test checks only a loose 0.3 to 0.5 V band, and the magnitude rests on assumed diodes. The writeup says so.
- Removal order: tree sim only, with ideal bucks. There is an analytic fall estimate in timing.py, but no test compares the 4.2 ms against a hand C x V / I.
- Bucks and U21 start-up: datasheet equation only, with no waveform comparison.

## Recommended fixes

1. **High.** Add the ADF4158 (U1) interface to the tree model and the verdicts: clamps on CE, DATA, LE, TXDATA, CLK and REFIN against 3V3A, and on the MUXOUT-to-bank-35 path against 3V3D, with the ADF4158 and DS181 absolute maxima in limits.py. Check whether the three fixes (N4 to N6) need extending, for example series resistors or 3V3A enabled from 3V3D. The stored traces already show 3V3D 0.95 V above 3V3A at removal. Effort: small.
2. **High.** Restate P26 (U51 release, 3V3D never up) and the size of P3: show the ambient, local-typical and local-worst rows side by side as the main result, not only on the item slide. Tie the verdict to a check of whether 145 to 219 C local temperatures for 0402 divider resistors are physical (raise it with analysis/31_power). Use tracking TCRs for same-type adjacent resistors, or call the opposite-sign stack a stack. Effort: small (wording and one extra corner) plus a thermal question to ana-01.
3. **Medium.** Judge every simulated rail. Add verdicts for 5V/5VF (U1 VP against AVDD, mixer ENBL, PA_EN against PA VCC), 10V (TLV172 input against CP, output against VTUNE and the VCO VCC on 3V0 RF) and 3V0 RF, at power-up and at removal, from the waveforms already saved. Effort: small.
4. **Medium.** Add a whole-board coverage table and slide right after "How it was checked". Move "Every check against its limit" out of Backup. Put Whole tree first among the Methods (B). Effort: small.
5. **Medium.** Give the 1V8 ramp as a range over the Table 7 readings: 90 % of nominal 60.3 ms; 90 % of final 52.7 ms; 25 C 55.3 ms. Name the reading used. The gap holds in all of them. Effort: small.
6. **Medium.** P23 (3V3D ramp) status: "Gap at the typical curve; spread unknown". Keep the bench check as the closing action. Do not say "every corner" when no corner varies U25. Effort: small.
7. **Medium.** Replace the ideal bucks with an LTspice averaged buck model (L5 to L7, output capacitors, loop, soft start, dropout). This simulates monotonicity, the 3V8 dip and the removal order instead of having them true by construction. Effort: medium.
8. **Low.** Add a variant with OE/SHDN as driven FPGA outputs at removal, not 10 kohm pull-ups, and fix the test claim "well under 1 mA". Effort: small.
9. **Low.** Remove the `i_ok` assertion against the 100 mA latch-up figure from test_stored_runs_pin_over_voltage_matches_the_diode_drop, so the test agrees with A8. Effort: small.
10. **Low.** Add C309 to the U21 model, or state that it is omitted. Effort: small.

## What the next analyses should do differently

- Start from the netlist: list every net that joins two parts on different supplies, and give each one a power-up and a removal verdict. The U8 interface was found this way. The U1 interface, which is identical in kind, was not, because the list was built from known concerns instead of from the netlist.
- "Simulated" is not "evaluated": every rail in a simulation gets a verdict row, or a row that says "not judged" and why.
- Write a tolerance checklist per part from its sheet (reference voltage, adjust current, thresholds, hysteresis, delays) before building corners. VREF +-2 % was missed for a whole round.
- When a worst case stacks independent extremes, or uses opposite-sign TCRs on matched parts, say so in the table, and give the realistic corner beside it.
- When a corner input looks unphysical, for example a 145 C typical resistor, question it before building a headline on it.
- When a limit can be read two ways (90 % of nominal or of final), give both, and state which one decides.
- Do not call a model spread an uncertainty when the dominant parameter is not varied (U25's start-up, IADJ with no maximum).
- Check each behavioural model against a datasheet waveform that was not used to fit it. If the only waveform was used for the fit, say "fitted, not validated".
