---
title: "Power sequencing of the FMCW3 2-RX radar board: start-up of every rail, power-up and 12 V removal, and the three ported fixes"
---

# Survey

The survey comes first (`docs/goals/analysis.md`, "Survey first, then deep dives"): every supply rail, every regulator with
its enable, power-good, soft-start and divider network, every part with a pin on a rail and every signal net of those
parts, read from the netlist, in one row of `coverage.yaml`, each with its method, its typical and worst result with the
corner, its limit or reference and its status. {{fact:survey_parts}} parts and {{fact:survey_nets}} nets are in
{{fact:survey_rows}} rows; {{fact:survey_excluded}} items are excluded (ground test points, parts not fitted, no-connect
pins, the nets of unpowered parts and the AC-coupled RF paths). {{fact:survey_simulated}} rows are simulated,
{{fact:survey_behavioural}} behavioural, {{fact:survey_calculated}} calculated, {{fact:survey_datasheet}} judged from the
datasheet and {{fact:survey_not_evaluated}} not evaluated; {{fact:survey_flagged}} rows are flagged.

The numbers come from `survey.py`: the tree model of section 4 (the whole board, three bucks, seven linear regulators, two
supervisors, twelve rails) over {{fact:survey_cases}} cases (typical; the eight power corners at 0 to 70 C ambient, at the
local temperature typical and at the local temperature worst, U39 as both models; the slow fall of a wall-switched
adapter), every rail's ramp, overshoot and fall, and for every pair of rails the netlist joins by a signal net the largest
difference at power-up and after 12 V removal against the receiver's limit. A row's worst is over the typical, ambient and
local-typical cases; the local-worst case puts the LD39200 dividers above their 155 C rating, so a result found only there
is shown beside the row (table below), not as its worst. The start-up of analysis 31's own buck model (L, C and the fitted
loop) and its U21 model were run here as anchors: the bucks ramp as the tree's within 0.01 ms at every soft start and rise
monotonically. One start-up model per part (the audit fix): the tree's typical buck takes the sheet's typical soft start,
4.0 ms, the value Figure 9-4 is drawn at, and ramps 10 % to 90 % in {{fact:sv_buck_typ_ms}} ms against the figure's
{{fact:sv_buck_fig_ms}} +- {{fact:sv_buck_fig_err_ms}} ms (it used the minimum, 3.2 ms, before); U21 follows an exponential
reference fitted to Figure 20 (tau {{fact:sv_u21_tau_ms}} ms at 10 nF, {{fact:sv_u21_rms_mv}} mV rms over the figure's points;
fitted, not validated, since the figure is the only start-up curve). Figure 20 is drawn with FB on OUT, no divider and no
feed-forward capacitor, so the model is compared with it at those conditions: {{fact:sv_u21_model_fig_ms}} ms 10 % to 90 %
against the figure's {{fact:sv_u21_fig_ms}} ms (equation 1's linear 14 ms gave 11.2 ms before). The board's 10V has R306,
R307 and C309 (10 nF across R306), which lag it: the tree, with all three, ramps in {{fact:sv_u21_tree_ms}} ms against
{{fact:sv_u21_m31_ms}} ms for analysis 31's U21 model, so the two analyses share one U21 start-up model.

{{table:coverage_counts.csv}}

{{table:coverage_excluded.csv}}

{{table:coverage.csv}}

## What the survey flags

{{table:coverage_flags.csv}}

## The worst case beside the local temperature

{{table:survey_cols.csv}}

## The corner table

Every worst-case factor and every placeholder of the survey, with its range and its source.

{{table:survey_corners.csv}}

## Deep dives, by root cause

Every flagged row has a deep dive or a finding that names what settles it. Grouped by root cause, as the deck's bottom line:

