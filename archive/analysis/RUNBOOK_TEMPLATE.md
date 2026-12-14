# NN_name: runbook

Start a new analysis with `./run python3 tools/new_analysis.py NN name`: it writes this runbook (with `NN_name` filled in), the
driver `run.py`, `review.yaml` (the data of the deck), `coverage.yaml` (the survey), `writeup.md`, `freshness.yaml` and the test
stubs. Or copy this file to `analysis/NN_name/README.md` and fill every section. `tests/test_runbooks.py` checks the sections below,
in this order ("What if" sits after "Simulations and models"), and that the paths and commands named exist. The first four
sections are required once the folder's `coverage.yaml` is no longer a draft. The reviewer runs the commands. The outline is the
standard of the audit of 2026-12-12 (`reports/temp/audit_2026-12-12/organization.md`, section (b)).

## What this answers

Two lines: the question the analysis answers, for the board and the subject its survey covers.

Status: current, or superseded by NN. Directive: ana-NN. Report: `reports/NN_name.pdf`, deck `reports/NN_name_ppt.pdf` (built,
not committed). Last full run: the date and the commit.

## Survey

The survey comes first (the rule "survey first, then deep dives" of `docs/goals/analysis.md`): `coverage.yaml` holds one row for
every part, rail and net of the subject, the subject selected from the netlist (sheets, net-name patterns, part classes), each row
with its method (simulated, behavioural, calculated, datasheet, not evaluated), typical and worst result, limit or reference,
margin, uncertainty and the evaluation that produced it. State here the subject in words, the counts by method and by status, what
was excluded and why, and which rows are flagged and the deep dive each leads to.

```
./run --native python3 tools/coverage.py analysis/NN_name --check
./run --native python3 tools/coverage.py analysis/NN_name --show --flagged
./run --native python3 tools/coverage.py analysis/NN_name --missing
```

`--check` fails on an item of the subject with no row, an item in two rows, a row naming what the netlist no longer has, and a
flagged row with no deep dive or finding; `--missing` lists the items with no row by sheet; `--show` prints the table.

## Evaluation map

