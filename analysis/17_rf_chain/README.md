# 17_rf_chain: runbook

The RF level plan of the radar: the chain from the VCO to the ADC traced from the netlist, per-stage
gain, noise figure and limits, the running power at every node and the margins (rf-01). This runbook
is complete for step 1 (the chain files); later steps of rf-01 extend it.

## Rebuild everything

```
./run tools/build_report.py analysis/17_rf_chain
```

Reads `chain.yaml` and `chain_1rx.yaml` (later steps add the stage table and the level model). Writes the
report and deck to `reports/17_rf_chain.*`. It needs no simulator. The report sources `writeup.md` and
`deck.yaml` do not exist yet (step 5 of rf-01), so this command does not build today.

## Simulations and models

No simulation yet. Step 1 is a netlist trace, checked by a test:

- Trace: `kicad-cli sch export netlist --format kicadsexpr kicad/fmcw3.kicad_sch` (and
  `kicad-1rx/fmcw3_1rx.kicad_sch` for the 1-RX board) on the goal branch; the chain files record each
  stage's refdes, value, MPN, sheet and the net on each pin. Reproduce the check with
  `./run uv run pytest tests/test_level_plan.py -q`.

## Inputs and sources

- `kicad/fmcw3.kicad_sch` and its sheets (2-RX board, with par-16's AD9238 applied).
- `kicad-1rx/fmcw3_1rx.kicad_sch` and its sheets (1-RX board), `parts/rx1_changes.csv` (which parts differ).
- `parts/final_parts.csv` for the part choices (QPA9501TR13 for U14 per par-07, ADL5802 for U29).

## Outputs

- `chain.yaml`: 2-RX chain (TX, LO, PLL feed, receive paths P1 to ADC A and P2 to ADC B).
- `chain_1rx.yaml`: 1-RX chain (one receive path; TDK HHM1907B1 baluns U26 and U27, labelled datasheet-only).

## Tests

- Every refdes, value, MPN, sheet, pin and net of both chain files against the netlist, and each path
  connected stage to stage: `./run uv run pytest tests/test_level_plan.py -q`.

## Known gaps

- The writeup, deck, stage table, level model and passive checks are later steps of rf-01.
- U14's Value field still reads TQP5525 (MPN QPA9501TR13): the chain follows the MPN.
