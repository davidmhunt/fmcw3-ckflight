# NN_name: runbook

Copy this file to `analysis/NN_name/README.md` and fill every section. `tests/test_runbooks.py`
checks the six sections, in this order, and that the paths and commands named exist. The reviewer
runs the commands.

One or two lines first: what the analysis answers and which directive made it.

## Rebuild everything

The one command that rebuilds the analysis from its inputs to the report and deck, in a fenced
block, and what it reads and writes. Say how long it takes and whether it needs a simulator.

```
./run tools/build_report.py analysis/NN_name
```

## Simulations and models

One entry per simulation or model step, in the order they run. Every `.asc`, `.cir`, `.net` or
openEMS script in the folder is listed here by file name. For each entry:

- What it computes, with the tool or model (LTspice through spicelib, ngspice, Freerouting, a
  Python model and its equations, kicad-cli) and the source of the model.
- The exact command, for example `./run --native python3 analysis/NN_name/step.py`.
- The command that opens it in a GUI where one exists, for example
  `./run --sim-gui ltspice analysis/NN_name/sim/model.asc`, and what to probe (nets, values to
  read, the number it should show).
- The output it writes (for example `sim/result.json`) and the test that checks its numbers.

A simulation with no openable schematic is named here and listed under "Known gaps".

## Inputs and sources

Each input file, with where it came from: repo paths, datasheet ids with page numbers, the target
set, other analyses it reads.

## Outputs

Each output file: `sim/` results (committed), `build/` figures and tables (generated, gitignored),
`writeup.md`, `deck.yaml`, and the built `reports/NN_name.*` (not committed).

## Tests

Each headline number of the report and the test that checks it, as a command, for example
`./run uv run pytest tests/test_name.py -q`.

## Known gaps

What the analysis does not cover or cannot reproduce: simulations with no openable schematic,
models without a vendor source, results that need hardware, unresolved criteria. Write "None" if
there are none.
