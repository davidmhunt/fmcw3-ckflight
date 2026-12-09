# ana-03: RF chain: TX, LO and receive levels to the mixer output, with corners
Status: done
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_rf_chain.py -q && friday result check ana-03 --files && ./run tools/build_report.py analysis/33_rf_chain --check
Hardware: none

## Goal
The level plan of the 2-RX board reworked so that every level and margin carries its worst case and
its uncertainty: TX power, mixer LO drive, PLL input level, receive gain and noise figure to the
mixer output, and the overload margin on TX leakage. It holds when the `33_rf_chain` report gives
each check typical and worst case against its limit, the coupler Z1 is computed
and not assumed, and findings R1, R4, R5, R6, R8 and R9 are answered in `docs/findings.md`.

## Steps
1. Move `analysis/17_rf_chain` (level model, chain files, passives) into `analysis/33_rf_chain`,
   reading the 2-RX netlist. The stage table gains minimum and maximum beside typical for every
   stage, the temperature range of the requirements, and the vendor S-parameter value where a
   file is on record (the QPA9501 file gives a lower gain than the datasheet typical).
2. The splitter and the PLL input (R5): the ADF4158 RFIN arm has no termination. Bound the split
   for the range of input impedance the datasheet supports, and carry the bound into the TX, LO
   and RFIN levels. Option for the register: a shunt termination footprint.
3. Coupler Z1 (R6): an openEMS model from the footprint geometry on JLC06161H-3313, with and
   without solder mask over it, for coupling, directivity and through loss at 5.60, 5.80 and
   5.90 GHz; the `/LO` path loss from the board data of `analysis/18_impedance`. The run is
   recorded with `friday result write ana-03` (metrics and file hashes), so Verify does not rerun
   it. It reuses the openEMS setup of analysis 18 (`sim_common.py`).
4. Receive path to the mixer output: gain and noise figure with both sidebands of front-end noise
   at the mixer; the gain blocks U9 and U13 on the 3.0 V rail against their 3.3 V data; the mixer
   with its outputs biased through 49.9 ohm (R51-R54): the DC point and the bounds on gain, noise
   figure and compression that the datasheet supports (R8).
5. Overload and protection (R4): TX leakage at the required isolation against each stage's
   compression at the worst case, and the isolation that gives the limit's margin; the LNA's
   absolute maximum input as a rule for bring-up; the antenna ports' ESD and DC return (options);
   the LO level with the PA off.
6. TX: power at the SMA with its uncertainty against the requirement; harmonic level at the SMA
   from the VCO and PA data, with what is unpublished marked, and what a filter footprint would
   need (R9); the PA's pin 9 supply (R1) against both Qorvo evaluation schematics, as an option.
7. Tests (`tests/test_rf_chain.py`: cascade and corners by hand; netlist dependency), report and
   deck with runbook, `docs/findings.md`, BP-01, BP-02, BP-03 (the TX band at the levels; ana-06
   gives the tuning), BP-11, BP-22 and BP-23 of `docs/board-parameters.md` set to this analysis's
   worst-case value with its source, and `17_rf_chain` retired as the goal rule says.

## Acceptance
- Every check (TX power, LO drive, RFIN level, stage compression, PA input) has typical and
  worst-case values and is judged at the worst case.
- The Z1 coupling, directivity and loss come from the recorded openEMS run, with the mesh and
  ports described, and the LO drive uses them.
- No level is quoted more finely than its stated uncertainty.
- The handover to ana-04 and ana-06 is a data file: gain and noise figure to the mixer output,
  mixer output noise, and the leakage level and delay with their bounds.
- R1, R4, R5, R6, R8 and R9 each end confirmed, corrected or closed in `docs/findings.md`.
- BP-01, BP-02, BP-03, BP-11, BP-22 and BP-23 in docs/board-parameters.md carry this analysis's
  worst-case value and source.
- The deck follows `docs/design-review-decks.md`, with its Methods section (a group of slides per
  evaluation: what was done with the parts pictured, the model, the results, how to run and view
  it); there is no slide cap.

## Out of scope
- The IF stage, the ADC and the range figure (ana-04). Phase noise (ana-06).
- Trace impedance and the mask openings (lay-04 in `layout-review`).
- Any change to the schematics or the layout.

## Notes
- How to run it (the user, 2026-12-09, starting it in a second session while ana-02 is rerun):
  follow the goal's Audit rules and What-if rule (`docs/goals/analysis.md`) and the amended
  `docs/design-review-decks.md` from the start: methods first, method tags with a one- or
  two-word name ("Method 3: Coupler"), the system picture, the corner slide, the decision table
  with cost and consequence. Use the shared tools ana-12 built rather than new ones:
  `tools/whatif.py` (`--set`), `tools/where.py` with `build/sources.csv`, `./run --sim-batch`,
  and the stale-data guard (`tools/freshness.py`: a `freshness.yaml` and a record written by the
  full run). New findings take ids in the R series from R10 onward only, so they cannot clash
  with P ids the ana-02 rerun may add. The openEMS run of the coupler uses at most 4 parallel
  jobs and caches its result per case (geometry, mask, frequency, mesh), so a rerun is fast.

