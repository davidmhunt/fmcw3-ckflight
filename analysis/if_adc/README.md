# `analysis/if_adc/` — mixer output to the decimated samples (`brd-05`)

Screens the IF network after the mixer U29, the IF amplifier U45 (LT6232, quad), the converter U8 (LTC2292) and the as-built decimator
(Xilinx FIR Compiler, firmware commit `cb7f097`), from the mixer IF pins to the samples the FPGA sends (`IFA-01` to `IFA-09`).

## Hand-overs
- **Consumes:** `power` (rail voltage at each pin), `thermal` (local temperature), `clocks` (ADC clock, chirp timing, clock jitter), `rf_chain`
  (front-end gain and noise figure, mixer IF source, TX leakage). Read by `inputs.py`, never recomputed.
- **Creates:** `spec/firmware/decimator.yaml` (the as-built decimator: decimation, widths, rounding, each with its file and line at `cb7f097`).
- **Publishes:** `analysis/_shared/handover/if_adc.yaml` (step 9).

## Layout
`inputs.py` reads the hand-overs, the limits and the firmware extract; `models/` holds the pure physics (`if_network` IFA-01, `decimator`
IFA-03, `noise` IFA-02, then the later evaluations); `views.py` turns model output into coverage rows; `survey.py` assembles
`sim/survey.json`; `run.py` is the driver `tools/analyze.py` calls. Datasheet constants: `analysis/_shared/parts/{lt6232,ltc2292}.py`.

## Simulation
LTspice (the `fmcw3-sim` image) simulates the IF network with the LT6231 subcircuit of `LTC2.lib` for U45 (the LT6232 is the quad of the
same die; the library has no LT6232 entry). `sim/if_ac.py --plan` (tools image) writes the jobs, `./run --sim-batch python3 analysis/if_adc/sim/if_ac.py --run`
runs those with no stored result and stores each under `sim/ltspice/`; the domain build only reads them. A changed circuit shows as
"LTspice run not cached". The same two-half pattern runs `sim/leakage_step.py` (IFA-04, 100 ramps per run, `sim/leakage/`), `sim/u45_loop.py` (IFA-05 loop gain, `sim/u45_loop/`)
and `sim/adc_settle.py` (IFA-05 track-phase settling, `sim/adc_settle/`); `sim/_ltspice.py` is their shared batch helper. `models/headroom.py` and `models/u45_adc.py` write the decks and read the results.

## Commands
```bash
./run uv run python tools/analyze.py if_adc                                          # full build
./run uv run python tools/analyze.py --check --breadth-only --strict-numbers if_adc  # strict check, writes nothing
./run uv run python analysis/if_adc/inputs.py                                        # what the hand-overs give
./run uv run pytest -q analysis/if_adc/tests
```

Steps 7 and 8 of `brd-05` add pure models (no simulation): `models/adc_pins.py` (IFA-06, U8's pins and straps from the netlist), `models/matching.py` (IFA-09, RX1-RX2 match by a
per-part tolerance search), `models/range.py` (IFA-07, radar equation and the thermal-noise range from IFA-02's floor curves) and `models/harmonics.py` (IFA-08, harmonics of the
leakage beat from the sheets' distortion figures). The target size and detection SNR of IFA-07 are placeholders (not in `spec/targets.yaml`) and flagged on the rows.
