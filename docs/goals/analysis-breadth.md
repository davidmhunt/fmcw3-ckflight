# analysis-breadth: Every circuit of the 2-RX board screened once, and a ranked list of what needs depth
Status: running
Base: falcon_development
Land: pr

## Goal
Step 4 of `PLAN.md`. Every part, rail, net and interface of the 2-RX board (`kicad/`) is screened once
against a limit with a source, in twelve standalone domains. Anything marginal, failing or not shown
becomes a finding with a severity and stops there. It holds when:

- every evaluation in `spec/evaluations.yaml` has a result in its domain's `coverage.yaml`, and `tools/evaluations.py` finds none missing;
- `tools/analyze.py --all --no-placeholders` passes, and each domain has passed its independent audit;
- every open finding has been confirmed, corrected or closed by the evaluation that owns it;
- the user has accepted the ranked Depth Backlog, from which Step 5 is planned.

## Where this step sits

| Step | Gives or takes |
|---|---|
| 2-3 (done) | Gives the `power` prototype, the rubric, the guards and the audit method. This goal uses them and does not redesign them |
| **4 (this goal)** | **Finds and ranks. Screens everything, solves nothing** |
| 5 `analysis-depth` | Takes the Depth Backlog: detailed simulation, fix options, the `verify_on_bringup` list, `docs/firmware-requirements.md`, Schematic Change List #1 |
| 6 `changes`, `build` | Takes the approved changes: schematic edits, outline, layout, fab package |

Screening means datasheet arithmetic, cascades and compact simulation at the typical and worst case.
A deep dive, a parameter study or a comparison of fixes belongs to Step 5, even when the answer looks
close. A flagged row carries a short `next_step:` and no more.

## Directives
1. brd-01: `power`, extended from the prototype to the whole power tree
2. brd-07: `layout`, RF lines, ERC/DRC triage and the datasheet layout screen
3. brd-02: `thermal`, local and junction temperatures and the BOM rating audit
4. brd-14: Checks that hold every later directive to its steps, tests, evidence and reviews
5. brd-15: Docker as a full, pinned equal of native KiCad, and lanes whose gate runs in it
6. brd-08: `clocks`, clock tree, PLL loop, phase noise and chirp
7. brd-09: `digital_io`, FPGA pins, configuration, USB, SD and the ADC bus
8. brd-04: `rf_chain`, TX, LO and both receive chains to the mixer output
9. brd-05: `if_adc`, mixer output to the decimated samples
10. brd-06: `supply_noise`, ripple and noise at every sensitive pin
11. brd-03: `sequencing`, power-up, power-down and cross-rail pins
12. brd-10: `spurs`, frequency plan and spur levels
13. brd-12: `bringup`, test access and the first power-up procedure
14. brd-11: `system`, convergence sweep, board specification, band compliance and the ranked Depth Backlog
15. brd-13: Close-out, `archive/` and the legacy report tools removed once brd-11 is accepted

## Waves

A row starts when every row above it is done. The directives of one row may be drafted in parallel lanes.
This table is the only copy of the schedule: `tools/lane.py` reads it, and it must list the directives in
the order of the list above.

| Wave | Directives | Domains | Needed from the user first |
|---|---|---|---|
| 1a | brd-01 | `power` | - |
| 1b | brd-07 | `layout` | - |
| 2a | brd-02 | `thermal` | - |
| 2b | brd-14 | none: the step, test, evidence and review checks | - |
| 2b+ | brd-15 | none: Docker equal to native KiCad, pinned; the lane gate runs in it | the laptop on the KiCad 10 libraries (step 5) |
| 2c | brd-08, brd-09 | `clocks`, `digital_io` | - |
| 3 | brd-04 | `rf_chain`, with the second verifier calibration | - |
| 4a | brd-05 | `if_adc` | - |
| 4b | brd-06 | `supply_noise` | - |
| 4c | brd-03, brd-10 | `sequencing`, `spurs` | - |
| 5 | brd-12 | `bringup` | - |
| 6a | brd-11 | `system` | held assumptions agreed 2026-12-29 (isolation 40 dB, VSWR 2:1, 1 ms reference ramp); restricted bands only; TX power shortfall (R16) |
| 6b | brd-13 | close-out | acceptance of brd-11 |

