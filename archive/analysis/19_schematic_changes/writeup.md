---
title: "Schematic changes on both boards: the record for Update PCB"
---

# 1. Question and answer

Which schematic changes are applied to the 2-RX (`kicad/`) and 1-RX (`kicad-1rx/`) boards, why, on whose
decision, with what evidence, and what does the user do in Update PCB on each board?

- **{{fact:n_items}} applied changes**, covering all {{fact:rows_total}} applied rows of the three change
  files (par-12 {{fact:rows_par12}} rows in `parts/par03_changes.csv`, rx1-03 {{fact:rows_rx1}} rows in
  `parts/rx1_changes.csv`, par-17 {{fact:rows_par17}} rows in `parts/par17_changes.csv`) plus the par-04
  part-number fields. {{fact:n_not_applied}} option rows of `parts/rx1_changes.csv` are not applied
  (section 2). Every item's status is read from its row of `docs/board-changes.md`, and the commit it
  names exists.
- **Every netlist difference is a row.** The netlists of four git states (section 2) were exported again
  for this report. Each directive's difference contains only parts named by its rows, and par-04's
  difference is fields only (section 7).
- **Strict BOM passes on both boards** (`parts/bom.py --offline --check`, no `--defer`): 2-RX
  {{fact:bom_2rx}}; 1-RX {{fact:bom_1rx}}.
- **Neither board file has had Update PCB yet.** Neither PCB carries C308, U50, U51 or R306 (board files
  untouched: {{fact:pcb_untouched}}). Update PCB will make these changes. 2-RX: {{fact:up_2rx}}. 1-RX:
  {{fact:up_1rx}}. Section 8 lists the changes and gives the checklist for each board.

- **par-20: the 2-RX ADC is the LTC2292IUP#PBF at U8 again** (section 10). par-16's AD9238 change is undone
  and kept as the fallback. {{fact:par20_summary}}.

Nothing under `kicad/` or `kicad-1rx/` was written for this report. Placement, routing and every open
decision (section 9) stay yours.

{{fact:outline_md}}

# 2. Inputs and method

Target set: not used. This report records schematic changes; it computes no performance number. The
strict BOM check takes `board_quantity` from the default set.

Sources: the three change files above, `docs/board-changes.md`, the Logs of par-04, par-12 and rx1-03,
and `runs/par-17/notes.md`. The curated text of each item (why, decision, evidence, fit) is in
`analysis/19_schematic_changes/register.yaml`, which names its csv rows and its board-changes row.
`figures.py` stops the build if any of these hold:

- an applied csv row belongs to no item, or to two;
- a cited board-changes row is missing or names no commit;
- the list of rows not applied differs from `NOT_APPLIED` in `tests/test_rx1_netlist.py`.

Git states of the two KiCad folders (extracted with `git archive`, read only):

{{fact:states_md}}

par-04 is S0 to S1 on both boards. par-12 (2-RX) and rx1-03 (1-RX) are S1 to S2. par-17 is S2 to S3 on
both boards. P0 and P1 (2-RX only, section 10) are the tree before par-16's schematic commit and that commit.
Methods:

- **Netlists.** `kicad-cli sch export netlist` of each state.
- **Sheet images.** `kicad-cli sch export pdf` of each state, rendered with Ghostscript. The crop region
  is the same for both states, and the changed parts are boxed in red. The helpers are from par-13
  (`sch_geom.py`).
- **Board images.** The board files today, read headless with pcbnew (par-13 `board_geom.py`). Update
  PCB has not touched them.
- **Update PCB list.** The schematic today compared with the board file. Only what the directives changed
  is listed (the schematic at S0 compared with today). Upstream sheet and board footprint-name
  differences are left out: {{fact:up_2rx_mismatch}} on the 2-RX and {{fact:up_1rx_mismatch}} on the
  1-RX.

Option rows of `parts/rx1_changes.csv` that the 1-RX schematic does not apply:

{{fact:not_applied_md}}

# 3. par-04: part-number fields, both boards

{{fact:items_par04}}

{{table:par04_fields.csv}}

The netlist lists the second instance of `rx.kicad_sch` under its own references: {{fact:p04_rx2}}.
Without those the difference is {{fact:p04_minus_rx2}}. The par-04 Log counts {{fact:p04_log_2rx}}
(2-RX) and {{fact:p04_log_1rx}} (1-RX). The part counts agree with the Log. The edit counts do not: the
Log has 27 more on each board. This report did not find the cause. The netlist shows a field only when
it has a value that changed, so `apply_fields.py` may count writes that leave no trace in the netlist
(this is not checked). Every field the netlist shows is in the table above, and nothing else changed.

![Fields written by par-04, per field and board](build/par04_fields.png)

# 4. 2-RX board: par-12