- Ramp times. 1V8 (P3; section 3 and 7): DS181 Table 7 read 1 % to 90 % of nominal, {{fact:sv_t7_1v8_typ_ms}} ms typical,
  {{fact:sv_t7_1v8_amb_ms}} ms worst at 0 to 70 C and {{fact:sv_t7_1v8_lt_ms}} ms at the local typical temperature
  ({{fact:sv_t7_1v8_lw_ms}} ms at the local worst, where the dividers are above their rating: not a headline). 3V3D (P23;
  rows rail_3v3d, u25_current): Figure 23's typical curve, no spread on the sheet. U21's soft start (row u21_softstart): the
  model gap is closed by the Figure 20 fit above, and C309 is in the model (it agrees with analysis 31's).
- Cross-rail interfaces at 12 V removal. The FPGA's rails fall in the wrong order (P25). 5V and 3V3A fall before 3V3D, so
  the FPGA and U6 keep driving the ADF4158: its logic inputs and REFIN reach {{fact:sv_adf_worst_v}} V over AVDD,
  {{fact:sv_adf_over_v}} V past VDD + 0.3 V for {{fact:sv_adf_ms}} ms (rows i_fpga_adf, i_adf_refin, u6_clocks; P37); with a
  wall-switched adapter 3V3A stays {{fact:sv_vp_worst_v}} V above VP, {{fact:sv_vp_over_v}} V past the sheet's VP-to-VDD
  -0.3 V (row u1_vp; P38); PA_EN stays {{fact:sv_pa_worst_v}} V above the PA's supply (rows u14_pa_en, i_pa_en; P41; the sheet
  gives only a recommended limit). OVDD above VDD of the converter is P29.
- Regulator pins. The ADJ pins at removal (P27). U21's output stays {{fact:sv_u21_worst_v}} V above its input
  ({{fact:sv_u21_typ_v}} V typical) against the sheet's OUT-to-IN +0.3 V (p5); the sheet states no reverse current and draws
  no body diode (p12), so the model of record has none; with an assumed body diode the output is held
  {{fact:sv_body_v}} V above the input; the current into 12 V peaks at {{fact:sv_body_ma}} mA ({{fact:sv_body_ma_case}}) and the charge is
  largest, {{fact:sv_body_uc}} uC, in another case ({{fact:sv_body_uc_case}}) (row u21_reverse; P39, options for you, among them a reverse diode). U51's release margin (P26).
- ADC pins. N4 to N6, P24, P32 (sections 5 and 6).
- Other. MUXOUT into FPGA input K3 before VCCO at power-up: {{fact:sv_mux_worst_v}} V over VCCO if MUXOUT starts high; the
  sheet gives no register default (p12, p25), so the row is judged at the worse state and a bench reading settles it (row
  i_adf_muxout; P40). VTUNE: the steady 10V at its worst set point at the rated temperature, with the ripple bound, is {{fact:sv_v10_worst_v}} V against the HMC431's 11 V
  (row u10_vtune, Marginal; steady state, not a start-up effect; deep dive in tests/test_sequencing_survey.py). USB back-power (P28), the plug-in current (P31), VCM (P24).

# 1. Summary

This report checks how the rails of the 2-RX board (`kicad/`) come up and go down: the start-up time of each regulator with
its bypass capacitor, the order and ramp time of the three FPGA rails against the Artix-7 datasheet (DS181), the two
supervisors, and what the eleven driven pins of the LTC2292 (U8: four analog inputs, two clocks, MUX, two output enables and two shutdowns) see while its supply 3V0 is down. The model reads the part values and nets of today's
netlist; each check gives its typical value and its worst case over {{fact:n_cases}} corner cases ({{fact:n_cases_fix}} for each fix set) against a limit with its datasheet
page. The 1-RX board is shelved and is not covered. Nothing under `kicad/` was changed: the three fixes are sized and simulated, not applied, and each is a row
for the first change list of ana-09.

