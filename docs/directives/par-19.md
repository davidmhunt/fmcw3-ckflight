# par-19: Runbooks: how to rerun and inspect every analysis and simulation (backfill)
Status: approved
Goal: parts
Node: any
Deliverable: doc
Accept: user
Verify: ./run uv run pytest tests/test_runbooks.py tests/test_manual.py -q && ./run tools/build_all.py --check
Hardware: none

## Goal
Every analysis folder under `analysis/` has a `README.md` runbook that lets the user, in a review
or before approving a deliverable, rerun the analysis and open each simulation or model to check
what was done: the one command that rebuilds it, each simulation step with its command and the
command to open it in a GUI where one exists, the inputs with their sources, the outputs, and the
tests that check the numbers. Each deck carries a "How to reproduce" slide that points at the
runbook, and `MANUAL.md` indexes them. It holds when `tests/test_runbooks.py` passes on every
folder and every command in every runbook has been run and recorded. (Added 2026-12-02 at the
user's request.)

## Steps
1. `analysis/RUNBOOK_TEMPLATE.md` (sections, in order: "Rebuild everything", "Simulations and
   models", "Inputs and sources", "Outputs", "Tests", "Known gaps") and `tests/test_runbooks.py`:
   every `analysis/NN_*` folder has a `README.md` with those sections; every repo path in it
   exists; every command line names an existing script or tool; every `.asc`, `.cir`, `.net` or
   openEMS script in the folder is listed under "Simulations and models"; every `deck.yaml` has a
   "How to reproduce" slide. `analysis/README.md` points to the template.
2. [heavy] Write the runbooks, simulation analyses first: `15_rx1_powerup`, `16_adc_2rx`,
   `20_adc_2rx_apply`, `12_rail_loads`, then `19_schematic_changes`, `14_parts_availability`,
   `13_parts_final`, `11_board_1rx`, `03_sourcing`, `02_pa`, `01_parts`, `00_baseline`. Heavy
   because: each pipeline must be read end to end to say what each script computes, with which
   model and which source, so a reviewer can check it. For each script: what it computes, the
   tool or model (LTspice through spicelib, ngspice, Freerouting, a Python model and its
   equations, kicad-cli), the exact `./run ...` command, the input files and datasheet ids and
   pages, the outputs in `sim/` and `build/`, and the test that checks each headline number. For
   every circuit simulation, the command to open it in the GUI (`./run --sim-gui ltspice
   <file>.asc` or the tool's own) and what to probe; a simulation with no openable schematic is
   listed under "Known gaps" (not drawn here).
3. Run every command each runbook lists (rebuild and per-step), in that folder's documented order,
   and record pass or fail with the time each took in `runs/par-19/notes.md`. A command that fails
   gets the runbook fixed if the runbook was wrong, or a "Known gaps" line if the pipeline is
   broken. If a rerun changes any committed result (`sim/*.json`, csv, a report number), stop and
   record it under "Known gaps" without committing the changed result; analysis results are not
   changed in this directive.
4. Add a "How to reproduce" slide to every `deck.yaml` (the rebuild command, the per-simulation
   commands, the GUI command, and the runbook path), and rebuild every report (`./run
   tools/build_all.py`).
5. `MANUAL.md`: a section "Analyses: how to reproduce" with one row per analysis (folder, what it
   answers, rebuild command, simulation tools, runbook path). `tests/test_manual.py` keeps passing.
6. Report and deck `analysis/22_runbooks` (goal rule "Reports"): the index of analyses and their
   tools, how to open each simulation, the run results from step 3, and the known gaps.

## Acceptance
- Every `analysis/NN_*` folder has a `README.md` runbook with the six sections, and
  `tests/test_runbooks.py` checks it.
- Every command in every runbook was run, with the pass or fail and time in `runs/par-19/notes.md`
  and the `22_runbooks` report; no committed analysis result changed.
- Every circuit simulation names the command that opens it in a GUI, or is listed as a known gap.
- Every deck has a "How to reproduce" slide; `MANUAL.md` indexes the runbooks.

## Review
- Open `analysis/15_rx1_powerup/README.md` and `analysis/16_adc_2rx/README.md`: follow one
  simulation from its command to its output and its test.
- Open `reports/22_runbooks_ppt.pdf`: the index, the run results and the known gaps.

## Out of scope
- Changing any analysis result, model or circuit.
- Drawing new LTspice schematics for simulations that have none (listed as known gaps).
- Analyses in other goals (each carries its own runbook under that goal's rule).

## Rules
- Use Read, Grep, Edit and Write for files; Bash runs programs only.

## Allowed commands
- `./run *`

## Log
