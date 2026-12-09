# ana-04: IF chain and ADC to the decimated output: response, noise, aliasing and range
Status: approved
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_if_adc.py -q && ./run tools/build_report.py analysis/34_if_adc --check
Hardware: none

## Goal
One model of the receive path from the mixer output to the decimated samples, for the 2-RX board:
the IF response, the noise of the IF amplifier and the ADC against the mixer's, what aliases into
the output band, the headroom at the ADC, and the range that the thermal noise floor allows for
the required chirp. It holds when the `34_if_adc` report states each against its limit at the
worst case, gives the decimation filter the firmware needs, and findings I1 and I3
are answered in `docs/findings.md`.

## Steps
1. One IF model in `analysis/34_if_adc`, from the 2-RX netlist: move
   `analysis/16_adc_2rx/adc_input.py`, and from `analysis/11_board_1rx` the simulator
   `adc_input_sim.py` and the LTC2292 numbers of `adc_numbers.py`. Mixer output source (settle the
   49.9 ohm against 49.9 ohm in parallel with the mixer's internal resistance difference between
   the earlier models, from adi-adl5802-datasheet), the filter (L12-L15, C13, C36, C9, C16, C37,
   C38), U45 (LT6232, vendor model), the ADC input network (the LTC2292 after par-20). LTspice AC
   and noise: gain, both corners, the roll-off at 1 MHz, at `if_max_hz` and at the frequencies
   that fold into the output band; ADC common mode, swing and settling.
2. Noise: the IF stage's input-referred noise against the mixer output noise from ana-03, and the
   ADC's; the receive noise figure and the noise floor at the ADC output in dBFS per hertz, with
   the firmware's as-built decimation filter (the response and the fold factor computed from the
   coefficient file at the commit of `docs/firmware-asbuilt.md`) and with a band-limited
   decimator (I1, I3).
3. Range: the radar equation for the required chirp, antennas and target, with the losses named,
   from the thermal floor of step 2; the usable range window from the high-pass
   corner, the analog roll-off and the output rate. Each against the requirement. Phase noise on
   the leakage is added by ana-06; the report says so.
4. Aliasing and the decimator: the stop-band the decimation filter needs to meet the alias limit
   given the analog roll-off; a candidate filter (including the firmware repo's own `fir20.coe`)
   checked against it; where the buck switching tone, and its fold-back case from ana-01, land.
   This goes into `docs/firmware-requirements.md`.
5. Headroom: the strongest return and the TX leakage at the ADC against full scale, at the worst
   case; the consistency of `if_max_hz`, the output rate and the analog response.
6. Options, evaluated and not applied: scaling the IF network impedance for noise; a gain change;
   an analog alias filter change.
7. Tests (`tests/test_if_adc.py`: gain, corners and the noise sum by hand; the filter response
   against a direct DFT of the coefficients; netlist and `.asc` agreement), report and deck with
   runbook, `docs/findings.md`, BP-09, BP-10, BP-12 to BP-15, BP-18 to BP-20, BP-21 (the sample
   rate; ana-07 gives the stream), BP-24, BP-25 and BP-26 of `docs/board-parameters.md` set to
   this analysis's worst-case value with its source, and the moved models' old folders updated as the goal rule says
   (`11_board_1rx` keeps its change-list tools; `16_adc_2rx` keeps its routing study).
   Of this step do here only the tests and the retiring of superseded folders; the deck, the
   runbook and the records are steps 8 to 10 (split 2026-12-09 to keep each agent small).
8. Review data and deck: `analysis/NN_name/review.yaml` for `tools/deckkit.py` (evaluations,
   system picture, corners and anchor, checks with their three cases and limit types, decisions
   with cost and consequence, risks), the chart functions, the writeup; iterate with
   `--deck-only`, build the PDF once.
9. Runbook and what-if: `run.py` on `tools/analysis_kit.py`, the README from the template with
   three worked what-if examples and their output, the batch and GUI command of each simulated
   circuit, `freshness.yaml`, the MANUAL index row.
10. Records: `docs/findings.md` through its register file, the rows of
   `docs/board-parameters.md` this directive names, and what it cannot show as findings.

## Acceptance
- The IF gain and both corners are stated with one source-impedance model, and a test reproduces
  them by hand.
- The noise floor is given in dBFS per hertz at the ADC output for the as-built filter and for a
  band-limited one, with the contribution of the mixer, the IF stage and the ADC separated.
- The range figure uses the chirp of the requirements and states its losses; no result beyond the
  alias limit is quoted as a range.
- The decimation filter requirement is in `docs/firmware-requirements.md` with the firmware file
  and line it replaces.
- I1 and I3 each end confirmed, corrected or closed in `docs/findings.md`, with options.
- BP-09, BP-10, BP-12 to BP-15, BP-18 to BP-21 and BP-24 to BP-26 in docs/board-parameters.md
  carry this analysis's worst-case value and source.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Out of scope
- The RF chain ahead of the mixer output (ana-03). Phase noise (ana-06). Supply-borne spurs (ana-05).
- ADC data timing and pins (ana-07). Any schematic or firmware change.

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the 1-RX
  netlist, LT6231 and AD9237 dropped, and BP-09, 10, 12 to 15, 18 to 21 and 24 to 26 added to the
  records step.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.
- 2026-12-09: the final step split into four (tests; review data and deck through the kit;
  runbook and what-if; records) so each agent stays small (the user's efficiency plan).