**The answer.** The order at power-up is right in every case where all three FPGA rails come up, and the supervisors hold it.
Three headline values are taken at the parts' rated temperature (the local typical board; a result that exists only above a
part's rating is reported as such and is never a headline): the 1V8 ramp is {{fact:ramp_1v8_hi}} ms worst, {{fact:ramp_1v8_over_pct}} %
over the 50 ms limit ({{fact:ramp_1v8_typ}} ms typical, {{fact:ramp_1v8_amb}} ms at 0 to 70 C ambient; {{fact:ramp_1v8_lw}} ms only on the
local-worst board, where the dividers are above their rating); U51's release margin is {{fact:u51_lt_mv}} mV (Marginal;
{{fact:u51_typ_mv}} mV on the typical board at 25 C, {{fact:u51_amb_mv}} mV at 0 to 70 C ambient; {{fact:u51_lw_mv}} mV only on the local-worst
board); and 3V3D never comes up in {{fact:never_up}} of the {{fact:n_cases}} cases of the main set, all of them local-worst cases (the main set is run on the local-worst board, the dividers above their
rating), so none is a headline (P26).

The deck's bottom line has {{fact:bl_rows}} rows by root cause: {{fact:bl_gap}} gaps, {{fact:bl_marg}} marginal, {{fact:bl_dec}} for your decision;
waiting for data: {{fact:bl_notyet}}, meeting their limit: {{fact:bl_meets}}. Every status follows from its number.

- Ramp: {{fact:bl_ramp}}.
- Removal: {{fact:bl_removal}}.
- Regulator: {{fact:bl_regulator}}.
- ADC: {{fact:bl_adc}}.
- Other: {{fact:bl_other}}.

The survey's cross-rail interfaces are the new findings P37 to P41: the ADF4158's logic inputs and REFIN {{fact:sv_adf_worst_v}} V over its
AVDD at removal (P37), its VP {{fact:sv_vp_worst_v}} V below AVDD with a wall-switched adapter (P38), U21's output {{fact:sv_u21_worst_v}} V above its
input (P39: with an assumed body diode the current into 12 V peaks at {{fact:sv_body_ma}} mA in the case of {{fact:sv_body_ma_case}}), MUXOUT {{fact:sv_mux_worst_v}} V over VCCO at
power-up if it starts high (P40) and PA_EN {{fact:sv_pa_worst_v}} V above the PA's supply (P41). Each states only the voltage it judges and its sheet's limit.

- **1V8 ramp.** With the 470 nF bypass capacitor C97 the 1V8 rail needs {{fact:ramp_1v8_lo_bound}} to {{fact:ramp_1v8_hi}} ms from 1 % to 90 %; DS181 Table 7
  allows {{fact:win_lo}} to {{fact:win_hi}} ms. The slow end is {{fact:ramp_1v8_over_pct}} % over (finding P3 confirmed). By hand, at the rated temperature, the time constant is
  {{fact:tau_u23}} ms (fast / typical / slow) and 90 % comes at {{fact:t90_hand_fast}} / {{fact:t90_hand_typ}} / {{fact:t90_hand_slow}} ms. The earlier report assumed 0.1 to 0.3 ms. C97 at 100 nF gives {{fact:c97_ramp_lo}} to
  {{fact:c97_ramp_hi}} ms; C96 and C99 at 100 nF change nothing for the FPGA.
- **3V3D ramp.** U25 has no bypass capacitor and rises in {{fact:ramp_3v3d_lo}} to {{fact:ramp_3v3d_hi}} ms, under the {{fact:win_lo}} ms minimum at every corner (P23, new). 1V0 takes {{fact:ramp_1v0}} ms, inside.
- **Order.** 1V0, 1V8, 3V3D in {{fact:order_up_ok}} of the {{fact:n_all_up}} cases where every rail came up, with gaps of at least {{fact:gap_1v0_1v8_min}} and {{fact:gap_1v8_3v3d_min}} ms; in the other
  {{fact:never_up}} of the {{fact:n_cases}} cases 3V3D never comes up, because U51 does not release at the lowest final 1V8 on the local-worst board, above the dividers' rating (P26). VCCO minus VCCAUX peaks at
  {{fact:vcco_max}} V against {{fact:vcco_lim}} V. At 12 V removal the rails fall in the wrong order in {{fact:n_off_bad}} of {{fact:n_cases}} cases: 1V8 follows 1V0 in {{fact:n_off_1v8}} of {{fact:n_both_1v8}}, by up to {{fact:off_1v8_1v0}} ms,
  and 3V3D follows 1V0 in {{fact:n_off_3v3d}} of the {{fact:n_both_3v3d}} cases where it came up, by up to {{fact:off_3v3d_1v0}} ms (P25, new).
