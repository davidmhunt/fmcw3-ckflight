<!-- GENERATED, DO NOT EDIT. Generator: analysis/bringup/views.py (render_procedure), run by analysis/bringup/survey.py. Regenerate: ./run uv run python tools/analyze.py bringup -->

# First power-up procedure of the 2-RX board (generated)

Generated, do not edit. Generator: `analysis/bringup/views.py (render_procedure), run by analysis/bringup/survey.py`; regenerate with `./run uv run python tools/analyze.py bringup`; `analyze.py --check bringup` fails when this file drifts.

Every number below is read from a named field of the `power`, `sequencing`, `clocks` or `digital_io` hand-over (the field path is written next to it), from the netlist or from the board file `kicad/fmcw3.kicad_pcb`. A value no hand-over publishes is a gap (section 2), not a number computed here. Reference designators are those of the board today; the procedure with final designators is the layout pass (Step 6). The three isolation options are stated side by side and none is recommended: the choice is the user's (`PLAN.md` section 7).

> **Placeholder hand-overs.** The `sequencing` and `clocks` hand-over(s) are published as placeholders (`placeholder: true` in `analysis/_shared/handover/<domain>.yaml`): every sequencing verdict, clock frequency and probe level below is provisional until that domain publishes for real, and so is every stage verdict that reads it. Not placeholders: `power`, `digital_io`.

## 1. Stages

Stage rule (`sequencing.yaml safe_powered_states`): the `off` state, then the digital-side group (the first group the hand-over lists) by depth, then the settled depth with the other groups added one at a time in the order sequencing lists them; each stage is the sequencing state with that depth and set of groups. Each stage's powered state is the sequencing state named. A stage is safe only if **entering it** (regulator start), **sitting in it** (settled) and **leaving it by a 12 V removal** (turning the bench supply off) are each judged `safe` in `judged_from` of that state; `n/a` is no condition. `not screened`, `unsafe` and `not judged` each carry a finding. The stage S0 has no bench supply connected, so it has no entry and no removal.

| Stage | Sequencing state | Rails new in the stage | 12 V current limit (A) | Typical 12 V current (A) | Entering | Sitting | Leaving (12 V off) | Stage verdict | Reached by isolation option(s) as written | Finding |
|---|---|---|---|---|---|---|---|---|---|---|
| S0 | off | none (nothing connected) | 0.000 | 0.000 | n/a | safe | n/a | safe | none |  |
| S1 | D1 | 12V, 1V0 | 0.095 | 0.056 | n/a | safe | not screened | not screened | none | BU7 |
| S2 | D2 | 3V8, 1V8 | 0.614 | 0.251 | n/a | safe | unsafe | unsafe | none | BU7 |
| S3 | D3 | 3V3D | 0.614 | 0.251 | n/a | unsafe | unsafe | unsafe | none | BU7 |
| S4 | D3A | 3V3A, ADC_3V0 | 0.614 | 0.251 | n/a | unsafe | unsafe | unsafe | none | BU7 |
| S5 | D3AR | 10V, 3V0 | 0.617 | 0.252 | n/a | unsafe | unsafe | unsafe | none | BU7 |
| S6 | D3ARP | 5V6, 5V | 1.232 | 0.673 | unsafe | not screened | unsafe | unsafe | a, b, c | BU4 |

Current limit rule: sum of the published maxima (max_a) of the loads on the 12 V node and of the regulator inputs the stage runs from it; 0 with nothing connected. The limit stays under the published 12 V input current goal (3.0 A, `power.rail_load_current.value.input_12v.goal_a`). The last stage's sum equals the board total of `power.rail_load_current.value.input_12v` (`max_a_at_11v4`, `typ_a_at_12v`).

### Stop rule (for every stage)

Stop, and do not go on to the next stage, when any of these holds. Every value is a hand-over field; nothing is added here.

1. **A rail is outside its window.** Each rail's window is `power.rail_setpoints.value.<rail>.cases.ambient.{min_v, max_v}` (tables of each stage below); its `rated_bound` window is the outer limit.
2. **The bench supply is at its current limit.** The limit of each stage is in the table above (`power.rail_load_current.value.loads[].max_a` and `regulator_inputs[].max_a` summed; an upper bound, gap `stage_current`, BU8 (C)).
3. **DONE has not risen in time.** From the stage in which every FPGA rail is on, DONE (DONE_0, U30 pin H10, net Net-(D2-K); see the signal table) must have gone high within 20.4 s (`digital_io.configuration_and_jtag.value.flash.config_time_worst_s`; typical 10.2 s, `digital_io.configuration_and_jtag.value.flash.config_time_typ_s`). `digital_io` publishes the configuration time of the flash image, not the event that starts it; the start is not published.

Turning the supply off: a stage whose leaving verdict is not `safe` is judged so by sequencing for a 12 V removal; the finding ids are in the stage's section. No hand-over says how to power down safely from such a stage, so this procedure gives none (not published).

### Stage S0: off: 12 V off, USB unplugged (sequencing state `off`)

- **How it is reached** (`sequencing.safe_powered_states.value.states.off.reached_by`): nothing connected. No supply and no cable are connected: nothing to reach.
- Rails on (`sequencing.safe_powered_states.value.states.off.rails_on`): none. Rails that must stay off (`sequencing.safe_powered_states.value.states.off.rails_off`): 1V0, 3V8, 5V6, 10V, 5V, 1V8, 3V3A, 3V3D, 3V0, ADC_3V0; no hand-over gives a level for them (gap `off_rail_level`).
- Bench supply: 12.0 V (`power.rail_setpoints.value.12V.cases.typ.nom_v`), current limit 0.000 A, typical 0.000 A.
- Sequencing verdict (`sequencing.safe_powered_states.value.states.off.verdict` and `judged_from`): entering **n/a**, sitting **safe**, leaving **n/a**; stage **safe**. no rail is powered and no pin has a level; after a removal some rails stay charged to the end of the run (2 s): 10V 2.13 to 3.71 V in 18 corner(s): shared with the 12 V node (adapter capacitance or held loads, SQ4); 1V0 0.47 to 0.47 V in 4 corner(s): its own charge (its load stops at its lockout, style h, and nothing else discharges it); 1V8 0.50 to 0.51 V in 4 corner(s): its own charge (its load stops at its lockout, style h, and nothing else discharges it); 3V3D 1.50 to 1.50 V in 4 corner(s): its own charge (its load stops at its lockout, style h, and nothing else discharges it); that residue is judged in the `leave` column; no bench supply is connected, so the stage has no entry and no 12 V removal to judge

### Stage S1: digital side to 1V0 (sequencing state `D1`)

