# 30_requirements: runbook

The requirements and capabilities of the radar and the limits derived from them (spec-01). Step 1, the capability brief, is
complete: what the boards as designed can do before any requirement is set. Steps 2 to 6 (the session with the user, the
requirements file, the derived limits, the findings register, the report and deck) are not built yet, so there is no
`writeup.md`, no `deck.yaml` and no report command in this folder yet.

## Rebuild everything

```
./run uv run python analysis/30_requirements/capability.py
```

Reads the target set (`analysis/targets/default.yaml` via `tools/targets.py`), the rf-01 level model, the ADC numbers of the
1-RX analysis and the firmware filter files; writes the figures (PNG) and the numbers beside them (CSV or JSON) to
`analysis/30_requirements/capability/` (committed for the default set). Takes about ten seconds; no simulator. For another set:
`./run uv run python analysis/30_requirements/capability.py --targets NAME`, which writes to `build/NAME/` (git-ignored).
`--print` prints the headline numbers and writes nothing.

## Simulations and models

No circuit simulation. One Python script, `capability.py`, that adds arithmetic over models that already exist and reuses their code:

- Receive chain, IF response, firmware FIR, noise folding, radar equation, TX power: `analysis/17_rf_chain/level_plan.py`
  (`analyse_board`, `if_gain_db`, `if_corners`, `fold_factors`, `radar_range_m`, `noise_floor_dbm`, `beat_hz`), read for both boards.
- ADC SNR (LTC2292, AD9237): `analysis/11_board_1rx/adc_numbers.py`; firmware data-path ceiling: `analysis/11_board_1rx/data_path.py`.
- New arithmetic: beat and window grids, range resolution c / 2B, chirp repetition, unambiguous velocity lambda / (4 PRI) and
  velocity resolution lambda / (2 N PRI), the radar equation over antenna gain and RCS, noise figure with a changed decimation filter or
  ADC, the overlap of a sweep with the allocation, and a Python copy of the firmware's ADF4158 register arithmetic.
- Estimates from the 2026-12-03 review that no model backs (phase noise on the TX leakage, the PLL loop and charge-pump numbers,
  corner isolation) are in `ESTIMATES` in the script and are labelled ESTIMATE wherever they are plotted or tabulated.

Command to run only the numbers: `./run uv run python analysis/30_requirements/capability.py --print`. Nothing opens in a GUI.

## Inputs and sources

- `analysis/targets/default.yaml` (chirp bandwidth, chirp time, band, TX power, antenna gain, through `tools/targets.py`). Values still `assumed` are shown as such.
- `analysis/17_rf_chain/stages.csv`, `chain.yaml`, `chain_1rx.yaml`, `data/fir_hpf_400khz_gain16.coe` (rf-01).
- `analysis/11_board_1rx/adc_numbers.py` and `analysis/11_board_1rx/data_path.py` (rx1-02).
- `data/fir20.coe`: a copy of the firmware's low-pass file, see `data/README.md`.
- Firmware `davidmhunt/fmcw3-ckflight-fw` at `cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5` and host script `ckflight/FMCW_RADAR_2v2` at
  `9cb3c7e8cc75de9ceffed1ef78a6ac3c04d1018e`, read only, recorded in `docs/firmware-asbuilt.md`.
- The review `reports/temp/design_plan_review_2026-12-03.md` (untracked) for the estimates.
- `regulatory.md`: FCC 47 CFR 15.247 and 15.249 and ETSI EN 300 440 as published, with how they were fetched.

## Outputs

- `capability/`: `beat_vs_range`, `range_window`, `if_response`, `range_resolution`, `velocity`, `max_range`, `noise_floor` and `ism_band` as PNG with the
  numbers in the CSV of the same stem; `power_vs_quoted_limits.csv`; `firmware_chirp_registers.csv`; `capability.json` (the headline numbers).
- `brief.md`: the agent-facing summary for the requirements session (one table per topic).
- `regulatory.md`, `data/fir20.coe`, `data/README.md`.
- `docs/firmware-asbuilt.md` (outside this folder): the firmware's as-built configuration, with file, line and commit.
- `writeup.md`, `deck.yaml` and the built `reports/30_requirements.*`: step 6, not yet.

## Tests

- Every headline function against a hand calculation (beat frequency, range window, range resolution, velocity, floor, radar equation, noise figure,
  regulatory arithmetic, ADF4158 registers), consistency with the rf-01 model, the output files, a changed target set:
  `./run uv run pytest tests/test_capability.py -q`.

## Known gaps

- The beat-frequency window uses the IF network of rf-01 (L12, L13, C13 and the LT6232 stage) for both boards; the 1-RX board has the LT6231 (same
  circuit values and the same data-sheet family); the ADC input RC is not in the window (analyses 11 and 16 simulate it).
- The 2-RX noise floor is the AD9238 as drawn today; the LTC2292 (the decision of 2026-12-03, par-20, not yet applied to the schematic) is shown
  as a variant scaled by SNR only (the convention of `analysis/11_board_1rx/adc_numbers.py`).
- Radar range is thermal-limited and ignores clutter, window loss, losses beyond rf-01's, TX leakage phase noise (an estimate is shown) and detection
  statistics (a fixed 13 dB SNR, an rf-01 assumption). It is not capped by the IF window; the window is shown beside it.
- Range resolution is c / 2B for the programmed bandwidth; a window function in the range FFT widens it, and the real swept bandwidth (VCO tuning range, loop settling) is not measured.
- The chirp repetition interval is ramp plus programmed delay; no measurement. The ADF4158 register words are the firmware's arithmetic reproduced in Python; no board was read back.
- Regulatory text is quoted, not interpreted; the eCFR could not be fetched directly (see `regulatory.md`).
- The committed figures follow `analysis/targets/default.yaml` as it stood when they were drawn; rerun after the target set changes.