- **Converter pins.** As built the analog inputs go {{fact:ain_up_over}} V over VDD + 0.3 V at power-up for {{fact:ain_up_ms}} ms and {{fact:ain_dn_over}} V at removal; CLK goes
  {{fact:clk_dn_over}} V and OE and SHDN {{fact:ctl_dn_over}} V over at removal. The voltage limit is an absolute maximum and decides the verdict. No pin has a continuous clamp-current
  rating: the {{fact:clamp_lim_ma}} mA of Note 3 is a latch-up test (the part did not latch up at it), so the analog clamp current ({{fact:ain_up_ma}} mA) is not judged against it, and its size rests on an assumed
  internal diode (P24, your decision).
- **The three fixes** (N4 to N6, not applied): the clock divider keeps CLK {{fact:clk_2_f3a}} V inside at +-2 % supplies; the five clamp diodes cut the analog clamp current to
  under 0.001 mA and leave the pins a diode drop over at removal; the enables from 3V0 start 3V3A {{fact:en_start_en}} ms after 3V0 instead of before it. With all three the
  analog pins are {{fact:all_ain_up}} V inside at power-up but still over at removal (margin {{fact:all_ain_dn}} V): the fixes do not close the item. The spread of the clamp
  diodes spans the limit, so what is left is Marginal and is a decision of its own.

