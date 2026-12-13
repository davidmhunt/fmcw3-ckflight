---
title: "Power tree of the FMCW3 2-RX radar board: rail loads, bucks, regulators, heating and the 12 V input"
---

# Survey

The survey comes first (`docs/goals/analysis.md`, "Survey first, then deep dives"): every converter, regulator, inductor,
bead, capacitor group, divider, enable network, protection part, connector and every rail at every load, read from the
netlist, in one row of `coverage.yaml`, each with its method, its typical and worst result with the corner, its limit or
reference and its status. The subject is the power sheet, every supply rail on every sheet with its bead-filtered
branches, and every part with a pin on one of them. {{fact:survey_parts}} parts and {{fact:survey_nets}} nets are in
{{fact:survey_rows}} rows; {{fact:survey_excluded}} items are excluded (ground test points, parts not fitted, no-connect
pins). {{fact:survey_simulated}} rows are simulated, {{fact:survey_behavioural}} behavioural, {{fact:survey_calculated}}
calculated, {{fact:survey_datasheet}} judged from the datasheet and {{fact:survey_not_evaluated}} not evaluated;
{{fact:survey_flagged}} rows are flagged.

The survey's models are LTspice circuits, each a netlist and a schematic drawn with wires (`sim/sv_*.cir` and `.asc`,
written by `survey_circuits.py`, run by `survey_ltspice.py`): the three LMR51420 bucks as a behavioural peak-current-mode
loop (its error-amplifier network fitted to the sheet's Figure 9-6 load step, and checked first on the sheet's own designs)
for loop gain and load step at the typical and worst corners; the three bucks switching together on the shared 12 V node
with every 12 V capacitor and the bead FB11 (TDK's model), for the ripple of the node, the RMS current of each capacitor and
the start-up; the hot plug of the whole input network over the assumed cables; and each linear regulator with its real
output network (the LD39200's loop fitted to its Figure 20 stability plot, the LP5907 and TPS7A4901 to their sheets' load
steps), for loop gain against the capacitors' ESR, load step and the output at the lowest input. `survey.py` collects every
row's number into `sim/survey.json`. The rest of the rows take the committed results of the older evaluations (rail
voltage at every supply pin, buck on-time and peak current, thermal, temperature audit). Every factor varied, and every
placeholder, is a row of the one corner table below. The headline numbers of the sections after this one are the
analysis of record until the deep dives the survey's flags lead to reconcile them with the survey's models.

{{table:coverage_counts.csv}}

{{table:coverage_excluded.csv}}

{{table:coverage.csv}}

## What the survey flags

{{table:coverage_flags.csv}}

## The corner table

{{fact:survey_corners}} factors: each with its range, its source (a sheet and page, or "assumed" for a placeholder) and the
rows it moves.

{{table:survey_corners.csv}}

# 1. Summary

This report checks the power tree of the 2-RX board (`kicad/`) against the requirements of 12 V +/-5 %
({{fact:v_min}} to {{fact:v_max}} V) and 0 to {{fact:t_hot}} C (goal {{fact:t_cold_goal}} to {{fact:t_hot_goal}} C). The model reads
the part values and nets of today's netlist; every check gives its typical value and its worst case against a limit
with its datasheet page, and is judged at the worst case. The 1-RX board is shelved and is not covered. Nothing under
`kicad/` was changed: a change a check wants is a row of `docs/findings.md` with its options, and the choice is
yours.

**The answer.** The power tree is electrically sound at the typical case, but it does not meet the ambient
requirement without cooling, and four parts of it have no margin at the worst case.

- **Heat.** In still air at {{fact:t_hot}} C every one of the {{fact:n_parts}} hot parts is over its junction limit at the worst
  case ({{fact:n_over_typ}} of {{fact:n_parts}} at the typical case). The board dissipates {{fact:board_w_typ}} W
  ({{fact:board_w_worst}} W at the worst case) and rises {{fact:rise_typ}} C ({{fact:rise_worst}} C) as a whole. The PA reaches
  {{fact:pa_tj_worst}} C against {{fact:pa_lim}} C. The film coefficient that meets each limit is {{fact:h_reg_lo}} to
  {{fact:h_reg_hi}} W/m^2 K for the regulators, buck converters and ADC, {{fact:h_fpga}} for the FPGA (forced air) and
  {{fact:h_pa}} for the PA (a heat sink or a conduction path); a junction above the model's range is reported as
  "above" its top (finding P9, parameter sheet row BP-28).
