# ana-07: FPGA I/O and digital interfaces: levels, timing, overstress and the firmware hand-off
Status: blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 4, brd-09 digital_io); the user's decision
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_digital_io.py -q && ./run tools/build_report.py analysis/37_digital_io --check
Hardware: none

## Goal
Every FPGA pin of the 2-RX board checked against what it connects to: bank voltage and I/O
standard, ADC data timing, what each pin can do to the part on the other end during configuration,
power-up and a firmware fault, and the notes the firmware needs for the LTC2292. It holds when the
`37_digital_io` report lists every pin with a result, the firmware hand-off is complete, and
finding P7 is answered in `docs/findings.md`.

## Steps
1. Survey first (the goal's rule "Survey first, then deep dives"; the user, 2026-12-12). Start the
   folder with `tools/new_analysis.py`, then write `coverage.yaml`: the subject selected from the
   netlist (every FPGA pin and every digital net, connector and configuration part), one row for
   every part, rail, net and interface in it, each with a screening
   result (typical and worst with its corner), the limit or reference, the margin, the
   uncertainty and the method. Every core circuit of the subject is simulated here where a model
   can be run, or modelled behaviourally from the datasheet and labelled so. `tools/coverage.py
   --missing` ends empty and `--check` passes. The rows the tool flags (margin under 3 dB or
   10 %, out of range, no runnable model, uncertainty above the margin) are the list of deep
   dives; the steps below are carried out as deep dives of the rows they belong to, a step whose
   subject the survey shows to be clear by a wide margin is reported from the survey row alone,
   and a flagged row no step covers gets its own evaluation. The seeded findings are rows to
   confirm or correct. The survey is its own commit and is not followed by a stop.
2. Pin table, from the 2-RX netlist and the firmware constraints at the commit of
   `docs/firmware-asbuilt.md` (`analysis/37_digital_io/pins.py`; reuse
   `analysis/11_board_1rx/data_path.py`): bank, VCCO, I/O standard, direction, the part and pin on
   the other end with its input limits. List every mismatch; the 2-RX keeps upstream's ADC pins
   (par-20).
3. ADC interface: output delay, the clock path to the ADC and to the FPGA (series resistors, clamp
   capacitance), setup and hold at the FPGA from amd-ds181-artix7-datasheet, the capture edge,
   each as built and with the CLK divider and the BAT54C clamps that ana-02 sizes for the LTC2292
   (ported from the 1-RX R15, R997, D8 and D9). Channel order: derive from the
   LTC2292 MUX pin description and the firmware's capture code which clock phase of the
   multiplexed bus carries which receive channel, as the record the firmware and the bring-up
   procedure use.
4. Overstress: every FPGA-driven pin into a part on another rail (the ADC control pins, the
   ADF4158 lines, the mixer and PA enables), at steady state, with the configuration-time
   pull-ups, and in the power-up states of ana-02, against that part's absolute maximum; the
   upstream history of a burned ADF data pin and mixer enable
   (`docs/surveys/upstream-survey.md`). Options: series resistors.
5. Configuration and connectors: mode pins, flash, JTAG and FT2232 wiring against their datasheets
   with pages; protection on USB and the other external connectors (P7); the J2 header and SD card
   exposure; the FPGA decoupling capacitor count per rail against the Xilinx guidance (count only;
   placement is `layout-review`).
6. Firmware hand-off, into `docs/firmware-requirements.md`: the 2-RX keeps upstream's LTC2292
   capture, with the channel order of step 3 and the input-delay constraint.
   `docs/firmware-adc-change.md` is the AD9238 fallback record since par-20 and is not corrected
   here.
7. Tests (`tests/test_digital_io.py`: every constrained pin exists on the netlist at the named
   ball; the timing sums by hand; each headline's test computes it from netlist values and
   datasheet constants written in the test, without calling the model), report and deck with runbook, `docs/findings.md`, and BP-21
   (the host stream; ana-04 gives the sample rate) of `docs/board-parameters.md` set to this
   analysis's worst-case value with its source.
   Of this step do here only the tests and the retiring of superseded folders; the deck, the
   runbook and the records are steps 8 to 10 (split 2026-12-09 to keep each agent small).
8. Review data and deck: `analysis/NN_name/review.yaml` for `tools/deckkit.py` (evaluations,
   system picture, corners and anchor, checks with their three cases and limit types, decisions
   with cost and consequence, risks), the chart functions, the writeup; iterate with
   `--deck-only`, build the PDF once. The Survey section comes first (deckkit builds it from
   `coverage.yaml`), each evaluation names its survey rows (`rows:`), and one corner table holds
   every worst-case factor and placeholder.
9. Runbook and what-if: `run.py` on `tools/analysis_kit.py`, the README from the template with
   three worked what-if examples and their output, the batch and GUI command of each simulated
   circuit, `freshness.yaml`, the MANUAL index row.
10. Records: `docs/findings.md` through its register file, the rows of
   `docs/board-parameters.md` this directive names, and what it cannot show as findings.

## Acceptance
- The survey covers every item of the subject (`tools/coverage.py --check` passes with
  `survey: strict`), it is the first section of the writeup and the deck, every flagged row has a
  deep dive or a finding, and no evaluation lacks a survey row.
- Every FPGA pin with a net has a row: bank, standard, far-end part and limit, and a result.
- The setup and hold margins are stated, as built and with the ported CLK divider and clamps, with
  the delays they are summed from, each with a datasheet page.
- The channel-order conclusion quotes the LTC2292 pin description and the firmware lines it rests
  on, and says what a bench tone test would show.
- Every pin into another rail's part has its worst-case level against the absolute maximum.
- P7 ends confirmed, corrected or closed in `docs/findings.md`, with options.
- BP-21 in docs/board-parameters.md carries this analysis's worst-case value and source.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Out of scope
- Signal integrity from the layout (no IBIS model on file; `layout-review` takes trace lengths).
- Any schematic or firmware change.
- The 1-RX: the pins rx1-03 moved, the AD9237 firmware note, and its ADC outputs without series
  resistors (finding I5, 1-RX only, moved to `rx1-shelved` with the board).

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the 1-RX
  pins, AD9237 note and I5 left the scope, the timing is checked with the ported CLK divider and
  clamps, and BP-21 added to the records step.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.
- 2026-12-09: the final step split into four (tests; review data and deck through the kit;
  runbook and what-if; records) so each agent stays small (the user's efficiency plan).

### 2026-12-14
Commits:
- (none)
Verify: not run
Independent review: not recorded
Blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 4, brd-09 digital_io); the user's decision