**Decisions asked of you** (the deck's decision table, one gate each): the enables from 3V0; the five clamp diodes; accepting the diode drop
they leave or asking Analog Devices; the clock divider; a clamp-current criterion for the converter's pins (10 mA is proposed; the sheet rates none);
C97 at 100 nF; how U51 is made to release at the lowest 1V8; clamping the ADJ pins; accepting the 3V3D ramp; accepting the order at removal;
the PLL and PA pins at removal (P37, P38, P41); U21's reverse path (P39); MUXOUT's state before programming (P40).
Each has its options in section 8 and in `docs/findings.md`.

## 1.1 Every check against its limit

{{fact:n_checks}} checks: {{fact:n_checks_gap}} gaps, {{fact:n_checks_meets}} meet their limit, {{fact:n_checks_decide}} need a criterion from you and {{fact:n_checks_info}} are information or not yet checked.
Gap: outside the limit at the worst case. Meets: inside it. Decision needed: the sheet gives no rating to judge against. The type of each limit (absolute maximum, recommended operating,
latch-up test, characteristic) is in the table of section 2.

{{table:checks.csv}}

# 2. How it was checked

Each model is a script of `analysis/32_sequencing` that reads the netlist of `kicad/fmcw3.kicad_sch` (exported headless with `kicad-cli`); a test stops the build when a refdes, value or net a model
depends on differs from the netlist. Limits are written first in `limits.py` with the datasheet and page, and the runs are judged against them. Six evaluations, the six Methods of the deck:

1. Start-up of each regulator (Method 1). The adjustable LD39200 (U22, U23, U24) charges its bypass capacitor through the top divider resistor, so its output is an RC rise to
   Vf = 0.5 V (1 + R1 / R2) and reaches a voltage V at t = tau ln((Vf - 0.5 V) / (Vf - V)), tau = R1 x CBYP. This is worked by hand in `tests/test_sequencing.py` and compared with the simulation and with the
   datasheet's Figure 24.
2. Timing (Method 2): the supervisors' releases, U51's release against the lowest final 1V8 and the 3V3D ramp, by the datasheet equations in an analytic engine run before the simulator.
3. The whole tree (Method 3): three bucks, seven regulators, two supervisors, the IF amplifier, the clock and the eleven driven pins of U8, as one LTspice transient for power-up and for 12 V removal.
4. The three ported fixes (Method 4), each on the same corner set with and without it.
5. The bypass-capacitor options (Method 5).
6. The checks the audit added (Method 6, section 8.1).

The input is one 12 V level, applied in 1.0 ms and removed at once (no adapter figure is on file; the validity range of the model). The worst case is over the soft-start and regulator corners, the tolerance, class and DC bias of the capacitors (derated at the local temperature of each part), the supervisor
delay ends (12 to 28 ms), the IF amplifier on and at full scale, and whether a regulator output can sink current. The clamp diodes inside the LTC2292 are not in a datasheet: Note 3 says the pins
"will be clamped by internal diodes" and gives no current against voltage, so the runs use a weak, a typical and a strong diode of assumed Is and Rs and the worst of them decides. The size of each
over-voltage and clamp current therefore rests on that assumption; that the voltage limit is exceeded holds for all three.

{{table:limits_used.csv}}

Uncertainties. The fast end of the 1V8 ramp ({{fact:ramp_1v8_lo_bound}} ms) is a bound: the 0402 470 nF capacitor has no DC-bias curve on file, so its capacitance at 1.8 V is bounded rather than known; the figure only matters
because it is inside the window either way (it would fail only if C97 kept under {{fact:c_min_for_02}} nF). The 3V3D ramp ({{fact:ramp_3v3d_lo}} to {{fact:ramp_3v3d_hi}} ms) is set by U25's own start-up (Figure 23, typical only: the sheet gives no spread).
The current limit binds only briefly at the start: Figure 23's curve is steepest there and asks {{fact:r3v3d_icap}} A of the {{fact:r3v3d_c_typ}} uF rail against {{fact:r3v3d_iavail}} A available
(ISC {{fact:isc}} A typical less the load), so the output lags the curve for {{fact:r3v3d_tilim}} ms ({{fact:r3v3d_tilim_max}} ms at the largest capacitance) and the 1 % to 90 % time is the same as with no limit
({{fact:r3v3d_noilim}} ms by hand). ISC and Figure 23 are both typical only: a lower real ISC lengthens the ramp, and only the bench shows the real one.

## 2.1 The simulated circuits and their schematics

Every simulated circuit has a netlist (`.cir`) and an LTspice schematic (`.asc`) that describe the same circuit, shown two ways. A Python re-reader of the `.asc` joins pins and net labels as LTspice does,
and `tests/test_sequencing.py` compares its result with the `.cir` element by element and node by node. LTspice itself then read each committed `.asc` and wrote its netlist (`circuits.py --ltspice`, 2026-12-09):
all nine equal their `.cir` in every element, node and value, once LTspice's own naming (`X§` before a subcircuit instance, `µ` for `u`) is normalised (`sim/ltspice_readback.json`, which the test checks against
the files). Until then only the re-reader had been run; the step 7 note of the directive's Log that LTspice had read the schematics back was wrong. Nine circuits are committed: the tree as built, with F3a and F4e, with all three fixes; U22, U23, U24 and U21 each alone; and the datasheet's Figures 23 and 24. The other runs are these circuits with other element values (corners, options, fix variants). The model part names are tied to the refdes of the KiCad schematic:

{{table:model_parts.csv}}

![The power sheet of the 2-RX schematic, with U23, R45, R46 and C97 boxed](build/m_sch_m1.png){width=90%}

# 3. Start-up of each regulator

![The start-up calculation of the 1V8 regulator: inputs, equations and values used](build/m_calc_startup.png){width=90%}

The three adjustable regulators, by hand against the simulation (typical corner within 1 ms; the table gives the hand values):

{{table:bypass.csv}}

![The 1V8 rise at the fast, typical and slow corner against the ramp limit](build/rise.png){width=80%}