- **Ratings.** {{fact:typ_outside}} of {{fact:n_rated}} rated BOM lines are outside their rated range at the typical local
  temperature and {{fact:worst_outside}} at the worst case; at the ambient alone {{fact:amb_inside}} of {{fact:n_rated}} are
  inside {{fact:t_cold}} to {{fact:t_hot}} C. U45 is a commercial-grade (0 to 70 C) part (findings T1 to T6).
- **Buck converters.** U17 (1.0 V) runs at the LMR51420's minimum on-time: {{fact:ton_typ}} ns typical, {{fact:ton_worst}} ns at
  the worst case against {{fact:ton_min}} ns, and folds back inside the input range at the worst case (P1 confirmed). The
  33 uH inductors give {{fact:k_lo}} to {{fact:k_hi}} % ripple against the {{fact:k_rec_lo}} to {{fact:k_rec_hi}} % the datasheet asks (P2
  confirmed); the peak current of {{fact:peak_max}} A is well inside the {{fact:isat}} A saturation current.
- **Regulators.** The 5 V regulator U22 is {{fact:u22_head}} mV short of headroom at the worst case and U24 is
  {{fact:u24_head}} mV short (new finding P10), with the sheet's maximum dropout as a bound and the divider temperature clamped at
  its rating; out of regulation U22 gives {{fact:u22_dropout}} V against the {{fact:u22_floor}} V the mixer needs and U24
  {{fact:u24_dropout}} V against the {{fact:u24_floor}} V the IF amplifier needs, so nothing fails. U21 keeps {{fact:u21_cmin}} uF against its {{fact:u21_clo}} uF minimum (P11). U20's output
  capacitance is inside the LP5907's 10 uF maximum by {{fact:u20_cmargin}} uF once derated (P6 corrected). Every regulator
  load is inside its rating ({{fact:load_pct_max}} % at most).
- **12 V input.** The board draws at least {{fact:i12_min}} A at {{fact:v_min}} V ({{fact:i12_typ}} A typical at 12 V) against the
  {{fact:i_goal}} A goal. There is no reverse, over-voltage or hot-plug protection: a hot plug is estimated to ring to
  {{fact:hp_central}} V ({{fact:hp_lo}} to {{fact:hp_hi}} V over assumed cables) against {{fact:jack_v}} V (jack), {{fact:cap_v}} V (capacitors)
  and {{fact:buck_v}} V (converters), and a reversed adapter puts {{fact:reverse_excess}} V past the converters' absolute minimum (P4
  confirmed, severity raised).
- **PA current.** The QPA9501's supply current at the required TX power is not on file (the sheet gives 22 dBm only), so
  the PA, U22, the 5.6 V rail and the 12 V current are lower bounds (P12).

**Decisions asked of you.** The cooling and housing; the 12 V input protection; the U17 option (500 kHz variant or the 5.6 V
feed); the inductor value; the U22 headroom and the U21 capacitor; and the load the header J2 may draw from 3V3D, which no document sets (the
model carries a 100 mA allowance of its own, finding P13). Each has its options in section 9 and the register.

## 1.1 Every check against its limit

{{fact:n_checks}} checks: {{fact:n_checks_gap}} gaps, {{fact:n_checks_marginal}} marginal, {{fact:n_checks_meets}} meet their limit and
{{fact:n_checks_info}} are information or not shown. Gap: outside the limit at the worst case. Marginal: inside 10 % of
it. Information: no limit applies.

{{table:checks.csv}}

# 2. How it was checked

Each model is a Python script of `analysis/31_power` that reads the netlist of `kicad/fmcw3.kicad_sch` (exported headless
with `kicad-cli`) and the stored datasheet figures of the models; a test stops the build when a refdes, value or net the
model depends on differs. The worst case of every check is over the 12 V range ({{fact:v_min}} to {{fact:v_max}} V), the switching
frequency, the reference and divider tolerances and their temperature coefficient, the inductor tolerance (+-20 %), the
capacitor tolerance, class and DC bias (the vendor's curve for the 10 uF part; capacitors with no curve count nothing in a
minimum), and the part's own temperature: the local temperature of `local_temperature.csv`: at the hot end the ambient plus the board's
heating plus the part's own; at the cold end the ambient minimum itself (0 C, goal -40 C), because the board is switched on at
that temperature and has not yet heated. Limits are cited with their datasheet and page; the system limits are those of the
requirements.

