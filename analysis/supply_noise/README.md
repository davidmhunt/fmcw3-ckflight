# `analysis/supply_noise/` — switching tones and regulator noise to every sensitive pin (`brd-06`)

Carries the buck tones (U17, U18, U19), the PA keying step and regulator noise to every sensitive supply pin and to the tune line, and turns each into a spur or
a noise floor (`SNS-01` to `SNS-08`). Built in steps; this file lists what each step has added.

## Hand-overs
- **Consumes:** `power` (buck operating points, 12 V input and output capacitance, regulator step response, rails at each pin), `layout` (12 V trace inductance),
  `clocks` (PLL loop transfer, phase noise, VCO tuning, chirp), `rf_chain` (front-end gain, TX power, leakage), `if_adc` (IF gain, decimator, board noise figure, converter).
  Read by `inputs.py`, never recomputed.
- **Publishes:** `analysis/_shared/handover/supply_noise.yaml` (a later step).

## Layout
`inputs.py` reads the hand-overs; `models/pins.py` walks the netlist to the sensitive supply pins; `models/caps.py` is the capacitor model (DC-bias derating, ESR, ESL);
`sim/digitise.py` reads the regulators' rejection curves from the datasheet PDFs into `sim/curves.json` and writes the shared library
`analysis/_shared/sim/spice/regulators_ripple.lib` (never edit that by hand; a test regenerates it); `models/paths.py` writes the AC decks (one per source rail and corner; `sim/ripple_ac.cir` is the typical 3V8 one) and turns the tones at the pins and at the converter into rows (SNS-01, SNS-05);
`models/tune.py` carries the 12 V tones (the three bucks' input pulses through the 12 V ladder, `sim/tune_line.cir`) through U21, U7 and the PLL tune-line transfer to the VCO sideband and the leakage spur (SNS-02);
`models/sheets.py` holds the sheets' supply sensitivities and regulator noise densities (`sim/digitise_sens.py` reads the gain-against-supply plots into `sim/sens.json`); `models/modulation.py` carries the pin tones as AM and FM, the clock-supply tones as reference spurs and jitter, and the 3V3D load noise (SNS-03, SNS-06; its voltage-transfer decks `noise/3V8/*` are stored with the others);
`models/keying.py` and `sim/tran.py` (ngspice transient, `sim/tran/<hash>.json`, `sim/pa_keying.cir` the typical single-event deck) carry the PA enable step on 5V6 and 5 V from the published step response to the 5VF ripple and the IF band (SNS-04);
`models/floors.py` is the receive floor from the phase noise on the TX leakage (the formula of `leakage_phase_noise_dbm_hz`) and the regulators' own noise at the VCO, tune line and gain stages (SNS-07, SNS-08);
`sim/ripple_ac.py` runs a deck in ngspice and stores `sim/ac/<hash>.json` (the build only reads those; `--plan` lists the decks, `--run` runs those without a result); `views.py` turns model output into coverage rows; `survey.py`
assembles `sim/survey.json`; `run.py` is the driver `tools/analyze.py` calls.

## Commands
```bash
./run uv run python tools/analyze.py supply_noise
./run uv run python analysis/supply_noise/inputs.py                 # what the hand-overs give
./run --native python3 analysis/supply_noise/sim/digitise.py --write   # re-read the figures (needs mutool)
./run uv run python analysis/supply_noise/sim/digitise.py --lib        # rewrite the shared library from sim/curves.json
./run uv run python analysis/supply_noise/sim/ripple_ac.py --run     # ngspice AC decks with no stored result
./run uv run python analysis/supply_noise/sim/tran.py --run          # ngspice transient decks (PA keying) with no stored result
./run uv run pytest -q analysis/supply_noise/tests
```