One row per evaluation (each a deep dive of flagged survey rows, or the model that fills the survey's numbers), in deck order:

| # | Question | Survey rows | Model | Inputs | Simulation | Results | Figure | Slides | Findings | Test |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | the question | row ids of coverage.yaml | `model.py` | netlist, datasheet ids | `sim/model.asc` or none | `sim/model.json` | `m_model.png` | 8-11 | ids of `docs/findings.md` | `tests/test_name.py` |

## Read in this order

The deck (`reports/NN_name_ppt.pdf`), then this README, then each model in the order of the evaluation map. This is also the
review order (`docs/analysis-review-checklist.md`: the survey first).

## Rebuild everything

The one command that rebuilds the analysis from its inputs to the report and deck, in a fenced block, and what it reads and
writes. Say how long it takes (the whole analysis reruns cold in about 15 minutes) and whether it needs a simulator. The data
comes from `run.py` (models in order, a loop iterated to convergence, stops on the first failure); the deck from `review.yaml`
and `coverage.yaml` through `tools/deckkit.py`; a deck built from stale data is refused or marked STALE (`freshness.yaml`).

```
./run --native python3 analysis/NN_name/run.py
./run tools/build_report.py analysis/NN_name
```

`run.py --check` compares the committed data with what the models give now and writes nothing; `--show` prints each result table;
`--from NAME` restarts at one model. `build/sources.csv` lists, per slide, each number with its data file, key, model line and input.

## Simulations and models

One entry per simulation or model step, in the order they run (each evaluation of the map). Every `.asc`, `.cir`, `.net` or
openEMS script in the folder is listed here by file name. For each entry:

- What it computes, with the tool or model (LTspice through spicelib, ngspice, Freerouting, a
  Python model and its equations in one line, kicad-cli) and the source of the model; a behavioural model built from the
  datasheet names the figures it is fitted to.
- The exact command, which runs this evaluation alone and prints its result table, for example
  `./run --native python3 analysis/NN_name/step.py --show`.
- The batch command and the command that opens it in a GUI where one exists, for example
  `./run --sim-gui ltspice analysis/NN_name/sim/model.asc`, the trace to plot and the number it should show.
- The output it writes (for example `sim/result.json`) and the test that checks its numbers.

A simulation is committed as a netlist and an `.asc` that describe the same circuit, with a test that compares them. A simulation
with no openable schematic is named here and listed under "Known gaps".

Draw the `.asc` with `tools/asc_draw.py`, from the same element list the netlist is written from, so a reviewer can read it in
LTspice: one row per signal path, left to right (`start`, `series`, `shunt`, `block` with its feedback), real wires, labels only
on ground, supplies, nets drawn in two places and the probe nets the entry names, engineering values, a lumped part named for its
members, and a text block with the title, the source sheets and the board refdes. `Drawing.asc()` refuses an overlapping part, a
crossing wire or a circuit other than the netlist; the test compares the committed pair with `asc_draw.read_asc` and
`same_circuit`, and `./run --sim-batch python3 tools/asc_draw.py --readback ASC NET` has LTspice itself read the schematic back.
Name the picture command here too (`./run python3 tools/asc_draw.py --png ASC`), for a reviewer without LTspice.

## What if

An analysis is opened, run and modified live in a design review. `run.py --set NAME=VALUE` (repeatable; a netlist value by
refdes, for example `--set R12=20k`) overrides a target, a load, the ambient or a component value for one run, in a scratch folder
(`build/whatif/<tag>/`), without editing a tracked file, and prints what changed against the committed result. `--whatif LABEL` keeps
the scratch folder. One case runs in about a minute. List the names each model owns, and give three worked examples, each with the
exact command and the number it changes (committed value and new value):

- A target changed: `./run --native python3 analysis/NN_name/run.py --set NAME=VALUE` gives ...
- A component value changed: `./run --native python3 analysis/NN_name/run.py --set REFDES=VALUE` gives ...
- A corner changed (ambient, supply, tolerance): `./run --native python3 analysis/NN_name/run.py --set NAME=VALUE` gives ...

## Inputs and sources

A table of each input file and where it came from: repo paths, datasheet ids with page numbers, the target set and
`analysis/targets/limits.yaml`, committed or fetched. Component values, nets and part numbers are read from the netlist export
(`kicad-cli sch export netlist` of `kicad/`) when the analysis builds, never typed in; a datasheet constant is written once, with its
sheet and page, and imported everywhere else. The corner table (in `review.yaml`) holds every worst-case factor and placeholder input
with its range and source.

### Reads from other analyses

| File read | From analysis | What it is | Spread it brings |
|---|---|---|---|

## Outputs

A table of each output file, its writer, and whether it is committed: `sim/` results (committed), `build/` figures and tables
(generated, gitignored, including `build/coverage*.csv`), `writeup.md`, `review.yaml`, `coverage.yaml`, `deck.yaml` (built from
`review.yaml`), `freshness.sha256.json`, and the built `reports/NN_name.*` (not committed).

## Tests

A table of each headline number of the report, the test that checks it as a command (for example
`./run uv run pytest tests/test_name.py -q`), and its second method. Each headline has a test against an independent calculation
(a hand calculation or a second method written in the test from netlist values and datasheet constants, never calling the model's
functions), and a test fails when a refdes, value or net the model depends on is missing or differs from the netlist.
`tests/test_coverage.py` checks `coverage.yaml` against the netlist.

## Known gaps

What the analysis does not cover or cannot reproduce: simulations with no openable schematic,
models without a vendor source, results that need hardware, unresolved criteria, survey rows marked `not evaluated`. Each item it
cannot show is a row of `docs/findings.md` that names the bench measurement or the data that settles it. Write "None" if there are
none.
