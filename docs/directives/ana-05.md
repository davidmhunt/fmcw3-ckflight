# ana-05: Supply noise from the bucks to the VCO, PLL, mixer, IF amplifier, ADC and clock
Status: approved
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_supply_noise.py -q && ./run tools/build_report.py analysis/35_supply_noise --check
Hardware: none

## Goal
The ripple and noise that reach each sensitive supply pin of the 2-RX board, and what each does to
the radar's output: an FM spur from the VCO supply and the tune line, a spur at the ADC, a tone
through the mixer pull-ups and the IF amplifier, noise on the reference clock. It holds when the
`35_supply_noise` report gives each path a transfer function and a level against its limit from
`limits.yaml`, at the worst case, and finding P5 is answered in
`docs/findings.md`.

## Steps
1. Sources, from ana-01: ripple at each buck output with the derated capacitors, at the switching
   frequency and in the fold-back case of the 1.0 V buck; the 12 V input ripple.
2. Paths, as netlist-driven LTspice AC models in `analysis/35_supply_noise` (regulators by their
   supply-rejection and output-impedance curves, beads from vendor models, capacitors with ESR,
   ESL and DC-bias derating): 3V8 to U20 to 3V0 and the beads to the VCO, LNAs and gain blocks; 3V8
   to U24 to 3V3A to the ADF4158 and U45; 5V6 to U22 to 5V and the beads to the mixer and its IF
   pull-ups, and through FB4 to the PA; 12 V to U21 to 10 V to U7 and the tune line; 3V8 to U39 to
   the ADC supply (the LP5907-3.0; reuse the method of `analysis/20_adc_2rx_apply/psrr.py` with
   the LTC2292 and its datasheet supply rejection); 3V3D through FB1 to the TCXO Y2 and the buffer U6 (P5).
   Check each for a bead and capacitor resonance, FB4 with the BLM18KG221SN1D model first.
3. Effects: ripple at the VCO supply through the pushing figure, and noise on the tune line
   through the tuning gain, to FM sidebands on the carrier and, through the TX leakage, to a level
   in the IF band; ripple at the ADC supply to dBFS; ripple on the mixer pull-up rail and the IF
   amplifier supply through the IF gain of ana-04 to dBFS; noise on the clock supply to reference
   spurs (handed to ana-06).
4. Compare each with its limit; sweep capacitor tolerance and derating and the bead model spread.
   Also the load step when the PA is enabled and disabled each chirp (the as-built firmware keys it
   with the ramp): the dip and overshoot on 5V6 and 5 V (U19 and U22 by their output impedance,
   the LMR51420 as an averaged model with its stated limits) at the PA, the mixer and U22's
   input against their operating ranges, and its tone at the chirp rate in the IF band
   (handed over by the audit of 2026-12-08, `docs/analysis-audit-2026-12-08.md`).
5. Options, evaluated and not applied: the clock supply from 3V3A or through an RC; FB4 back to
   the original part if it resonates; the 10 V rail with the LP2985A-10 in place of the TPS7A4901
   (the no-layout-change fallback, noise at the tune line only).
6. Tests (`tests/test_supply_noise.py`: corner frequencies and one path's attenuation by hand;
   netlist and `.asc` agreement), report and deck with runbook, `docs/findings.md`.
   Of this step do here only the tests and the retiring of superseded folders; the deck, the
   runbook and the records are steps 7 to 9 (split 2026-12-09 to keep each agent small).
7. Review data and deck: `analysis/NN_name/review.yaml` for `tools/deckkit.py` (evaluations,
   system picture, corners and anchor, checks with their three cases and limit types, decisions
   with cost and consequence, risks), the chart functions, the writeup; iterate with
   `--deck-only`, build the PDF once.
8. Runbook and what-if: `run.py` on `tools/analysis_kit.py`, the README from the template with
   three worked what-if examples and their output, the batch and GUI command of each simulated
   circuit, `freshness.yaml`, the MANUAL index row.
9. Records: `docs/findings.md` through its register file, the rows of
   `docs/board-parameters.md` this directive names, and what it cannot show as findings.

## Acceptance
- Each path of step 2 has a transfer-function plot and a level against a limit from `limits.yaml`.
- Every regulator, bead and capacitor model cites its source; capacitors are at their derated
  value.
- The mixer pull-up and IF amplifier path is included, in dBFS at the ADC.
- The FB4 resonance question has a yes or no with the plot.
- P5 ends confirmed, corrected or closed in `docs/findings.md`, with options.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Out of scope
- Layout parasitics and ground return paths (`layout-review`). Any schematic change.
- The PLL's own noise (ana-06) and the full spur list (ana-08).

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the
  per-board paths and results became the 2-RX's, with the LTC2292 at the ADC supply.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.
- 2026-12-08: the PA load step added to step 4 (audit of 2026-12-08: no directive owned the
  load-transient response).
- 2026-12-09: the final step split into four (tests; review data and deck through the kit;
  runbook and what-if; records) so each agent stays small (the user's efficiency plan).