{{table:limits_used.csv}}

Uncertainties. A headline is quoted no finer than its uncertainty: the thermal results rest on a film coefficient of
{{fact:h_main}} W/m^2 K (range {{fact:h_sens_lo}} to {{fact:h_sens_hi}}) for still air with no enclosure and are good to tens of percent; the
junction temperatures above about 150 C are not predictions (radiation and convection grow with temperature), so the film
coefficient that meets a limit is the number to use; the hot-plug peak is an estimate over assumed cable values, good to
tens of percent; the buck efficiency is read from graphs; tON_MIN of the LMR51420 is a typical value only.

# 3. The load on every rail

Every load row is a part of today's netlist with a datasheet page, typical and maximum ({{fact:n_load_rows}} rows: {{fact:n_load_how}}).
The QPA9501 (U14) is the exception: its sheet gives the supply current only at 22 dBm average, not at the required
TX power (24.4 dBm), so its row is unknown and the 22 dBm figure is carried as a floor. Totals are reported with and without it.
The header J2 (pins 13 and 15 are 3V3D) has no datasheet load: the model carries a 100 mA allowance, which enters the 3V3D, U25
and 3V8 loads and the dissipation. It is a number the analysis chose, not a limit: please set it (finding P13).

{{table:rails.csv}}

The largest rows:

{{table:loads_top.csv}}

The 12 V budget (the buck efficiencies are read from the datasheet graphs at 25 C):

{{table:budget.csv}}

# 4. The buck converters U17 to U19

![The 1.0 V buck's on-time against the minimum on-time of the datasheet](build/ontime.png){width=70%}

The on-time is Vout / (Vin fsw). U17 sits at the minimum: fold-back starts above {{fact:fold_typ}} V at the typical frequency,
above {{fact:fold_fmax}} V at the 1.25 MHz limit and above {{fact:fold_worst}} V at the worst case, so a unit at the frequency
limit folds back inside the {{fact:v_min}} to {{fact:v_max}} V range (finding P1).

{{table:bucks.csv}}

![Inductor ripple range per rail, with three smaller inductor values](build/ripple.png){width=70%}

What the sheets let one say about loop stability, and what needs the encrypted TI model:

{{table:cannot_show.csv}}

Options for the register. The inductor values are the APS0650 rows of the Coilank table on the same footprint; the 500 kHz
variant is a different part number for U17 only; feeding U17 from 5.6 V moves its enable pin too. Each row is recomputed
for every check above.

{{table:options_bucks.csv}}

# 5. The linear regulators U20 to U25 and U39

Headroom is the lowest input less the highest output less the sheet's maximum dropout at its rated current (at every load:
no sheet gives a maximum at a lighter one, so for a light load this is a bound), at the ambient range alone and with the local
temperature of the board on top, the dividers' temperature clamped at their rated 155 C; the capacitance is derated
for DC bias, tolerance and class and compared with the stable range of each sheet.

{{table:regs.csv}}

![Input headroom per regulator](build/headroom.png){width=65%}