## Evaluations
The 86 planned evaluations are in `spec/evaluations.yaml`, each with a permanent id, its domain and directive, the
screening method and the findings it answers. That file is the only copy that is edited. From it,
`tools/evaluations.py` generates the table in each directive and the status page `docs/evaluations.md`, and checks
that every planned evaluation has a result. A dagger in those tables marks a finding `PLAN.md` names as mandatory
depth: it is screened here, stays flagged and cannot be closed here.

## Out of scope
- **Left to Step 5:** deep dives, new 3D EM models, Monte Carlo runs and parameter studies; comparing or
  sizing fixes (the decimation filter, the clock divider, the pin clamps, loop-filter values, a TX harmonic
  filter); finding dispositions; `docs/firmware-requirements.md`; Schematic Change List #1.
- **Left to Step 6:** any edit under `kicad/`, the room study and outline growth, Update PCB, routing, the
  ordering BOMs and the fab package.
- **Not planned in any step:** the 1-RX board, antenna design, emissions compliance statements, lifetime
  and reliability prediction, and vibration.

## Decisions
The user's, 2026-12-15. A change of mind is an edit here and in `PLAN.md` before the directive runs.

- **Order:** `brd-10` (`spurs`) runs beside `brd-03`, because the spur levels come from three later domains.
- **Evaluations:** the twelve rows proposed beyond `PLAN.md` and the old surveys are in, and two more found while drafting: TX harmonic levels (RFC-12) and the USB crystal (CLK-09). Vibration is out.
- **Mandatory depth:** R2, the PLL loop's stability, replaces N1, which is about the chirp's start frequency.
- **Register:** the matrix lives in `spec/evaluations.yaml`, checked by a tool, not in this file.
- **Sign-off:** `brd-01` and `brd-07` wait for the user's review of their reports, because they set the pattern.
- **Stackup:** JLCPCB's standard 6-layer 1.6 mm stackup, JLC06161H-3313, as captured in
  `docs/references/jlc-impedance-2026-12-15.md` (unchanged since the 2026-12-02 capture).
- **Cooling:** still air at 10 W/m2K as the pessimistic case, and a vented case, which the drone will
  probably use. Both are reported; neither hides the other.
- **PLL phase-detector rate:** the as-built 40 MHz is the main case everywhere, 20 MHz a special case.
  40 MHz is over the ADF4158's 32 MHz limit, so that row is expected to fail and go to the Depth Backlog.
- **`if_adc`** also reads the `clocks` hand-over.
- **Independence:** every analysis stands on its own (see Rules). `brd-01` first clears the old references
  from the shared inputs, `spec/limits.yaml` and `spec/targets.yaml`, because a lane may not change them.
- **`brd-13`** is added. `PLAN.md` makes deleting `archive/` part of this step's gate, after the user
  accepts brd-11. It first moves what live files still need, such as the two candidate filter files that
  `docs/firmware-requirements.md` cites.

## Rules
- Screen, flag and stop. A directive adds no `deep/` folder, compares no fixes and changes nothing under `kicad/`.
- A directive covers the evaluations of its domain. One that turns out to be wrong, missing or in the wrong domain is raised with the user and changed in `spec/evaluations.yaml` first.
- One owner per quantity: a domain reads another domain's result from its hand-over file and does not recompute it.
- Each analysis stands alone. The pre-reset analyses may be read for ideas and as a starting point for a model, but the new domain holds its own model, its own inputs read from the netlist and the datasheets, its own simulation runs and its own written reasoning. Nothing in it points at an old analysis, copies an old result or asks the reader to open one.
- A stored simulation result counts only if the domain holds the model and produced the result itself.
- A finding is rewritten by the directive that answers it: its text and evidence then rest on the new analysis alone.
- Where a new result differs from the old one, the difference and its reason go in `runs/<id>/notes.md` for the audit, not in the analysis or its report.
- An evaluation that cannot be done (no datasheet, no model, no board geometry) is flagged with the reason, never left out or passed.

## Log
- 2026-12-15: drafted with the user, goal before directives at the user's request.
- 2026-12-15: matrix moved to `spec/evaluations.yaml` at the user's request, so that it can be checked and outlives the goal.
- 2026-12-15: goal and directives brd-01 to brd-13 approved by the user.