par-12 applied the par-03 choices that change more than fields to `kicad/`: L5-L7, Y2 and R19, U21, U12,
and the two supervisors the user chose in rx1-05. It was accepted on 2026-12-02. The user moves U12 by
hand with `kicad_ipc.py` after Update PCB.

{{fact:items_2rx}}

# 5. 1-RX board: rx1-03

rx1-03 applied the rx1-02 changes, the rx1-05 power-order fixes and the par-12 parts to `kicad-1rx/`. It
was accepted on 2026-12-02; A16 is kept as a lay-03 bring-up probe.

{{fact:items_1rx}}

# 6. par-17: both boards

par-17 made three changes the user decided on 2026-12-02: the U21 divider, the SW1/SW2 footprint, and the
removal of `--defer` from `parts/bom.py`. The last is a tool change, not a schematic change; its result is
the strict BOM check of section 7.

{{fact:items_par17}}

**Footprint check (step 4).** The library file read is `{{fact:sw_lib}}`. Datasheet page: dk-b3u-1000p
p.2.

{{table:sw_check.csv}}

The EVP-AWBA2A origin is pad 1, but the B3U-1000P origin is the body centre. Update PCB keeps the origin,
so pad 1 lands on a neighbour ({{fact:sw_overlaps}}) and touches the /3V3D copper. Shift each switch
+{{fact:sw_shift}} mm in x: SW1 to {{fact:sw_sw1_new}}, SW2 to {{fact:sw_sw2_new}}. After the shift
nothing overlaps; the closest courtyard gap is {{fact:sw_min_gap}} mm. The switches and their neighbours
are {{fact:sw_identical}} on the two boards.

The courtyards here are pcbnew bounding boxes, which include the 0.05 mm line width. So the U40 gaps read
about 0.05 mm smaller than in the step 4 notes (1.16 and 1.08 mm). The pad overlap here is measured on the
smaller axis; the step 4 notes give the 0.6 mm x-overlap.

{{table:sw_fit.csv}}

![SW1 and SW2: today, after Update PCB and shifted](build/sw_fit.png)

**U21 divider.** VOUT = 1.185 V x (1 + 150k / 20k) = {{fact:div_vout}} V ({{fact:div_err}} % from 10 V;
ti-tps7a49-datasheet p.6). The divider current is {{fact:div_i}} uA, against {{fact:div_old_i}} uA with
15k / 2k and the 5 uA minimum (p.14).

# 7. Checks run and their results

{{table:checks.csv}}

# 8. Update PCB, each board

**2-RX (`kicad/fmcw3.kicad_pcb`): what the change list will show.**

{{fact:up_2rx_md}}

**2-RX checklist.**

{{fact:check_2rx_md}}

**1-RX (`kicad-1rx/fmcw3_1rx.kicad_pcb`): what the change list will show.**

{{fact:up_1rx_md}}

All 1-RX value changes: {{fact:up_values_1rx}}.

Parts marked not fitted on the 1-RX: {{fact:up_dnp_1rx}}.

**1-RX checklist.**

{{fact:check_1rx_md}}

# 9. Open decisions and next actions

{{table:decisions.csv}}

Next actions for you:

1. Do Update PCB on each board with its checklist, then run DRC and save.
2. Decide the open items above. The recommendations are labelled; the choices are yours.

3. Buy the LTC2292IUP#PBF (stock is rechecked in par-21). If it cannot be bought, the AD9238 schematic is
   the fallback of section 10.

# 10. par-20: the 2-RX ADC back to the LTC2292IUP#PBF

par-16 had changed `kicad/` to the AD9238 (U8, U39, straps, series arrays, clamps, a second bus on U30).
You decided on 2026-12-03 to go back to the LTC2292IUP#PBF: parts can be bought through JLC global sourcing,
the LTC2292 is in DigiKey stock (334 on 2026-12-03), and the board, layout and firmware were designed around
it. par-20 restored `kicad/adc`, `clock` and `fpga` from the tree before par-16 (`git checkout 4e30259^`,
commit e732cd8). par-17 changed other sheets and stays.

{{fact:par20_summary}}. The check is in section 7 (row "2-RX ADC revert"): the netlists of the tree before
par-16 and of today are compared part by part and net by net, and every part that differs from par-16's tree
belongs to a group below.

![Sheet adc of the 2-RX: par-16's AD9238 (left, commit 4e30259) and today (right); the changed parts boxed in red.](build/sch_par20.png)

**What went back.** Each line covers rows of `parts/adc2rx_changes.csv` (all 53 rows are in one line).

{{fact:revert_md}}

**What is kept as the fallback, and where.** The AD9238 work is not deleted. If the LTC2292 cannot be bought,
the schematic to return to is commit 4e30259; doing so is a new directive.

{{fact:fallback_md}}

The board file is untouched by all of this: no Update PCB was run for par-16, so the PCB never carried the
AD9238 (`runs/par-20/notes.md`, step 1).
