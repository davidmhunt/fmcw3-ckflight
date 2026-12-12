# 35_supply_noise: runbook

Start a new analysis with `./run python3 tools/new_analysis.py NN name`: it writes this runbook (with `35_supply_noise` filled in), the
driver `run.py`, `review.yaml` (the data of the deck), `freshness.yaml` and the test stubs. Or copy this file to
`analysis/35_supply_noise/README.md` and fill every section. `tests/test_runbooks.py` checks the sections below, in this order ("What if" sits
after "Simulations and models"), and that the paths and commands named exist. The reviewer runs the commands.

One or two lines first: what the analysis answers and which directive made it.

## Rebuild everything

The one command that rebuilds the analysis from its inputs to the report and deck, in a fenced block, and what it reads and
writes. Say how long it takes (the whole analysis reruns cold in about 15 minutes) and whether it needs a simulator. The data
comes from `run.py` (models in order, a loop iterated to convergence, stops on the first failure); the deck from `review.yaml`
through `tools/deckkit.py`; a deck built from stale data is refused or marked STALE (`freshness.yaml`).

```
./run --native python3 analysis/35_supply_noise/run.py
./run tools/build_report.py analysis/35_supply_noise
```

`run.py --check` compares the committed data with what the models give now and writes nothing; `--show` prints each result table;
`--from NAME` restarts at one model. `build/sources.csv` lists, per slide, each number with its data file, key, model line and input.

## Simulations and models

One entry per simulation or model step, in the order they run. Every `.asc`, `.cir`, `.net` or
openEMS script in the folder is listed here by file name. For each entry:

- What it computes, with the tool or model (LTspice through spicelib, ngspice, Freerouting, a
  Python model and its equations, kicad-cli) and the source of the model.
- The exact command, which runs this evaluation alone and prints its result table, for example
  `./run --native python3 analysis/35_supply_noise/step.py --show`.
- The batch command and the command that opens it in a GUI where one exists, for example
  `./run --sim-gui ltspice analysis/35_supply_noise/sim/model.asc`, and what to probe (nets, values to
  read, the number it should show).
- The output it writes (for example `sim/result.json`) and the test that checks its numbers.

A simulation is committed as a netlist and an `.asc` that describe the same circuit, with a test that compares them. A simulation
with no openable schematic is named here and listed under "Known gaps".

## What if

An analysis is opened, run and modified live in a design review. `run.py --set NAME=VALUE` (repeatable; a netlist value by
refdes, for example `--set R12=20k`) overrides a target, a load, the ambient or a component value for one run, in a scratch folder
(`build/whatif/<tag>/`), without editing a tracked file, and prints what changed against the committed result. `--whatif LABEL` keeps
the scratch folder. One case runs in about a minute. List the names each model owns, and give three worked examples, each with the
exact command and the number it changes (committed value and new value):

- A target changed: `./run --native python3 analysis/35_supply_noise/run.py --set NAME=VALUE` gives ...
- A component value changed: `./run --native python3 analysis/35_supply_noise/run.py --set REFDES=VALUE` gives ...
- A corner changed (ambient, supply, tolerance): `./run --native python3 analysis/35_supply_noise/run.py --set NAME=VALUE` gives ...

## Inputs and sources

Each input file, with where it came from: repo paths, datasheet ids with page numbers, the target
set and `analysis/targets/limits.yaml`, other analyses it reads. Component values, nets and part numbers are read from the netlist
export (`kicad-cli sch export netlist` of `kicad/`) when the analysis builds, never typed in; a datasheet constant is written once, with
its sheet and page, and imported everywhere else.

## Outputs

Each output file: `sim/` results (committed), `build/` figures and tables (generated, gitignored),
`writeup.md`, `review.yaml`, `deck.yaml` (built from `review.yaml`), `freshness.sha256.json`, and the built `reports/35_supply_noise.*`
(not committed).

## Tests

Each headline number of the report and the test that checks it, as a command, for example
`./run uv run pytest tests/test_name.py -q`. Each headline has a test against an independent calculation (a hand calculation or a
second method written in the test), and a test fails when a refdes, value or net the model depends on is missing or differs from the
netlist.

## Known gaps

What the analysis does not cover or cannot reproduce: simulations with no openable schematic,
models without a vendor source, results that need hardware, unresolved criteria. Each item it cannot show is a row of
`docs/findings.md` that names the bench measurement or the data that settles it. Write "None" if there are none.