![Output capacitance per regulator against the sheet's range](build/caps.png){width=65%}

Adding capacitance at U21 (the fitted 10 uF 25 V X5R 0805 part):

{{table:options_u21.csv}}

# 6. Heating and junction temperature

The board is a copper plate of its own area that loses heat on both faces; every hot part is a source on the same plate, so
the board's own heating, its neighbours' hot spots, its own spreading and its package path add up. The ambient is
{{fact:t_hot}} C (goal {{fact:t_hot_goal}} C), the film coefficient {{fact:h_main}} W/m^2 K. The table gives the junction temperature of every hot part at the required ambient (the
chart of it was dropped from the deck in ana-12; the table is the same data):

{{table:thermal.csv}}

The PA's junction is the plate under it plus the dissipation times theta (17 C/W to the paddle and the via path). It reaches
{{fact:pa_lim}} C at {{fact:pa_limit_ma}} mA of supply current; the floor is {{fact:pa_floor_ma}} mA:

![PA junction temperature against its supply current](build/pa.png){width=65%}

# 7. The temperature audit

Every fitted BOM line of the 2-RX has a row in `temperature_audit.csv`: its rated range with the datasheet id and page (the
JLC attribute where no sheet is on file, marked), the capacitor class and the rated against the applied voltage, the
resistor power against its rating at temperature and the TCR of the dividers that set a voltage or a current, the current
rating of beads and inductors at temperature, and its local temperature at the cold and hot ends of the ambient.
`local_temperature.csv` holds the local temperature of every refdes for the later analyses.

{{table:audit_classes.csv}}

The lines that are a finding beyond the cooling of T1:

{{table:parts_outside.csv}}

# 8. The 12 V input

The hot plug is a simulated circuit: the adapter, its lead and the capacitors behind the jack. It is committed as a netlist and
an LTspice schematic that describe the same circuit (`sim/hotplug_input.cir` and `.asc` for the whole input, `hotplug_jack.cir` and
`.asc` for C64 alone), and a test compares the two and integrates the netlist again. LTspice (Wine, the `fmcw3-sim` image) ran
the netlists over the assumed cables: its peaks agree with the model to {{fact:hp_lt_dev}} % and run from {{fact:hp_lt_lo}} to
{{fact:hp_lt_hi}} V with the cable. The model parts stand for these parts of the power sheet:

![The power sheet of the 2-RX schematic, with the parts of the hot-plug circuit boxed](build/sch_power.png){width=90%}

{{table:hotplug_parts.csv}}

![A hot plug's peak against the ratings on the 12 V input](build/hotplug.png){width=70%}

The derated capacitance on the 12 V rail is {{fact:rail_worst_uf}} uF at the worst case ({{fact:rail_typ_uf}} uF typical) against the
{{fact:rail_rec_uf}} uF the converter and regulator sheets ask for. The 25 V ceramics keep {{fact:ic_typ_each}} uF each at 12 V
({{fact:ic_min_each}} uF at 12.6 V): the review's "about 2 uF each" is confirmed. A hot plug, with the capacitor charge taken
from the DC-bias curve, rings to an estimated {{fact:hp_central}} V ({{fact:hp_lo}} to {{fact:hp_hi}} V over cable inductances of 0.5 to 2 uH and
resistances of 0.03 to 0.4 ohm; {{fact:hp_bound}} V with no resistance at all). {{fact:hp_r24}} ohm in series holds it at {{fact:jack_v}} V.
No adapter or cable data is on file, so the estimate is good to tens of percent; that it passes {{fact:cap_v}} V is not sensitive to
it. The peak passes twice the {{fact:v_max}} V input ({{fact:hp_twice}} V) because the ceramics lose capacitance with voltage: with a
constant capacitance (the zero-bias value of the same parts) the ring peaks at {{fact:hp_lin_hi}} V at most, under twice the input;
each 10 uF part keeps {{fact:ic_typ_each}} uF at 12 V, so the same charge sits at a higher voltage.

Options for the register (each a sizing window; the part choice is yours):

{{table:options_input.csv}}

# 9. Findings

The five seeded findings P1, P2, P4, P6 and P9 are answered; P10 to P13 are new; P18 to P22 are what the analysis cannot show (loop stability, the PA load step, a
buck's over-voltage on a fault, the input capacitors' RMS current, the assumed cable), each naming what settles it; T1 to T6
come from the temperature audit.
The full text, evidence and options of each are in `docs/findings.md`.

{{table:findings.csv}}

# 10. Parameter sheet rows

- BP-27 (12 V input range and current): {{fact:bp27_value}}. A lower bound until the PA current is known; provisional.
- BP-28 (ambient): {{fact:bp28_value}}. Verified by this analysis.

# 11. What this report does not cover

Start-up and shut-down order and the ripple that reaches the loads belong to the power-sequencing and supply-noise
analyses. Layout parasitics and any change to the schematics are out of scope. The QPA9501 current at the required power,
the inductance against current and temperature, the DC-bias curves of the capacitors other than the 10 uF part, the cable
of the adapter and the encrypted loop model of the LMR51420 are not on file.

# 12. How to reproduce

```
./run tools/build_report.py analysis/31_power
./run uv run pytest tests/test_power.py tests/test_temperature_audit.py -q
```

The models are rerun in the order of `analysis/31_power/README.md` (the runbook).