- **How it is reached** (`sequencing.safe_powered_states.value.states.D1.reached_by`): bench supply on the rails of the group(s) with the other regulators absent or unfitted (a bring-up option, not reachable by 12 V alone). No isolation option of `PLAN.md` section 5 creates this rail set as written, so it is the bench-supply route of the hand-over: the bench supply on the rails 1V0 (rails of the group(s) D, `sequencing.safe_powered_states.value.groups`) with the other regulators absent or unfitted (a change to the board that is the user's decision, finding BU7).
- Rails on (`sequencing.safe_powered_states.value.states.D1.rails_on`): 12V, 1V0. Rails that must stay off (`sequencing.safe_powered_states.value.states.D1.rails_off`): 3V8, 5V6, 10V, 5V, 1V8, 3V3A, 3V3D, 3V0, ADC_3V0; no hand-over gives a level for them (gap `off_rail_level`).
- Bench supply: 12.0 V (`power.rail_setpoints.value.12V.cases.typ.nom_v`), current limit 0.095 A, typical 0.056 A.
- Sequencing verdict (`sequencing.safe_powered_states.value.states.D1.verdict` and `judged_from`): entering **n/a**, sitting **safe**, leaving **not screened**; stage **not screened**. sitting in it safe; leaving it (12 V removal) not screened (sitting in it: every static cross-rail check safe at the typical and at the worst rails)
  - Turning the supply off from this stage is judged not screened in sequencing (rows seq03_final: no rating on file).
- Flagged: finding BU7 (a stage sequencing did not judge safe in every phase).

New rails to read at this stage (every rail is read again in the full-power checklist below):

| Rail | Net | Probe pad and ground pad (board file) | Typical (V) | Window, ambient (V) | Window, rated bound (V) | Fields (power.yaml) | Access finding |
|---|---|---|---|---|---|---|---|
| 12V | /power/12V | C89.1 (F); ground C89.2 at 1.5 mm | 12.000 | 11.378 to 12.600 | 11.378 to 12.600 | `power.rail_setpoints.value.12V.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1, BU3 |
| 1V0 | /1V0 | C187.1 (B); ground C187.2 at 0.9 mm | 1.008 | 0.978 to 1.039 | 0.971 to 1.046 | `power.rail_setpoints.value.1V0.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1 |

| Term of the 12 V current | Typical (A) | Maximum (A) | Fields (power.yaml) |
|---|---|---|---|
| load D3/R25 on 12V | 0.009900 | 0.010909 | `power.rail_load_current.value.loads[id=led_d3].typ_a`, `power.rail_load_current.value.loads[id=led_d3].max_a` |
| regulator U17 input (1V0 output) | 0.045660 | 0.083611 | `power.rail_load_current.value.regulator_inputs[ref=U17].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U17].max_a` |

### Stage S2: digital side to 1V8 (sequencing state `D2`)

- **How it is reached** (`sequencing.safe_powered_states.value.states.D2.reached_by`): bench supply on the rails of the group(s) with the other regulators absent or unfitted (a bring-up option, not reachable by 12 V alone). No isolation option of `PLAN.md` section 5 creates this rail set as written, so it is the bench-supply route of the hand-over: the bench supply on the rails 1V0, 3V8, 1V8 (rails of the group(s) D, `sequencing.safe_powered_states.value.groups`) with the other regulators absent or unfitted (a change to the board that is the user's decision, finding BU7).
- Rails on (`sequencing.safe_powered_states.value.states.D2.rails_on`): 12V, 1V0, 3V8, 1V8. Rails that must stay off (`sequencing.safe_powered_states.value.states.D2.rails_off`): 5V6, 10V, 5V, 3V3A, 3V3D, 3V0, ADC_3V0; no hand-over gives a level for them (gap `off_rail_level`).
- Bench supply: 12.0 V (`power.rail_setpoints.value.12V.cases.typ.nom_v`), current limit 0.614 A, typical 0.251 A.
- Sequencing verdict (`sequencing.safe_powered_states.value.states.D2.verdict` and `judged_from`): entering **n/a**, sitting **safe**, leaving **unsafe**; stage **unsafe**. sitting in it safe; leaving it (12 V removal) unsafe (sitting in it: every static cross-rail check safe at the typical and at the worst rails)
  - Turning the supply off from this stage is judged unsafe in sequencing (P27 (B); rows seq03_adj_u23).
- Flagged: finding BU7 (a stage sequencing did not judge safe in every phase).

New rails to read at this stage (every rail is read again in the full-power checklist below):

| Rail | Net | Probe pad and ground pad (board file) | Typical (V) | Window, ambient (V) | Window, rated bound (V) | Fields (power.yaml) | Access finding |
|---|---|---|---|---|---|---|---|
| 3V8 | /3V8 | R34.1 (F); ground R35.2 at 1.5 mm | 3.809 | 3.656 to 3.967 | 3.604 to 4.024 | `power.rail_setpoints.value.3V8.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1, BU3 |
| 1V8 | /1V8 | C190.1 (B); ground C190.2 at 0.9 mm | 1.834 | 1.755 to 1.916 | 1.734 to 1.940 | `power.rail_setpoints.value.1V8.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1 |

| Term of the 12 V current | Typical (A) | Maximum (A) | Fields (power.yaml) |
|---|---|---|---|
| load D3/R25 on 12V | 0.009900 | 0.010909 | `power.rail_load_current.value.loads[id=led_d3].typ_a`, `power.rail_load_current.value.loads[id=led_d3].max_a` |
| regulator U18 input (3V8 output) | 0.195224 | 0.519063 | `power.rail_load_current.value.regulator_inputs[ref=U18].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U18].max_a` |
| regulator U17 input (1V0 output) | 0.045660 | 0.083611 | `power.rail_load_current.value.regulator_inputs[ref=U17].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U17].max_a` |

### Stage S3: digital side complete (sequencing state `D3`)

- **How it is reached** (`sequencing.safe_powered_states.value.states.D3.reached_by`): bench supply on the rails of the group(s) with the other regulators absent or unfitted (a bring-up option, not reachable by 12 V alone). No isolation option of `PLAN.md` section 5 creates this rail set as written, so it is the bench-supply route of the hand-over: the bench supply on the rails 1V0, 3V8, 1V8, 3V3D (rails of the group(s) D, `sequencing.safe_powered_states.value.groups`) with the other regulators absent or unfitted (a change to the board that is the user's decision, finding BU7).
- Rails on (`sequencing.safe_powered_states.value.states.D3.rails_on`): 12V, 1V0, 3V8, 1V8, 3V3D. Rails that must stay off (`sequencing.safe_powered_states.value.states.D3.rails_off`): 5V6, 10V, 5V, 3V3A, 3V0, ADC_3V0; no hand-over gives a level for them (gap `off_rail_level`).
- Bench supply: 12.0 V (`power.rail_setpoints.value.12V.cases.typ.nom_v`), current limit 0.614 A, typical 0.251 A.
- Sequencing verdict (`sequencing.safe_powered_states.value.states.D3.verdict` and `judged_from`): entering **n/a**, sitting **unsafe**, leaving **unsafe**; stage **unsafe**. unsafe (typical rails unsafe, worst rails unsafe): adf_in, adf_refin, adc_dig
  - Turning the supply off from this stage is judged unsafe in sequencing (P27 (B); rows seq03_adj_u23).
- Flagged: finding BU7 (a stage sequencing did not judge safe in every phase).

New rails to read at this stage (every rail is read again in the full-power checklist below):

| Rail | Net | Probe pad and ground pad (board file) | Typical (V) | Window, ambient (V) | Window, rated bound (V) | Fields (power.yaml) | Access finding |
|---|---|---|---|---|---|---|---|
| 3V3D | /3V3D | J2.13 (both sides); ground J2.14 at 2.54 mm | 3.300 | 3.234 to 3.366 | 3.234 to 3.366 | `power.rail_setpoints.value.3V3D.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1 |

| Term of the 12 V current | Typical (A) | Maximum (A) | Fields (power.yaml) |
|---|---|---|---|
| load D3/R25 on 12V | 0.009900 | 0.010909 | `power.rail_load_current.value.loads[id=led_d3].typ_a`, `power.rail_load_current.value.loads[id=led_d3].max_a` |
| regulator U18 input (3V8 output) | 0.195224 | 0.519063 | `power.rail_load_current.value.regulator_inputs[ref=U18].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U18].max_a` |
| regulator U17 input (1V0 output) | 0.045660 | 0.083611 | `power.rail_load_current.value.regulator_inputs[ref=U17].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U17].max_a` |

Clocks that start in this stage:

| Clock | Net | Probe pad | Frequency | Level at the load | Load rail | Fields and supply |
|---|---|---|---|---|---|---|
| y2 | Net-(Y2-OUT) | R19.1 (F); ground Y2.2 at 1.83 mm | 40 MHz | 0.8 V peak to peak, minimum | n/a | `clocks.clock_frequencies.value.y2.hz`, `clocks.probe_levels.value.y2_output_vpp`; supply 3V3D (Y2 pin 4 is on Net-(U6-VDD), behind ferrite bead FB1 from /3V3D) |
| u6_clk0 | /FPGA_CLK | R13.1 (F); ground U6.2 at 4.26 mm | 40 MHz | high 3.232 / 3.300 / 3.366 V (min / typ / max), low 0.0 V | load rail 3V3D: on | `clocks.clock_frequencies.value.u6_clk0.hz`, `clocks.probe_levels.value.clock_outputs.u6_clk0_at_fpga_n11`; supply 3V3D (U6 pin 5 is on Net-(U6-VDD), behind ferrite bead FB1 from /3V3D) |
| u6_clk1 | /ADF_CLK_REF | R16.1 (F); ground C86.2 at 3.91 mm | 40 MHz | high 3.232 / 3.300 / 3.366 V (min / typ / max), low 0.0 V | load rail 3V3A: OFF in this stage | `clocks.clock_frequencies.value.u6_clk1.hz`, `clocks.probe_levels.value.clock_outputs.u6_clk1_at_u1_refin`; supply 3V3D (U6 pin 5 is on Net-(U6-VDD), behind ferrite bead FB1 from /3V3D) |
| u6_clk2 | /ADC_CLK | R21.2 (B); ground R50.2 at 4.85 mm | 40 MHz | high 3.232 / 3.300 / 3.366 V (min / typ / max), low 0.0 V | load rail ADC_3V0: OFF in this stage | `clocks.clock_frequencies.value.u6_clk2.hz`, `clocks.probe_levels.value.clock_outputs.u6_clk2_at_adc_u8`; supply 3V3D (U6 pin 5 is on Net-(U6-VDD), behind ferrite bead FB1 from /3V3D) |

Enable, reset, power-good and configuration signals of the FPGA, level while it is unconfigured (`digital_io.enable_reset_pg_polarity`):

| Signal | Net | Probe pad | Polarity | Level during configuration | Fields |
|---|---|---|---|---|---|
| /PA_EN | /PA_EN | R300.2 (F); ground R300.1 at 0.9 mm | active_high | OFF (safely LOW); 0.33 V (`digital_io.enable_reset_pg_polarity.value[signal=/PA_EN].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/PA_EN].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/PA_EN].state_during_config` |
| /MIX_ENBL | /MIX_ENBL | U29.7 (F); ground U29.8 at 0.5 mm | active_low | Bias DISABLED (pulled HIGH; LO stage still draws 170 mA typ); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/MIX_ENBL].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/MIX_ENBL].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/MIX_ENBL].state_during_config` |
| /ADF_CE | /ADF_CE | U1.13 (F); ground U1.11 at 1.19 mm | active_high | ENABLED early (23..32 mA, registers uninitialized until SPI init); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/ADF_CE].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/ADF_CE].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/ADF_CE].state_during_config` |
| /fpga/ADC_OE1 | /fpga/ADC_OE1 | U8.58 (F); ground U8.65 at 1.7 mm | active_low | Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE1].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE1].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE1].state_during_config` |
| /fpga/ADC_OE2 | /fpga/ADC_OE2 | U8.23 (F); ground U8.65 at 1.7 mm | active_low | Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE2].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE2].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE2].state_during_config` |
| /fpga/ADC_SHDN1 | /fpga/ADC_SHDN1 | U8.59 (F); ground U8.65 at 1.73 mm | active_high | Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN1].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN1].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN1].state_during_config` |
| /fpga/ADC_SHDN2 | /fpga/ADC_SHDN2 | U8.22 (F); ground U8.65 at 1.73 mm | active_high | Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN2].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN2].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN2].state_during_config` |
| /fpga/RESET | /fpga/RESET | R14.2 (F); ground SW2.2 at 2.25 mm | active_low | high_released (4700 ohm external pull-up to /3V3D) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/RESET].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/RESET].state_during_config` |
| /fpga/PROG_B | /fpga/PROG_B | R112.2 (F); ground U40.4 at 3.27 mm | active_low | high_released (4700 ohm external pull-up to /3V3D) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/PROG_B].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/PROG_B].state_during_config` |
| /fpga/INIT_B | /fpga/INIT_B | R117.2 (F); ground C195.2 at 1.92 mm | active_low_open_drain | low_during_init_then_high (UG470) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/INIT_B].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/INIT_B].state_during_config` |
| DONE_0 | Net-(D2-K) | D2.1 (F); ground C183.2 at 2.13 mm | active_high_open_drain | low_configuring_d2_lit_then_high (UG470) | `digital_io.enable_reset_pg_polarity.value[signal=DONE_0].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=DONE_0].state_during_config` |
| U33_RESET# | Net-(U33-RESET#) | R72.1 (F); ground U33.15 at 1.67 mm | active_low | high_released (not driven by U30) | `digital_io.enable_reset_pg_polarity.value[signal=U33_RESET#].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=U33_RESET#].state_during_config` |

