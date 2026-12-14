---
title: "Runbooks: how to rerun and inspect every analysis"
---

# 1. Question

Can a reviewer rerun every analysis of this repository, and open each simulation, to check what
was done before approving a deliverable? This report is the index of the {{fact:analyses}} analyses
and their tools, how to open each simulation, the result of running every command of every runbook,
and the known gaps (directive par-19).

# 2. Inputs and assumptions

- No result in this report depends on the target values.
- The runbooks: `analysis/NN_name/README.md` for each analysis, written to
  `analysis/RUNBOOK_TEMPLATE.md` and checked by `tests/test_runbooks.py`.
- The run: `analysis/22_runbooks/run_results.csv`, one row per command with its result and time,
  copied from the par-19 step 3 notes (`runs/par-19/notes.md`, not committed).
- The known gaps: `analysis/22_runbooks/gaps.csv`, each also a line in the runbook of its analysis.

# 3. Method

Step 3 ran every command of each runbook in that folder's documented order and recorded pass or
fail and the time. A rerun that changed a committed result was restored with `git checkout` and
not committed, and the change was recorded as a known gap. `figures.py` reads the three data files
and the runbooks and writes the tables, the figure and the numbers below; it stops if a runbook
lacks one of the six sections.

# 4. Findings

## Result

All {{fact:commands}} commands were run in {{fact:total_time}}. {{fact:passed}} passed,
{{fact:exit1}} exited 1 as its runbook documents, {{fact:passed_changed}} passed but would change a
committed result (restored), and {{fact:failed_total}} failed. Of the failures, {{fact:failed_fixed}} was a
test that expected the old README headings (fixed in step 3) and the others exist on the tree as
committed. No analysis result, model or circuit was changed.

## Index of the analyses

Every analysis rebuilds with `./run tools/build_report.py analysis/<folder>`.

{{table:index.csv}}

## How to open each simulation

None of the {{fact:sims}} LTspice simulations has an openable `.asc` schematic: the netlists are
generated as text at run time inside the container. A simulation is rerun with
`./run --sim sh -c "xvfb-run -a python3 -u analysis/<folder>/<script>.py"` (the exact command is in
each runbook), and its circuit is read in the `netlist()` function the runbook names. Where a
schematic exists the command is `./run --sim-gui ltspice <file>.asc`. The routed boards of
`16_adc_2rx` and the placements of `15_rx1_powerup` open in KiCad.

## Run results by analysis

{{table:by_folder.csv}}

![Time of the commands of each runbook](build/runtime.png)

## Commands that failed

{{table:failed.csv}}

## Reruns that change a stored result

{{table:changed.csv}}

## Known gaps

{{table:gaps_table.csv}}

# 5. Open decisions for the user

1. LTspice schematics: draw an `.asc` for each of the {{fact:sims}} generated-netlist simulations so
   they open with `--sim-gui`. Recommendation: `15_rx1_powerup` and `20_adc_2rx_apply` first, one
   directive per analysis; par-19 draws none.
2. Failing builds and tests (`12_rail_loads`, `13_parts_final`, `14_parts_availability`,
   `19_schematic_changes`): repair them in a separate directive. Recommendation: do it before the
   next report rebuild; par-19 changes no results.
3. Stored results that a rerun changes (`11_board_1rx`, `15_rx1_powerup`, `16_adc_2rx`,
   `20_adc_2rx_apply`): decide per analysis whether to re-record them. Each needs its own review.