![The anchor: the start-up model against the datasheet's Figure 24](build/anchor.png){width=65%}

The model of Figure 24 reaches 90 % at {{fact:fig24_model}} ms; the figure gives {{fact:fig24_figure}} ms and the hand value is {{fact:fig24_hand}} ms ({{fact:fig24_rms_mv}} mV rms over the curve). The fixed U25 follows Figure 23: 90 % at {{fact:fig23_t90}} ms.

![Ramp time of each FPGA rail against the 0.2 to 50 ms window](build/ramps.png){width=65%}

# 4. Power-up of the whole tree

![The tree as built: the enable, power-good and supervisor chain, rail roles and loads; numbers are the rows of the deck's bottom line](build/system.png){width=100%}

![Time each FPGA rail reaches 90 %](build/order.png){width=85%}

![Timing at power-up: the rails at the slow power corner and the first milliseconds of the worst analog case, as built (solid) and with all three fixes (dashed); shaded where a pin is over its limit](build/timing_up.png){width=100%}

![Timing at 12 V removal: the rails and the driven pins of the ADC at the widest wrong order, as built and with all three fixes](build/timing_down.png){width=100%}

The 90 % points are 1V0 {{fact:t90_1v0}} ms, 1V8 {{fact:t90_1v8}} ms and 3V3D {{fact:t90_3v3d}} ms after 12 V. The two supervisors release {{fact:u50_lo}} to {{fact:u50_hi}} ms after their threshold, which is
what holds the order in the {{fact:n_all_up}} cases where every rail came up (in the other {{fact:never_up}} 3V3D never comes up, P26); VCCO minus VCCAUX stays at or under {{fact:vcco_max}} V, so the time limit of Table 7 is never reached.
At 12 V removal 1V0 falls first, the reverse of the sheet's recommendation: 1V8 follows it in {{fact:n_off_1v8}} of {{fact:n_both_1v8}} cases and 3V3D in {{fact:n_off_3v3d}} of the {{fact:n_both_3v3d}}
cases where it came up (a rail that never came up has no fall and is not counted). The sheet words the order as a recommendation to keep the I/Os 3-stated, not as a rating.

# 5. The pins of the converter

![Pin margin inside the limit, per fix set](build/pins.png){width=90%}

{{table:pins.csv}}

![Clamp current in an analog pin](build/clamp.png){width=65%}

As built, the analog pins are driven by the IF amplifier on 3V3A before 3V0 exists ({{fact:ain_up_over}} V over, {{fact:ain_up_ma}} mA for {{fact:ain_up_ms}} ms) and at removal 3V0 falls before 3V3A, 3V3D and the FPGA pins ({{fact:ain_dn_over}} V over,
{{fact:ain_dn_ma}} mA). The voltage limit (-0.3 V to VDD + 0.3 V, p.2, an absolute maximum) is exceeded and decides. Note 3 (p.5) reads: "When these pin voltages are taken below GND or above VDD, they will
be clamped by internal diodes. This product can handle input currents of greater than 100mA below GND or above VDD without latchup." That is a latch-up test figure, not a current the part may carry
in use, and no pin has such a rating; CLK carries {{fact:clk_dn_ma}} mA and OE and SHDN {{fact:ctl_dn_ma}} mA at removal, and Note 3 does not name them. The currents are reported, not judged, and their size rests on
the assumed diode. A clamp-current criterion is yours to set (finding P24; 10 mA, the FPGA's IIN of DS181 Table 2, is proposed, with no LTC2292 source).

# 6. The three ported fixes (N4, N5, N6)

Each is sized for the LTC2292, simulated over the same corner set with and without it, and is not applied. The parts are JLC numbers from the availability check of 2026-12-08.

{{table:fixes.csv}}

![CLK high level with and without the divider](build/clk.png){width=60%}

F3a, the clock divider: R15 68 ohm and R309 680 ohm to ground give a CLK high level of {{fact:clk_hand}} V by hand ({{fact:clk_hi_lo}} to {{fact:clk_hi_hi}} V in the simulation); the buffer drives {{fact:u6_ma}} mA; the pulse
stays {{fact:clk_pw}} ns against {{fact:clk_pw_lim}} ns. It is the only check with no margin at all as built ({{fact:clk_nom_before}} V nominal, {{fact:clk_2_before}} V at +-2 %). It does not help at removal.

F4e, five BAT54C to 3V0: the diodes carry up to {{fact:bat_dn_ma}} mA at removal against 200 mA, and the pins end a diode drop over the limit.
It does not close the item: over the spread of the diode models the leftover runs from just inside to well over the limit, so it is Marginal and a
decision of its own (accept, ask Analog Devices, or lower-drop clamps or a series resistor).

![What the three fixes leave over the limit at removal, for each end of the diode models](build/leftover.png){width=60%}

![Start of 3V3A against 3V0](build/en.png){width=60%}

The enables from 3V0 (R310 and R308 moved): 3V3A starts {{fact:en_start_en}} ms after 3V0 passes 0.5 V. 1V8 and 3V3D are held by the supervisors' delay and move by under 0.1 ms.

# 7. Options for the bypass capacitors

{{table:options.csv}}

![1V8 ramp for each option](build/options.png){width=60%}

Only C97 matters for the FPGA. C97 at 100 nF moves the noise-filter corner of the regulator's reference from {{fact:noise_u23_nom}} Hz to {{fact:noise_u23_opt}} Hz: the noise analysis checks it.

# 8. Earlier numbers that change, and findings

The 2-RX port of step 6 uses these statements of the change record (`docs/board-changes.md`, rx1-05, 1-RX AD9237 and no bypass capacitor). Each changes on the 2-RX; the record carries a dated correction note.

{{table:corrections.csv}}

Findings this analysis ends or raises:

{{table:findings.csv}}

Decisions, as in the deck's decision table (recommendations only): the enables from 3V0, the clamp diodes and the clock divider for the first change list
(recommended); the diode drop the fixes leave (ask the vendor, accept meanwhile); a criterion for the clamp current of the converter's pins (10 mA proposed;
none is rated); C97 at 100 nF (recommended); U51's release (check on the first boards); the ADJ pins (ask ST, add diodes if unclamped); accept the 3V3D
ramp and the removal order (recommended).

## 8.1 Further checks the audit added

Each is worked by hand in `uncovered.py` (checked again in `tests/test_sequencing.py`) or run on the tree model ({{fact:uc_cases}} cases, `uncovered.py --runs`, `sim/uncovered.json`).

- **USB plugged, 12 V absent** (P28). VBUS reaches U33 (FT2232H, powered from 3V3D only) through R82 4.7k with R83 10k to ground: {{fact:usb_vth}} V behind {{fact:usb_rth_k}} kohm (VBUS 4.75 to 5.25 V
  assumed). The CBUS pins are 5 V tolerant and the sheet states no clamp to VCCIO, so a path into 3V3D is not shown. If one exists, at most {{fact:usb_i_ma}} mA flows, and 3V3D (VCCO, with VCCAUX at 0 V) could pass 2.625 V
  only if all of 3V3D drew under {{fact:usb_load_ma}} mA. A meter on 3V3D with USB plugged and 12 V off settles it.
- **Brown-out and fast power cycling** (covered). U50 trips at {{fact:bo_u50}} V at the lowest, above VCCINT's data-retention level of 0.75 V (DS181 Table 2), and U51 at {{fact:bo_u51}} V, above VCCAUX's 1.5 V. So a dip deep
  enough to lose the configuration restarts the chain first. U50 then holds U23 off for at least 12 ms. In that time C97 discharges through R45 and R46 in parallel (time constant {{fact:bo_tau}} ms) to at most {{fact:bo_res}} V,
  which shortens the next 1V8 ramp by about {{fact:bo_short}} % (the shortest becomes {{fact:bo_ramp_lo}} ms, still far above 0.2 ms).
- **Monotonic ramp** (covered, with a model limit). UG470 asks that the supplies rise monotonically. In the model no FPGA rail falls back before 90 %, but the bucks are modelled as sources with no inductor or loop, so
  that is true by construction. By hand: when U25 starts 3V3D it draws about {{fact:dip_i}} A on average from 3V8, and L6 (33 uH) needs {{fact:dip_us}} us to slew to that current. A step to that current therefore dips 3V8 by at most
  {{fact:dip_v}} V on its smallest capacitance ({{fact:dip_c}} uF). 3V3D is still near 0 V at that moment, so no FPGA rail turns back; 3V0 and 3V3A see the brief dip. The buck's loop is not modelled, so this is a bound.
- **Flash and configuration timing** (covered). The flash (U40) and its select pull-up (R118) are on 3V3D. The flash is ready {{fact:flash_ready}} ms after 3V3D starts, against the FPGA's power-on reset of at least 10 ms
  (DS181 p.58): a margin of {{fact:flash_margin}} ms. INIT_B (R117) and PROGRAM_B (R112) pull up to the same rail.
- **The RF enables with PUDC_B low** (P30, to ana-07 step 3). R70 (0 ohm) is fitted and R69 is not (`parts/final_parts.csv`), so PUDC_B is low. That turns on the SelectIO pull-ups from the moment VCCO comes up until
  configuration ends (UG470 p.22). PA_EN holds at most {{fact:pa_en_v}} V (330 uA into R300 1k). The mixer's ENBL (U29) and the PLL's CE (U1) have no resistor, so both go high while the PLL makes no LO.
- **Inrush at 12 V plug-in** (P31). With no loss, the peak current is the square root of 2 x (the integral of Q dV) / L. The integral is {{fact:inrush_j}} mJ to 12.6 V on the input capacitors (their charge curves,
  `analysis/31_power`), so the peak is {{fact:inrush_a}} A at 0.5 / 1 / 2 uH. CON2 is rated 5 A continuous; no pulse rating for CON2 or FB11 is on file.
- **OVDD up while VDD is down** (P29). OVDD (3V3D) stays up while VDD (3V0) falls at 12 V removal: it is up to {{fact:ovdd_dn_max}} V above VDD, for up to {{fact:ovdd_dn_ms}} ms above 0.5 V, with or without the fixes. At power-up
  VDD leads OVDD by up to {{fact:vdd_up_max}} V. Running, OVDD sits {{fact:ovdd_steady}} V above VDD, which the recommended range allows (OVDD 0.5 to 3.6 V). The absolute maximum table is stated at OVDD = VDD and
  gives nothing for OVDD above VDD, so the sheet cannot judge this; a question to ADI decides it.
- **What the ported fixes add** (P32).
  - The BAT54C never back-powers U39: 3V0 stays at least {{fact:u39_back}} V inside 3V8 + 0.3 V (LP5907 absolute maximum).
  - Each diode adds up to 10 pF, which moves the differential input pole from {{fact:bat_fdm}} MHz. The distortion from that varying capacitance is for ana-04.
  - Hot leakage through the 49.9 ohm resistors gives about {{fact:bat_leak85}} mV at 85 C (2 LSB) and {{fact:bat_leak125}} mV at 125 C (Fig. 2, typical).
  - The CLK divider with the diode has an edge time constant of {{fact:bat_clk_rc}} ns against the 5 ns high time. Its jitter is for ana-06.
  - The enables from 3V0 make 3V3A, 1V8 and 3V3D depend on U39: a 3V0 fault turns off the FPGA rails. This is a consequence for you to weigh, not a benefit.
- **Two findings from part one of the audit.** U51's highest release level (1.737 V) sits 5.8 mV under the lowest final 1V8 at the local typical temperature (1.743 V), the record (P26). That margin is close to its 4.9 mV uncertainty from the
  unpublished ADJ current, so the result is Marginal, not a Gap. Only on the local-worst board, where the dividers sit above their rated temperature, does the margin become -3.5 mV (1.734 V), and there 3V3D may never come up. The ADJ pins of U22,
  U23 and U24 go below their -0.3 V absolute minimum at removal (P27). Their numbers are in `docs/findings.md`.

# 9. What this report does not cover

The 1-RX board; supply noise and ripple (a separate analysis); the DC-bias curve of the 0402 470 nF capacitor, which is not on file; the clamp current the converter's pins tolerate in use (P24; the sheet gives a latch-up figure only); the real 3V3D ramp on the
bench; the bucks' control loops (the 3V8 dip above is a bound); a back-power path through the FT2232H (P28) and the LTC2292 with OVDD above VDD (P29), which the sheets do not settle; the pulse ratings of CON2 and FB11 (P31);
and any change to `kicad/`, none of which was made.

# 10. How to reproduce

`./run tools/build_report.py analysis/32_sequencing` rebuilds this report and deck from the stored results of `sim/`. The runs themselves are in `analysis/32_sequencing/README.md`; `./run uv run pytest tests/test_sequencing.py -q` checks each number against a hand calculation.