### Stage S4: digital side complete; analogue side (sequencing state `D3A`)

- **How it is reached** (`sequencing.safe_powered_states.value.states.D3A.reached_by`): bench supply on the rails of the group(s) with the other regulators absent or unfitted (a bring-up option, not reachable by 12 V alone). No isolation option of `PLAN.md` section 5 creates this rail set as written, so it is the bench-supply route of the hand-over: the bench supply on the rails 1V0, 3V8, 1V8, 3V3A, 3V3D, ADC_3V0 (rails of the group(s) D, A, `sequencing.safe_powered_states.value.groups`) with the other regulators absent or unfitted (a change to the board that is the user's decision, finding BU7).
- Rails on (`sequencing.safe_powered_states.value.states.D3A.rails_on`): 12V, 1V0, 3V8, 1V8, 3V3A, 3V3D, ADC_3V0. Rails that must stay off (`sequencing.safe_powered_states.value.states.D3A.rails_off`): 5V6, 10V, 5V, 3V0; no hand-over gives a level for them (gap `off_rail_level`).
- Bench supply: 12.0 V (`power.rail_setpoints.value.12V.cases.typ.nom_v`), current limit 0.614 A, typical 0.251 A.
- Sequencing verdict (`sequencing.safe_powered_states.value.states.D3A.verdict` and `judged_from`): entering **n/a**, sitting **unsafe**, leaving **unsafe**; stage **unsafe**. unsafe (typical rails unsafe, worst rails unsafe): adf_vp
  - Turning the supply off from this stage is judged unsafe in sequencing (P27 (B), SQ3 (B); rows seq03_adj_u23, seq03_adj_u24, seq03_oi_u39).
  - Removal-side cross-rail rows of sequencing for this stage's pins (`cross_rail_compliance`, outside the limit): seq04_adf_in_down (P37 (B)), seq04_adf_refin_down (P37 (B)), seq04_adf_muxout_down (P40 (B)), seq04_adc_dig_down (P24 (B)), seq04_adc_analog_down (P24 (B)).
- Flagged: finding BU7 (a stage sequencing did not judge safe in every phase).

New rails to read at this stage (every rail is read again in the full-power checklist below):

| Rail | Net | Probe pad and ground pad (board file) | Typical (V) | Window, ambient (V) | Window, rated bound (V) | Fields (power.yaml) | Access finding |
|---|---|---|---|---|---|---|---|
| 3V3A | /3V3A | C15.1 (B); ground C15.2 at 0.9 mm | 3.333 | 3.185 to 3.487 | 3.140 to 3.538 | `power.rail_setpoints.value.3V3A.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1 |
| ADC_3V0 | /fpga/adc/3V0 | C223.1 (F); ground C223.2 at 0.9 mm | 3.000 | 2.940 to 3.060 | 2.940 to 3.060 | `power.rail_setpoints.value.ADC_3V0.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1 |

| Term of the 12 V current | Typical (A) | Maximum (A) | Fields (power.yaml) |
|---|---|---|---|
| load D3/R25 on 12V | 0.009900 | 0.010909 | `power.rail_load_current.value.loads[id=led_d3].typ_a`, `power.rail_load_current.value.loads[id=led_d3].max_a` |
| regulator U18 input (3V8 output) | 0.195224 | 0.519063 | `power.rail_load_current.value.regulator_inputs[ref=U18].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U18].max_a` |
| regulator U17 input (1V0 output) | 0.045660 | 0.083611 | `power.rail_load_current.value.regulator_inputs[ref=U17].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U17].max_a` |

### Stage S5: digital side complete; analogue side, RF side (sequencing state `D3AR`)

- **How it is reached** (`sequencing.safe_powered_states.value.states.D3AR.reached_by`): bench supply on the rails of the group(s) with the other regulators absent or unfitted (a bring-up option, not reachable by 12 V alone). No isolation option of `PLAN.md` section 5 creates this rail set as written, so it is the bench-supply route of the hand-over: the bench supply on the rails 1V0, 3V8, 10V, 1V8, 3V3A, 3V3D, 3V0, ADC_3V0 (rails of the group(s) D, A, R, `sequencing.safe_powered_states.value.groups`) with the other regulators absent or unfitted (a change to the board that is the user's decision, finding BU7).
- Rails on (`sequencing.safe_powered_states.value.states.D3AR.rails_on`): 12V, 1V0, 3V8, 10V, 1V8, 3V3A, 3V3D, 3V0, ADC_3V0. Rails that must stay off (`sequencing.safe_powered_states.value.states.D3AR.rails_off`): 5V6, 5V; no hand-over gives a level for them (gap `off_rail_level`).
- Bench supply: 12.0 V (`power.rail_setpoints.value.12V.cases.typ.nom_v`), current limit 0.617 A, typical 0.252 A.
- Sequencing verdict (`sequencing.safe_powered_states.value.states.D3AR.verdict` and `judged_from`): entering **n/a**, sitting **unsafe**, leaving **unsafe**; stage **unsafe**. unsafe (typical rails unsafe, worst rails unsafe): adf_vp
  - Turning the supply off from this stage is judged unsafe in sequencing (P27 (B), P39 (A), SQ3 (B); rows seq03_oi_u21, seq03_adj_u23, seq03_adj_u24, seq03_oi_u20, seq03_oi_u39).
  - Removal-side cross-rail rows of sequencing for this stage's pins (`cross_rail_compliance`, outside the limit): seq04_adf_in_down (P37 (B)), seq04_adf_refin_down (P37 (B)), seq04_adf_muxout_down (P40 (B)), seq04_adc_dig_down (P24 (B)), seq04_adc_analog_down (P24 (B)).
- Flagged: finding BU7 (a stage sequencing did not judge safe in every phase).

New rails to read at this stage (every rail is read again in the full-power checklist below):

| Rail | Net | Probe pad and ground pad (board file) | Typical (V) | Window, ambient (V) | Window, rated bound (V) | Fields (power.yaml) | Access finding |
|---|---|---|---|---|---|---|---|
| 10V | /10V | C21.1 (B); ground C21.2 at 0.9 mm | 10.073 | 9.558 to 10.608 | 9.416 to 10.769 | `power.rail_setpoints.value.10V.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1, BU3 |
| 3V0 | /3V0 | C93.1 (F); ground C93.2 at 1.7 mm | 3.000 | 2.940 to 3.060 | 2.940 to 3.060 | `power.rail_setpoints.value.3V0.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1 |

| Term of the 12 V current | Typical (A) | Maximum (A) | Fields (power.yaml) |
|---|---|---|---|
| load D3/R25 on 12V | 0.009900 | 0.010909 | `power.rail_load_current.value.loads[id=led_d3].typ_a`, `power.rail_load_current.value.loads[id=led_d3].max_a` |
| regulator U21 input (10V output) | 0.001708 | 0.003164 | `power.rail_load_current.value.regulator_inputs[ref=U21].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U21].max_a` |
| regulator U18 input (3V8 output) | 0.195224 | 0.519063 | `power.rail_load_current.value.regulator_inputs[ref=U18].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U18].max_a` |
| regulator U17 input (1V0 output) | 0.045660 | 0.083611 | `power.rail_load_current.value.regulator_inputs[ref=U17].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U17].max_a` |

### Stage S6: digital side complete; analogue side, RF side, PA and mixer supplies (sequencing state `D3ARP`)

- **How it is reached** (`sequencing.safe_powered_states.value.states.D3ARP.reached_by`): as built: 12 V on, nothing held (the normal state). Isolation option(s) a, b, c create exactly this rail set as written (section 4).
- Rails on (`sequencing.safe_powered_states.value.states.D3ARP.rails_on`): 12V, 1V0, 3V8, 5V6, 10V, 5V, 1V8, 3V3A, 3V3D, 3V0, ADC_3V0. No rail is off.
- Bench supply: 12.0 V (`power.rail_setpoints.value.12V.cases.typ.nom_v`), current limit 1.232 A, typical 0.673 A.
- Sequencing verdict (`sequencing.safe_powered_states.value.states.D3ARP.verdict` and `judged_from`): entering **unsafe**, sitting **not screened**, leaving **unsafe**; stage **unsafe**. entering it unsafe; sitting in it not screened; leaving it (12 V removal) unsafe (sitting in it: not screened (typical rails not screened, worst rails not screened): adc_dig, adc_ovdd, adc_analog, tune_abs)
  - Entering this stage is judged unsafe in sequencing (P23 (B), P26 (B), P3 (B); rows seq01_ramp_max_1v8, seq01_ramp_min_3v3d, seq02_u51_release).
  - Turning the supply off from this stage is judged unsafe in sequencing (P27 (B), P39 (A), SQ3 (B); rows seq03_oi_u21, seq03_adj_u22, seq03_adj_u23, seq03_adj_u24, seq03_oi_u20, seq03_oi_u39).
  - Removal-side cross-rail rows of sequencing for this stage's pins (`cross_rail_compliance`, outside the limit): seq04_adf_in_down (P37 (B)), seq04_adf_refin_down (P37 (B)), seq04_adf_muxout_down (P40 (B)), seq04_adf_vp_down (P38 (A)), seq04_adc_dig_down (P24 (B)), seq04_adc_analog_down (P24 (B)), seq04_pa_en_down (P41 (B)).
- As built, 12 V alone reaches this state through the states sequencing marks `built_by_12v_alone` (D1ARP: unsafe; D2ARP: unsafe; D3ARP: unsafe; finding BU4).
- Flagged: finding BU4 (a stage sequencing did not judge safe in every phase).

New rails to read at this stage (every rail is read again in the full-power checklist below):

| Rail | Net | Probe pad and ground pad (board file) | Typical (V) | Window, ambient (V) | Window, rated bound (V) | Fields (power.yaml) | Access finding |
|---|---|---|---|---|---|---|---|
| 5V6 | /power/5V6 | R36.1 (F); ground R37.2 at 1.17 mm | 5.600 | 5.370 to 5.838 | 5.290 to 5.928 | `power.rail_setpoints.value.5V6.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1 |
| 5V | /5V | FB2.1 (F); ground R4.2 at 1.51 mm | 5.000 | 4.772 to 5.237 | 4.700 to 5.318 | `power.rail_setpoints.value.5V.cases.{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}` | BU1 |

| Term of the 12 V current | Typical (A) | Maximum (A) | Fields (power.yaml) |
|---|---|---|---|
| load D3/R25 on 12V | 0.009900 | 0.010909 | `power.rail_load_current.value.loads[id=led_d3].typ_a`, `power.rail_load_current.value.loads[id=led_d3].max_a` |
| regulator U21 input (10V output) | 0.001708 | 0.003164 | `power.rail_load_current.value.regulator_inputs[ref=U21].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U21].max_a` |
| regulator U18 input (3V8 output) | 0.195224 | 0.519063 | `power.rail_load_current.value.regulator_inputs[ref=U18].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U18].max_a` |
| regulator U19 input (5V6 output) | 0.420809 | 0.615416 | `power.rail_load_current.value.regulator_inputs[ref=U19].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U19].max_a` |
| regulator U17 input (1V0 output) | 0.045660 | 0.083611 | `power.rail_load_current.value.regulator_inputs[ref=U17].typ_a`, `power.rail_load_current.value.regulator_inputs[ref=U17].max_a` |

### Checklist at full power (stage S6, sequencing state `D3ARP`)

Every test point of the procedure, read once the last stage is reached: 11 rails, 4 clocks and 12 enable, reset, power-good and configuration signals. Stop by the rule above on any rail outside its ambient window.

| Rail | Net | Probe pad and ground pad (board file) | Typical (V) | Window, ambient (V) | Window, rated bound (V) | Access finding |
|---|---|---|---|---|---|---|
| 12V | /power/12V | C89.1 (F); ground C89.2 at 1.5 mm | 12.000 | 11.378 to 12.600 | 11.378 to 12.600 | BU1, BU3 |
| 1V0 | /1V0 | C187.1 (B); ground C187.2 at 0.9 mm | 1.008 | 0.978 to 1.039 | 0.971 to 1.046 | BU1 |
| 3V8 | /3V8 | R34.1 (F); ground R35.2 at 1.5 mm | 3.809 | 3.656 to 3.967 | 3.604 to 4.024 | BU1, BU3 |
| 1V8 | /1V8 | C190.1 (B); ground C190.2 at 0.9 mm | 1.834 | 1.755 to 1.916 | 1.734 to 1.940 | BU1 |
| 3V3D | /3V3D | J2.13 (both sides); ground J2.14 at 2.54 mm | 3.300 | 3.234 to 3.366 | 3.234 to 3.366 | BU1 |
| 3V3A | /3V3A | C15.1 (B); ground C15.2 at 0.9 mm | 3.333 | 3.185 to 3.487 | 3.140 to 3.538 | BU1 |
| ADC_3V0 | /fpga/adc/3V0 | C223.1 (F); ground C223.2 at 0.9 mm | 3.000 | 2.940 to 3.060 | 2.940 to 3.060 | BU1 |
| 10V | /10V | C21.1 (B); ground C21.2 at 0.9 mm | 10.073 | 9.558 to 10.608 | 9.416 to 10.769 | BU1, BU3 |
| 3V0 | /3V0 | C93.1 (F); ground C93.2 at 1.7 mm | 3.000 | 2.940 to 3.060 | 2.940 to 3.060 | BU1 |
| 5V6 | /power/5V6 | R36.1 (F); ground R37.2 at 1.17 mm | 5.600 | 5.370 to 5.838 | 5.290 to 5.928 | BU1 |
| 5V | /5V | FB2.1 (F); ground R4.2 at 1.51 mm | 5.000 | 4.772 to 5.237 | 4.700 to 5.318 | BU1 |

Clocks:

| Clock | Net | Probe pad | Frequency | Level at the load | Load rail | Fields and supply |
|---|---|---|---|---|---|---|
| y2 | Net-(Y2-OUT) | R19.1 (F); ground Y2.2 at 1.83 mm | 40 MHz | 0.8 V peak to peak, minimum | n/a | `clocks.clock_frequencies.value.y2.hz`, `clocks.probe_levels.value.y2_output_vpp`; supply 3V3D (Y2 pin 4 is on Net-(U6-VDD), behind ferrite bead FB1 from /3V3D) |
| u6_clk0 | /FPGA_CLK | R13.1 (F); ground U6.2 at 4.26 mm | 40 MHz | high 3.232 / 3.300 / 3.366 V (min / typ / max), low 0.0 V | load rail 3V3D: on | `clocks.clock_frequencies.value.u6_clk0.hz`, `clocks.probe_levels.value.clock_outputs.u6_clk0_at_fpga_n11`; supply 3V3D (U6 pin 5 is on Net-(U6-VDD), behind ferrite bead FB1 from /3V3D) |
| u6_clk1 | /ADF_CLK_REF | R16.1 (F); ground C86.2 at 3.91 mm | 40 MHz | high 3.232 / 3.300 / 3.366 V (min / typ / max), low 0.0 V | load rail 3V3A: on | `clocks.clock_frequencies.value.u6_clk1.hz`, `clocks.probe_levels.value.clock_outputs.u6_clk1_at_u1_refin`; supply 3V3D (U6 pin 5 is on Net-(U6-VDD), behind ferrite bead FB1 from /3V3D) |
| u6_clk2 | /ADC_CLK | R21.2 (B); ground R50.2 at 4.85 mm | 40 MHz | high 3.232 / 3.300 / 3.366 V (min / typ / max), low 0.0 V | load rail ADC_3V0: on | `clocks.clock_frequencies.value.u6_clk2.hz`, `clocks.probe_levels.value.clock_outputs.u6_clk2_at_adc_u8`; supply 3V3D (U6 pin 5 is on Net-(U6-VDD), behind ferrite bead FB1 from /3V3D) |

Configuration and control signals (`digital_io` publishes the level while the FPGA is unconfigured; the level after configuration is the design's and is not published there):

| Signal | Net | Probe pad | Polarity | Level during configuration | Fields |
|---|---|---|---|---|---|
| /PA_EN | /PA_EN | R300.2 (F); ground R300.1 at 0.9 mm | active_high | OFF (safely LOW); 0.33 V (`digital_io.enable_reset_pg_polarity.value[signal=/PA_EN].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/PA_EN].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/PA_EN].state_during_config` |
| /MIX_ENBL | /MIX_ENBL | U29.7 (F); ground U29.8 at 0.5 mm | active_low | Bias DISABLED (pulled HIGH; LO stage still draws 170 mA typ); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/MIX_ENBL].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/MIX_ENBL].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/MIX_ENBL].state_during_config` |
| /ADF_CE | /ADF_CE | U1.13 (F); ground U1.11 at 1.19 mm | active_high | ENABLED early (23..32 mA, registers uninitialized until SPI init); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/ADF_CE].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/ADF_CE].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/ADF_CE].state_during_config` |
| /fpga/ADC_OE1 | /fpga/ADC_OE1 | U8.58 (F); ground U8.65 at 1.7 mm | active_low | Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE1].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE1].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE1].state_during_config` |
| /fpga/ADC_OE2 | /fpga/ADC_OE2 | U8.23 (F); ground U8.65 at 1.7 mm | active_low | Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE2].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE2].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_OE2].state_during_config` |
| /fpga/ADC_SHDN1 | /fpga/ADC_SHDN1 | U8.59 (F); ground U8.65 at 1.73 mm | active_high | Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN1].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN1].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN1].state_during_config` |
| /fpga/ADC_SHDN2 | /fpga/ADC_SHDN2 | U8.22 (F); ground U8.65 at 1.73 mm | active_high | Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V); 3.366 V (`digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN2].config_voltage_v`) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN2].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/ADC_SHDN2].state_during_config` |
| /fpga/RESET | /fpga/RESET | R14.2 (F); ground SW2.2 at 2.25 mm | active_low | high_released (4700 ohm external pull-up to /3V3D) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/RESET].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/RESET].state_during_config` |
| /fpga/PROG_B | /fpga/PROG_B | R112.2 (F); ground U40.4 at 3.27 mm | active_low | high_released (4700 ohm external pull-up to /3V3D) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/PROG_B].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/PROG_B].state_during_config` |
| /fpga/INIT_B | /fpga/INIT_B | R117.2 (F); ground C195.2 at 1.92 mm | active_low_open_drain | low_during_init_then_high (UG470) | `digital_io.enable_reset_pg_polarity.value[signal=/fpga/INIT_B].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=/fpga/INIT_B].state_during_config` |
| DONE_0 | Net-(D2-K) | D2.1 (F); ground C183.2 at 2.13 mm | active_high_open_drain | low_configuring_d2_lit_then_high (UG470) | `digital_io.enable_reset_pg_polarity.value[signal=DONE_0].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=DONE_0].state_during_config` |
| U33_RESET# | Net-(U33-RESET#) | R72.1 (F); ground U33.15 at 1.67 mm | active_low | high_released (not driven by U30) | `digital_io.enable_reset_pg_polarity.value[signal=U33_RESET#].polarity`, `digital_io.enable_reset_pg_polarity.value[signal=U33_RESET#].state_during_config` |

## 2. Values the procedure needs that no hand-over publishes (finding BU8)

- **per-stage 12 V supply current**: power.yaml rail_load_current publishes each regulator's input current at its whole output load and the board total, not the current of a partly powered board; the limit of a stage is the sum of the published maxima, an upper bound that a fault below it does not trip.
- **polarity of the regulator and amplifier enable and power-good nets**: digital_io enable_reset_pg_polarity lists the FPGA-driven signals only; the nets Net-(U11-V_ENABLE), Net-(U16-V_ENABLE), Net-(U23-EN), Net-(U23-PG) have no published polarity or level (the held-low state of the U23 EN net and the U25 EN from U23 power-good are named only in sequencing's reached_by text).
- **expected level of a rail that must stay off in a stage**: sequencing publishes which rails are off (rails_off) and the charge left after a removal, not a leakage level or limit for a probe on an off rail.

Not staged: FT2232H CLKOUT (60 MHz) and the USB state: needs the USB cable and the FIFO mode; sequencing's `usb` state (12 V off, USB plugged) is not screened, so it is not a stage.

## 3. Test point access (BRU-01, findings BU1 to BU3)

Selected from the live netlist: 79 nets (by class clock 10, config 28, enable 10, power_good 1, rail 11, reset 2, supply 17); 14 excluded with a reason in `analysis/bringup/coverage.yaml`. Rails: 11, of which 11 have no dedicated test point (`PLAN.md` Rule 9: out of range, BU1). Dedicated test points in the board file: 0. Nets reached only at an IC pad: 14. Nets whose nearest ground pad is beyond the 5.0 mm screening distance (this analysis's criterion, not a rule of `PLAN.md`): 3. Nets the board file joins differently from the schematic: 6. Parts with no footprint yet: 7. Pads on an RF trace, the VCO tune line, the PLL loop filter or an IF input: 0.

The probe pad is a pad the board file puts on the net, and its ground pad is the nearest pad the board file puts on GND; where the board file differs from the schematic (finding BU3) the board file decides what a probe touches.

| Net | Class | Probe pad (board file) | Finding |
|---|---|---|---|
| /10V | rail | C21.1 (B); ground C21.2 at 0.9 mm | BU1, BU3 |
| /1V0 | rail | C187.1 (B); ground C187.2 at 0.9 mm | BU1 |
| /1V8 | rail | C190.1 (B); ground C190.2 at 0.9 mm | BU1 |
| /3V0 | rail | C93.1 (F); ground C93.2 at 1.7 mm | BU1 |
| /3V3A | rail | C15.1 (B); ground C15.2 at 0.9 mm | BU1 |
| /3V3D | rail | J2.13 (both sides); ground J2.14 at 2.54 mm | BU1 |
| /3V8 | rail | R34.1 (F); ground R35.2 at 1.5 mm | BU1, BU3 |
| /5V | rail | FB2.1 (F); ground R4.2 at 1.51 mm | BU1 |
| /ADC_CLK | clock | R21.2 (B); ground R50.2 at 4.85 mm | BU2 |
| /ADF_CE | enable | U1.13 (F); ground U1.11 at 1.19 mm | BU2 |
| /ADF_CLK | config | R130.2 (F); ground C100.2 at 1.92 mm |  |
| /ADF_CLK_REF | clock | R16.1 (F); ground C86.2 at 3.91 mm |  |
| /ADF_DATA | config | U1.15 (F); ground U1.11 at 1.87 mm | BU2 |
| /ADF_LE | config | U1.16 (F); ground U1.11 at 2.3 mm | BU2 |
| /ADF_MUXOUT | config | U1.17 (F); ground U1.11 at 2.76 mm | BU2 |
| /ADF_TXDATA | config | U1.12 (F); ground U1.11 at 0.5 mm | BU2 |
| /fpga/adc/3V0 | rail | C223.1 (F); ground C223.2 at 0.9 mm | BU1 |
| /fpga/ADC_OE1 | enable | U8.58 (F); ground U8.65 at 1.7 mm | BU2 |
| /fpga/ADC_OE2 | enable | U8.23 (F); ground U8.65 at 1.7 mm | BU2 |
| /fpga/ADC_SHDN1 | enable | U8.59 (F); ground U8.65 at 1.73 mm | BU2 |
| /fpga/ADC_SHDN2 | enable | U8.22 (F); ground U8.65 at 1.73 mm | BU2 |
| /FPGA_CLK | clock | R13.1 (F); ground U6.2 at 4.26 mm |  |
| /fpga/CLKOUT | clock | U33.32 (F); ground U33.25 at 3.5 mm | BU2 |
| /fpga/FT_TCK | config | R84.1 (F); ground U33.35 at 2.89 mm |  |
| /fpga/FT_TDI | config | R88.1 (F); ground U33.35 at 3.39 mm |  |
| /fpga/FT_TDO | config | JP2.2 (F); ground U33.47 at 4.57 mm | BU2 |
| /fpga/FT_TMS | config | JP1.2 (F); ground U33.47 at 2.65 mm |  |
| /fpga/INIT_B | config | R117.2 (F); ground C195.2 at 1.92 mm |  |
| /fpga/M0 | config | R110.2 (B); ground R114.2 at 1.58 mm |  |
| /fpga/M1 | config | R114.1 (B); ground R114.2 at 0.9 mm |  |
| /fpga/M2 | config | R115.1 (B); ground R115.2 at 0.9 mm |  |
| /fpga/PROG_B | config | R112.2 (F); ground U40.4 at 3.27 mm |  |
| /fpga/RESET | reset | R14.2 (F); ground SW2.2 at 2.25 mm |  |
| /fpga/SPI_CLK | config | U42.1 (F); ground C252.2 at 1.79 mm | BU2 |
| /fpga/SPI_CS | config | R118.2 (B); ground C194.2 at 4.56 mm | BU2 |
| /fpga/SPI_MISO | config | U40.2 (F); ground U40.9 at 2.2 mm | BU2 |
| /fpga/SPI_MOSI | config | U40.5 (F); ground U40.9 at 2.23 mm | BU2 |
| /fpga/TCK | config | JP4.1 (F); ground C170.2 at 4.81 mm | BU2 |
| /fpga/TDI | config | JP3.1 (F); ground U33.47 at 3.68 mm |  |
| /fpga/TDO | config | JP2.1 (F); ground C170.2 at 4.52 mm | BU2 |
| /fpga/TMS | config | JP1.1 (F); ground U33.47 at 2.5 mm |  |
| /fpga/usb/1V8 | supply | C152.1 (B); ground C152.2 at 0.9 mm |  |
| /fpga/usb/USB_5V | supply | R82.1 (B); ground R83.2 at 1.08 mm |  |
| /MIX_ENBL | enable | U29.7 (F); ground U29.8 at 0.5 mm | BU2 |
| /mixer/5VF | supply | C108.2 (B); ground C108.1 at 0.9 mm |  |
| Net-(C49-Pad1) | supply | C49.1 (F); ground C49.2 at 0.9 mm |  |
| Net-(C58-Pad1) | supply | C58.1 (F); ground C58.2 at 0.9 mm |  |
| Net-(C64-Pad1) | supply | CON2.1 (both sides); ground C64.2 at 5.31 mm | BU2 |
| Net-(D2-K) | config | D2.1 (F); ground C183.2 at 2.13 mm |  |
| Net-(U10-VCC) | supply | C28.1 (F); ground C28.2 at 0.9 mm |  |
| Net-(U11-V_ENABLE) | enable | R22.1 (F); ground C49.2 at 1.33 mm |  |
| Net-(U11-VCC) | supply | L2.1 (F); ground C49.2 at 1.23 mm |  |
| Net-(U13-VCC) | supply | C206.1 (F); ground C206.2 at 0.9 mm |  |
| Net-(U14-VCC1) | supply | C301.2 (F); ground C301.1 at 0.9 mm |  |
| Net-(U14-VCC2) | supply | C302.2 (B); ground C302.1 at 0.9 mm |  |
| Net-(U16-V_ENABLE) | enable | R23.1 (F); ground C58.2 at 1.4 mm |  |
| Net-(U16-VCC) | supply | L4.1 (F); ground C58.2 at 1.27 mm |  |
| Net-(U1-VP) | supply | C6.1 (F); ground C6.2 at 0.9 mm |  |
| Net-(U23-EN) | enable | no pad | BU3 |
| Net-(U23-PG) | power_good | R104.2 (B); ground C18.2 at 5.43 mm | BU2 |
| Net-(U30C-IO_L3P_T0_DQS_PUDC_B_14) | config | R70.1 (B); ground R70.2 at 0.9 mm |  |
| Net-(U30D-IO_L7N_T1_34) | config | R130.1 (F); ground C100.2 at 2.24 mm |  |
| Net-(U33-BDBUS0) | config | R84.2 (F); ground U33.35 at 2.02 mm |  |
| Net-(U33-BDBUS1) | config | R88.2 (F); ground U33.35 at 2.69 mm |  |
| Net-(U33-BDBUS3) | config | R85.2 (F); ground U33.47 at 2.99 mm |  |
| Net-(U33-RESET#) | reset | R72.1 (F); ground U33.15 at 1.67 mm |  |
| Net-(U33-VPHY) | supply | C211.1 (F); ground C211.2 at 0.9 mm |  |
| Net-(U33-VPLL) | supply | C212.1 (F); ground C212.2 at 0.9 mm |  |
| Net-(U6-CLK0) | clock | R13.2 (F); ground U6.2 at 4.53 mm | BU2 |
| Net-(U6-CLK1) | clock | R16.2 (F); ground C86.2 at 4.32 mm |  |
| Net-(U6-CLK2) | clock | R15.2 (F); ground C86.2 at 6.0 mm | BU2 |
| Net-(U6-FIN) | clock | R19.2 (F); ground C82.2 at 2.12 mm | BU3 |
| Net-(U6-VDD) | supply | C1.1 (B); ground C1.2 at 0.9 mm |  |
| Net-(U8-MUX) | clock | R21.1 (B); ground C31.2 at 4.53 mm | BU2 |
| Net-(U9-VCC) | supply | C179.1 (F); ground C179.2 at 0.9 mm |  |
| Net-(Y2-OUT) | clock | R19.1 (F); ground Y2.2 at 1.83 mm | BU3 |
| /PA_EN | enable | R300.2 (F); ground R300.1 at 0.9 mm |  |
| /power/12V | rail | C89.1 (F); ground C89.2 at 1.5 mm | BU1, BU3 |
| /power/5V6 | rail | R36.1 (F); ground R37.2 at 1.17 mm | BU1 |

## 4. The three rail-isolation options (BRU-02), none recommended

Stated with the same fields for each option (`PLAN.md` section 5). Powered states are matched to the sequencing states by the set of powered rails; only `safe` is safe. The choice of option, the break positions and the element ratings are the user's.

### Option (a): one break per regulator output feeding the FPGA, placed after the regulator's feedback sense point, using a 0 Ω resistor or an existing bead on high-current rails rather than a solder jumper

- Breaks: 3.
  - a-1V0 on /1V0: regulator U17; sense point R32.1 on Net-(U17-FB); element a 0 ohm resistor; rail 0.397 A typical and 0.634 A maximum (`power.rail_load_current.value.rails`), of which the FPGA 0.397 and 0.634 A (`power.rail_load_current.value.loads`); 9 FPGA pins, 1 supervisor sense pins, 0 other pins and 10 capacitors on the net; set by the layout pass; the netlist holds one net per rail.
  - a-1V8 on /1V8: regulator U23; sense point R45.1 on Net-(U23-ADJ); element a 0 ohm resistor; rail 0.150 A typical and 0.324 A maximum (`power.rail_load_current.value.rails`), of which the FPGA 0.150 and 0.324 A (`power.rail_load_current.value.loads`); 5 FPGA pins, 1 supervisor sense pins, 0 other pins and 10 capacitors on the net; set by the layout pass; the netlist holds one net per rail.
  - a-3V3D on /3V3D: regulator U25; sense point internal to U25 (fixed output, no external divider in the netlist); element a 0 ohm resistor; the existing beads on this net (FB1, FB12, FB14) feed other parts, not the FPGA pins; rail 0.133 A typical and 0.618 A maximum (`power.rail_load_current.value.rails`), of which the FPGA 0.009 and 0.020 A (`power.rail_load_current.value.loads`); 23 FPGA pins, 0 supervisor sense pins, 24 other pins and 25 capacitors on the net; set by the layout pass; the netlist holds one net per rail.
- Regulators touched: U17, U23, U25.
- Parts on the nets of the breaks: 28 (CON1, FB1, FB12, FB14, J2, L5, R10, R110, R111, R112, R117, R118, R14, R32, R45, R69, R72, R73, U17, U23, U25, U30, U32, U33, U40, U50, U51, U8).
- Stages it allows: a1 regulators on, FPGA isolated; a2 breaks closed together.
- Powered states it creates (4), matched to `sequencing.safe_powered_states`:
  - a-s1 12 V on, all FPGA rail breaks open: the regulators U17, U23, U25 run, the FPGA pins of 1V0, 1V8, 3V3D are unpowered: rails on 10V, 12V, 1V0, 1V8, 3V0, 3V3A, 3V3D, 3V8, 5V, 5V6, ADC_3V0; not judged (nearest D3ARP: unsafe; a part of a powered rail is left unpowered by the break: sequencing judges rails, not the pins of one part).
  - a-s2 all breaks closed together (power off first); the ramp passes D1ARP: rails on 10V, 12V, 1V0, 3V0, 3V3A, 3V8, 5V, 5V6, ADC_3V0; sequencing state D1ARP: unsafe.
  - a-s3 all breaks closed together (power off first); the ramp passes D2ARP: rails on 10V, 12V, 1V0, 1V8, 3V0, 3V3A, 3V8, 5V, 5V6, ADC_3V0; sequencing state D2ARP: unsafe.
  - a-s4 all breaks closed together, settled: D3ARP: rails on 10V, 12V, 1V0, 1V8, 3V0, 3V3A, 3V3D, 3V8, 5V, 5V6, ADC_3V0; sequencing state D3ARP: unsafe.
- Judged by sequencing: 0 safe, 3 unsafe, 0 not screened, 1 not judged; finding BU5.
- Not allowed: 1 of 3 FPGA rail breaks closed, the others open (3 combinations): PLAN.md section 5: FPGA rail breaks are closed together with power off, never one at a time; 2 of 3 FPGA rail breaks closed, the others open (3 combinations): PLAN.md section 5: FPGA rail breaks are closed together with power off, never one at a time.
- Not in any hand-over or the netlist: rating of the break element (a 0 ohm resistor or bead): no hand-over publishes a current rating or a resistance; the user picks the part (PLAN.md section 7); position of each break and which side each load sits on: layout decision, not in the netlist (one net per rail).

### Option (b): one break between the RF/PA supply and the digital side

- Breaks: 1.
  - b-12V on /power/12V: regulator U19, U21 (RF/PA side)  |  U17, U18 (digital side); sense point not applicable: the break is on the 12 V input net, ahead of every regulator's feedback network; element a 0 ohm resistor or a bead rated for the 12 V input current (power.yaml input_12v); rail 0.673 A typical and 1.232 A maximum (`power.rail_load_current.value.rails`), of which the FPGA 0.000 and 0.000 A (`power.rail_load_current.value.loads`); 0 FPGA pins, 0 supervisor sense pins, 6 other pins and 6 capacitors on the net; set by the layout pass; the netlist holds one 12 V net.
- Regulators touched: U17, U18, U19, U21.
- Parts on the nets of the breaks: 6 (FB11, R25, U17, U18, U19, U21).
- Stages it allows: b1 digital side; b2 RF/PA side; b3 both sides.
- Powered states it creates (5), matched to `sequencing.safe_powered_states`:
  - b-s1 digital side only: 12 V on the digital branch, RF/PA branch not supplied: rails on 12V, 1V0, 1V8, 3V0, 3V3A, 3V3D, 3V8, ADC_3V0; not judged (nearest D3A: unsafe; no state of sequencing powers this set of rails).
  - b-s2 RF/PA side only: 12 V on the RF/PA branch, digital branch not supplied: rails on 10V, 12V, 5V, 5V6; not judged (nearest D0P: unsafe; no state of sequencing powers this set of rails).
  - b-s3 both sides joined (break closed); the ramp passes D1ARP: rails on 10V, 12V, 1V0, 3V0, 3V3A, 3V8, 5V, 5V6, ADC_3V0; sequencing state D1ARP: unsafe.
  - b-s4 both sides joined (break closed); the ramp passes D2ARP: rails on 10V, 12V, 1V0, 1V8, 3V0, 3V3A, 3V8, 5V, 5V6, ADC_3V0; sequencing state D2ARP: unsafe.
  - b-s5 both sides joined, settled: D3ARP: rails on 10V, 12V, 1V0, 1V8, 3V0, 3V3A, 3V3D, 3V8, 5V, 5V6, ADC_3V0; sequencing state D3ARP: unsafe.
- Judged by sequencing: 0 safe, 3 unsafe, 0 not screened, 2 not judged; finding BU6.
- Not allowed: nothing is ruled out by `PLAN.md` for this option.
- Not in any hand-over or the netlist: rating of the break element (a 0 ohm resistor or bead): no hand-over publishes a current rating or a resistance; the user picks the part (PLAN.md section 7); position of each break and which side each load sits on: layout decision, not in the netlist (one net per rail).
- Note: a single break at the 12 V net splits the regulators fed from it; the 3V0 RF rail is made by U20 from 3V8 (digital side), so it stays on the digital side; putting it on the RF/PA side takes a second break on U20's input.

### Option (c): no breaks, current-limited bench supply only

- Breaks: 0.
- Regulators touched: none.
- Parts on the nets of the breaks: 0 (none).
- Stages it allows: c1 whole board on 12 V.
- Powered states it creates (3), matched to `sequencing.safe_powered_states`:
  - c-s1 12 V from the bench supply, no breaks; the ramp passes D1ARP: rails on 10V, 12V, 1V0, 3V0, 3V3A, 3V8, 5V, 5V6, ADC_3V0; sequencing state D1ARP: unsafe.
  - c-s2 12 V from the bench supply, no breaks; the ramp passes D2ARP: rails on 10V, 12V, 1V0, 1V8, 3V0, 3V3A, 3V8, 5V, 5V6, ADC_3V0; sequencing state D2ARP: unsafe.
  - c-s3 12 V from the bench supply, settled: D3ARP: rails on 10V, 12V, 1V0, 1V8, 3V0, 3V3A, 3V3D, 3V8, 5V, 5V6, ADC_3V0; sequencing state D3ARP: unsafe.
- Judged by sequencing: 0 safe, 3 unsafe, 0 not screened, 0 not judged; finding BU4.
- Not allowed: nothing is ruled out by `PLAN.md` for this option.
- Not in any hand-over or the netlist: bench supply current limit per stage: set in BRU-03 from power.yaml; this option adds no part.

## 5. RF access and bench measurements (BRU-04, findings BU9 and BU10)

RF access is by u.FL taps only (`PLAN.md` section 5). The board file has 3 connector footprints (P1, P2, U15) and no u.FL footprint: 3 of 16 reading points have a connector on the net today and 13 have none.

| Chain | Position | Net | Why a reading is needed | Connector today | Asked for by |
|---|---|---|---|---|---|
| TX | 1 | Net-(U10-RFOUT) | (powered) pin of the powered IC U10 | none |  |
| TX | 5 | Net-(U14-RFIN) | (powered) pin of the powered IC U14 | none |  |
| TX | 6 | Net-(U14-RFOUT) | (powered) pin of the powered IC U14 | none |  |
| TX | 7 | Net-(U15-Pad1) | (connector) U15 is a connector footprint on the net; (finding) named by the measurement of R5, R10, R17, R18, R24, SP3, SP5 | U15 | R5, R10, R17, R18, R24, SP3, SP5 |
| LO | 3 | /LO | (balun) last single-ended net before the balanced pair Net-(U26-OUTP); (finding) named by the measurement of R6, R18 | none | R6, R18 |
| RX1 | 1 | Net-(U11-RF_IN) | (powered) pin of the powered IC U11; (connector) P1 is a connector footprint on the net | P1 |  |
| RX1 | 2 | Net-(U11-RF_OUT) | (powered) pin of the powered IC U11 | none |  |
| RX1 | 3 | Net-(U9-RFIN) | (powered) pin of the powered IC U9 | none |  |
| RX1 | 4 | Net-(U9-RFOUT) | (powered) pin of the powered IC U9 | none |  |
| RX1 | 5 | /RF1 | (balun) last single-ended net before the balanced pair Net-(U27-OUTP) | none |  |
| RX2 | 1 | Net-(U16-RF_IN) | (powered) pin of the powered IC U16; (connector) P2 is a connector footprint on the net | P2 |  |
| RX2 | 2 | Net-(U16-RF_OUT) | (powered) pin of the powered IC U16 | none |  |
| RX2 | 3 | Net-(U13-RFIN) | (powered) pin of the powered IC U13 | none |  |
| RX2 | 4 | Net-(U13-RFOUT) | (powered) pin of the powered IC U13 | none |  |
| RX2 | 5 | /RF2 | (balun) last single-ended net before the balanced pair Net-(U28-OUTP) | none |  |
| PLL | 2 | Net-(U1-RFINA) | (powered) pin of the powered IC U1; (finding) named by the measurement of R5, R10 | none | R5, R10 |

12 balanced nets cannot take a tap and are read at the single-ended net before the balun: Net-(U26-OUTP), Net-(U26-OUTN), Net-(U29-LOIP), Net-(U29-LOIN), Net-(U27-OUTP), Net-(U27-OUTN), Net-(U29-RF2+), Net-(U29-RF2-), Net-(U28-OUTP), Net-(U28-OUTN), Net-(U29-RF1+), Net-(U29-RF1-).

Bench measurements asked for by open findings (`spec/findings.yaml` `answered_by` and `options`): 39; 11 with access to every net they name today, 10 with at least one net without access, 18 naming no net the survey can screen.

| Finding | Severity | Instrument | Access today | Nets named | Without access |
|---|---|---|---|---|---|
| P2 | B | not named in the finding | partly | /power/12V, /1V0, /3V8, /power/5V6, /10V, /5V, /1V8, /3V3A, /3V3D, /3V0, /fpga/adc/3V0 | /power/12V, /3V8, /10V |
| P18 | B | not named in the finding | partly | /power/12V, /1V0, /3V8, /power/5V6, /10V, /5V, /1V8, /3V3A, /3V3D, /3V0, /fpga/adc/3V0 | /power/12V, /3V8, /10V |
| P22 | B | oscilloscope, LCR meter, meter | not stated | none named |  |
| P23 | B | oscilloscope | yes | /3V3D |  |
| P26 | B | not named in the finding | not stated | none named |  |
| P28 | B | meter | yes | /3V3D |  |
| R4 | B | not named in the finding | not stated | none named |  |
| R5 | B | not named in the finding | partly | Net-(U1-RFINA), Net-(U15-Pad1) | Net-(U1-RFINA) |
| R6 | B | not named in the finding | none | /LO | /LO |
| R10 | B | network analyser | partly | Net-(U1-RFINA), Net-(U15-Pad1) | Net-(U1-RFINA) |
| R11 | B | not named in the finding | not surveyed | Net-(U29-VSET) |  |
| R12 | C | not named in the finding | not stated | none named |  |
| R15 | C | not named in the finding | not stated | none named |  |
| R17 | C | spectrum analyser | yes | Net-(U15-Pad1) |  |
| R18 | B | not named in the finding | partly | /LO, Net-(U15-Pad1) | /LO |
| R19 | C | network analyser | not stated | none named |  |
| R23 | C | not named in the finding | none | Net-(U29-LOIP), Net-(U29-RF1+) | Net-(U29-LOIP), Net-(U29-RF1+) |
| R24 | C | spectrum analyser | yes | Net-(U15-Pad1) |  |
| T6 | B | not named in the finding | not stated | none named |  |
| T10 | C | not named in the finding | not stated | none named |  |
| I11 | C | not named in the finding | not stated | none named |  |
| P36 | B | not named in the finding | not stated | none named |  |
| P40 | B | oscilloscope | none | /ADF_MUXOUT | /ADF_MUXOUT |
| CK1 | B | not named in the finding | not stated | none named |  |
| CK4 | C | not named in the finding | not stated | none named |  |
| SN1 | C | not named in the finding | yes | /5V, /3V3A, /3V3D |  |
| SN2 | C | not named in the finding | yes | /5V, /3V3A |  |
| SN3 | C | not named in the finding | yes | /3V0 |  |
| SN5 | C | not named in the finding | not stated | none named |  |
| SQ1 | C | oscilloscope | yes | /1V0, /1V8, /3V3D, /fpga/adc/3V0 |  |
| SQ2 | C | oscilloscope | partly | /1V8, Net-(U23-EN) | Net-(U23-EN) |
| SQ3 | B | oscilloscope | partly | /3V8, /3V0, /fpga/adc/3V0 | /3V8 |
| SQ4 | C | not named in the finding | not stated | none named |  |
| SQ5 | B | oscilloscope | not stated | none named |  |
| SQ6 | C | not named in the finding | not stated | none named |  |
| SQ7 | C | oscilloscope | yes | /1V0, /1V8, /fpga/INIT_B, Net-(D2-K) |  |
| SP2 | C | not named in the finding | not stated | none named |  |
| SP3 | C | not named in the finding | yes | Net-(U15-Pad1) |  |
| SP5 | C | not named in the finding | yes | Net-(U15-Pad1) |  |

## 6. verify_on_bringup

(empty: the checklist and the finding dispositions are filled by Step 5 of the plan, not by this analysis.)