## Allowed commands
- `./run *`
- `friday result write ana-03 *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the 1-RX
  netlist and per-board results dropped, and BP-01, 02, 03, 11, 22 and 23 added to the records
  step.
- 2026-12-08: the slide cap left the Acceptance (the user lifted it: "expanding it as needed");
  the deck is graded against docs/design-review-decks.md with its Methods section.

### 2026-12-09
Commits:
- (none)
Verify: not run
Independent review: not recorded
Blocked: friday parse gave invalid JSON (exit 0)

### 2026-12-09
Unblocked: was blocked: friday parse gave invalid JSON (exit 0)

### 2026-12-09
Commits:
- ea5c87a ana-03 step 1: move 17_rf_chain to 33_rf_chain; stage table with minimum, maximum, temperature and vendor value
- 2f4c4d3 ana-03 step 2: splitter bound for the unterminated ADF4158 input (R5), carried into TX, LO and RFIN levels
- 3129a66 ana-03 step 3: coupler Z1 by openEMS on JLC06161H-3313 (bare and with mask), /LO route loss from analysis 18 (R6)
- 865058c ana-03 step 3: record the coupler openEMS run (metrics and file hashes)
- 10840c4 ana-03 step 4: receive path to the mixer output (R8), both-sideband noise, gain blocks on 3.0 V, mixer bias through 49.9 ohm
- aea00ac ana-03 step 5: overload and protection (R4 corrected, R14 and R15 raised)
- b585444 ana-03 step 6: TX power, harmonics and the PA's pin 9 (R9 corrected, R1 confirmed, R16 and R17 raised)
- 9eb2a03 ana-03 step 7: Z1's computed coupling into the stage table and levels, run.py (one command, the loop to its fixed point), freshness record, where.py indexes 33_rf_chain
- 52015eb ana-03 step 7: the RF chain report and design-review deck on the new rfdata, runbook with what-ifs, report tests
- 9a07e32 ana-03 step 7: findings R6 corrected and R8 confirmed with the run's numbers, plain text for R16 and R17, BP-01/02/03/11/22/23 at the worst case, MANUAL and STATUS, final full run
- 028cca0 ana-03 audit fixes: LO and PLL input judged at the six TX cases with temperature, 1-RX results dropped, levels to their uncertainty, simulated-circuit sheets back in the writeup
- 09b621a ana-03: shorten the stage-table slide and the LO item title so both fit
Verify: Verify passed: ./run uv run pytest tests/test_rf_chain.py -q && friday result check ana-03 --files && ./run tools/build_report.py analysis/33_rf_chain --check
Independent review: not recorded
Blocked: review gaps remain: analysis/33_rf_chain/level_plan.py bound_corners() (built on c['low'] / c['high'], the 25 C corners); figures.py lines 624-626 and 770; deck.yaml lines 576 and 788-792; writeup.md lines 28 and 100-102; docs/findings.md R5 (line 69): The splitter bound (R5) is still added only to the 25 C datasheet corners. It is never combined with the temperature cases (low_hot, low_local). This was the last point of earlier gap 1 and it is still open. At the clamped 85 C local temperature the VCO loses another 0.4 dB, which puts the PLL input's low bound at about -10.1 dBm, under the ADF4158's -10 dBm minimum. The deck, writeup and R5 still say the PLL input is '0.3 dB inside at its low bound'. The writeup's Corners paragraph (line 67-69) lists the splitter bound as a corner and says 'Every extreme is taken at once for each check', so the PLL input's worst case under the analysis's own definition is not evaluated, and the verdict changes from inside to outside. The LO and TX bounds are also only at 25 C. The LO's status does not change because it is already a Gap.; Acceptance: not met: Every check (TX power, LO drive, RFIN level, stage compression, PA input) has typical and worst-case values and is judged at the worst case.

### 2026-12-09
Unblocked: was blocked: review gaps remain: analysis/33_rf_chain/level_plan.py bound_corners() (built on c['low'] / c['high'], the 25 C corners); figures.py lines 624-626 and 770; deck.yaml lines 576 and 788-792; writeup.md lines 28 and 100-102; docs/findings.md R5 (line 69): The splitter bound (R5) is still added only to the 25 C datasheet corners. It is never combined with the temperature cases (low_hot, low_local). This was the last point of earlier gap 1 and it is still open. At the clamped 85 C local temperature the VCO loses another 0.4 dB, which puts the PLL input's low bound at about -10.1 dBm, under the ADF4158's -10 dBm minimum. The deck, writeup and R5 still say the PLL input is '0.3 dB inside at its low bound'. The writeup's Corners paragraph (line 67-69) lists the splitter bound as a corner and says 'Every extreme is taken at once for each check', so the PLL input's worst case under the analysis's own definition is not evaluated, and the verdict changes from inside to outside. The LO and TX bounds are also only at 25 C. The LO's status does not change because it is already a Gap.; Acceptance: not met: Every check (TX power, LO drive, RFIN level, stage compression, PA input) has typical and worst-case values and is judged at the worst case.

### 2026-12-09
Commits:
- ea5c87a ana-03 step 1: move 17_rf_chain to 33_rf_chain; stage table with minimum, maximum, temperature and vendor value
- 2f4c4d3 ana-03 step 2: splitter bound for the unterminated ADF4158 input (R5), carried into TX, LO and RFIN levels
- 3129a66 ana-03 step 3: coupler Z1 by openEMS on JLC06161H-3313 (bare and with mask), /LO route loss from analysis 18 (R6)
- 865058c ana-03 step 3: record the coupler openEMS run (metrics and file hashes)
- 10840c4 ana-03 step 4: receive path to the mixer output (R8), both-sideband noise, gain blocks on 3.0 V, mixer bias through 49.9 ohm
- aea00ac ana-03 step 5: overload and protection (R4 corrected, R14 and R15 raised)
- b585444 ana-03 step 6: TX power, harmonics and the PA's pin 9 (R9 corrected, R1 confirmed, R16 and R17 raised)
- 9eb2a03 ana-03 step 7: Z1's computed coupling into the stage table and levels, run.py (one command, the loop to its fixed point), freshness record, where.py indexes 33_rf_chain
- 52015eb ana-03 step 7: the RF chain report and design-review deck on the new rfdata, runbook with what-ifs, report tests
- 9a07e32 ana-03 step 7: findings R6 corrected and R8 confirmed with the run's numbers, plain text for R16 and R17, BP-01/02/03/11/22/23 at the worst case, MANUAL and STATUS, final full run
- 028cca0 ana-03 audit fixes: LO and PLL input judged at the six TX cases with temperature, 1-RX results dropped, levels to their uncertainty, simulated-circuit sheets back in the writeup
- 09b621a ana-03: shorten the stage-table slide and the LO item title so both fit
- ceafeb7 ana-03 audit fix: splitter bound stacked on every temperature case for TX, LO and PLL input
- 8277bb5 ana-03 review fixes: splitter TX arm as the incident wave, LO high end labelled linear, overload and receive-path assumptions stated
- f21cf51 ana-03: TX splitter-bound high cases marked linear and unsettled, not pass
- 766d714 ana-03 second review: TX bound-high passes on the PA's 1 dB floor, overload at the highest TX over temperature, isolation to whole dB
- 78cddb6 ana-03: handover leakage low end at the lowest TX over the ambient, like the high end
- 92bc4d1 ana-03 third review: PA input judged with the splitter bound, worst cases over all cases, coupler figures to their mesh spread
- 57106c0 ana-03 final review: overload worst case includes the splitter bound with the PA at its typical 1 dB point
- 7fe226a ana-03 review fix: the TX summary slide labels its 30.2 dBm maximum as without the splitter bound, beside the bound-inclusive 32.9 dBm
Verify: Verify passed: ./run uv run pytest tests/test_rf_chain.py -q && friday result check ana-03 --files && ./run tools/build_report.py analysis/33_rf_chain --check (after the last review fix 7fe226a)
Independent review: Five independent review rounds. 1: splitter bound only at 25 C (fixed ceafeb7). 2: TX arm mismatch counted twice, LO high end a linear overstatement, overload and receive handover assumptions unstated, shortfall figures disagreeing (fixed 8277bb5, f21cf51). 3: TX compressed cases misjudged, overload at the 25 C TX maximum, isolation quoted to 0.1 dB, handover low leakage at 25 C (fixed 766d714, 78cddb6). 4: PA input worst case without the bound, coupler range too fine; sweep plus generic worst-case and uncertainty tests (92bc4d1). 5: overload worst case capped at the no-bound PA output (now the PA's typical 1 dB point, a labelled lower bound: isolation >= 52 dB, bring-up 35 dB, load >= 1.9 W), PA hot gain, R8 pull-up rows, R4 bring-up rule (57106c0); last review: one unlabelled 30.2 dBm maximum on the TX slide, fixed 7fe226a. Remaining full-suite failures predate ana-03 (files missing from this clone).
