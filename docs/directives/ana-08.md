# ana-08: Frequency plan and spur budget
Status: blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 4, brd-10 spurs); the user's decision
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_spurs.py -q && ./run tools/build_report.py analysis/38_spurs --check
Hardware: none

## Goal
Every clock and spur source of the 2-RX board on one frequency plan, with the level each reaches
in the decimated output or beside the carrier, against the spur limit of the requirements. It
holds when the `38_spurs` report lists each source with its frequency, path, predicted location
and level (or why no level can be given), and rebuilds for another target set.

## Steps
1. Survey first (the goal's rule "Survey first, then deep dives"; the user, 2026-12-12). Start the
   folder with `tools/new_analysis.py`, then write `coverage.yaml`: the subject selected from the
   netlist (every signal source and every mixing or sampling stage of the frequency plan), one
   row for every part, rail, net and interface in it, each with a screening
   result (typical and worst with its corner), the limit or reference, the margin, the
   uncertainty and the method. Every core circuit of the subject is simulated here where a model
   can be run, or modelled behaviourally from the datasheet and labelled so. `tools/coverage.py
   --missing` ends empty and `--check` passes. The rows the tool flags (margin under 3 dB or
   10 %, out of range, no runnable model, uncertainty above the margin) are the list of deep
   dives; the steps below are carried out as deep dives of the rows they belong to, a step whose
   subject the survey shows to be clear by a wide margin is reported from the survey row alone,
   and a flagged row no step covers gets its own evaluation. The seeded findings are rows to
   confirm or correct. The survey is its own commit and is not followed by a stop.
2. `analysis/38_spurs/sources.yaml`: each source with its frequency from a datasheet or the
   firmware, cited: the bucks (1.1 MHz, the tolerance of that, and the fold-back case of ana-01),
   the TCXO Y2 and the buffer outputs, the PFD (20 MHz decided, 40 MHz today), the ADC sample
   clock, the FPGA's internal clocks, the USB crystal Y1 and the FT2232 60 MHz clock, the PLL's
   integer-boundary and fractional spurs (ana-06), PA and VCO harmonics.
3. `freq_plan.py`: the IF band from the requirements; every harmonic and mixing product that
   lands in the output band directly or by aliasing at the ADC, with the as-built decimation
   filter and with the one ana-04 requires; sidebands on the carrier at each source frequency.
   Tests on a small hand-worked plan. Each headline's test computes it from netlist values and
   datasheet constants written in the test, without calling the model.
4. Levels, from the analyses that own them: supply-borne spurs (ana-05), PLL spurs and phase noise
   (ana-06), leakage and compression (ana-03), the noise floor and full scale (ana-04), digital
   coupling candidates (ana-07). Each spur: in band or not, its level against the limit where one
   can be estimated, and what it looks like in the range profile.
5. TX output: harmonic levels at the SMA (ana-03) against what the requirements say about
   emissions (cited, not interpreted), and what a filter footprint must do.
6. Report and deck with runbook: the plan chart, the in-band list ranked by margin, the
   bench captures that would confirm each prediction (for the bring-up procedure), and the
   options for the register.
   Of this step do here only the tests and the retiring of superseded folders; the deck, the
   runbook and the records are steps 7 to 9 (split 2026-12-09 to keep each agent small).
7. Review data and deck: `analysis/NN_name/review.yaml` for `tools/deckkit.py` (evaluations,
   system picture, corners and anchor, checks with their three cases and limit types, decisions
   with cost and consequence, risks), the chart functions, the writeup; iterate with
   `--deck-only`, build the PDF once. The Survey section comes first (deckkit builds it from
   `coverage.yaml`), each evaluation names its survey rows (`rows:`), and one corner table holds
   every worst-case factor and placeholder.
8. Runbook and what-if: `run.py` on `tools/analysis_kit.py`, the README from the template with
   three worked what-if examples and their output, the batch and GUI command of each simulated
   circuit, `freshness.yaml`, the MANUAL index row.
9. Records: `docs/findings.md` through its register file, the rows of
   `docs/board-parameters.md` this directive names, and what it cannot show as findings.

## Acceptance
- The survey covers every item of the subject (`tools/coverage.py --check` passes with
  `survey: strict`), it is the first section of the writeup and the deck, every flagged row has a
  deep dive or a finding, and no evaluation lacks a survey row.
- Every source row cites where its frequency comes from.
- The in-band list rebuilds for a different target set and changes accordingly.
- Each spur with a level names the analysis and data file the level comes from; none is typed in.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Out of scope
- Regulatory compliance statements. Any schematic or firmware change. Bench measurement.

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); one in-band
  list for the 2-RX replaces the per-board lists.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.
- 2026-12-09: the final step split into four (tests; review data and deck through the kit;
  runbook and what-if; records) so each agent stays small (the user's efficiency plan).

### 2026-12-14
Commits:
- (none)
Verify: not run
Independent review: not recorded
Blocked: superseded 2026-12-14 by the reset plan (PLAN.md Step 4, brd-10 spurs); the user's decision
