# 30_requirements: runbook

The requirements and capabilities of the 2-RX radar board, set with the user on 2026-12-08, the limits derived from them, the board parameter
sheet and the findings register (spec-01). The report and deck answer: what must the board do, which limits do the analyses test against,
and what does the board give the user's link budget.

## Rebuild everything

```
./run tools/build_report.py analysis/30_requirements
```

Runs `figures.py`, which reads `docs/requirements.md`, `docs/board-parameters.md`, the target set (`analysis/targets/default.yaml` through
`tools/targets.py`), the limits (`analysis/targets/limits.yaml` through `tools/limits.py`, recomputed from the target set) and the findings
register, then writes `build/*.csv`, `build/*.png` (charts and board images by `deck_figs.py`, which reuses the board drawing of
`analysis/13_parts_final`), `build/facts.json` (the report text too) and `deck.yaml` (never edit `deck.yaml`: edit `plain.yaml`, the plain
titles and text with `{tokens}` filled from the records, or `figures.py`). It builds
`reports/30_requirements.pdf`, `.pptx` and `_ppt.pdf` (gitignored). The deck is on `reports/templates/CPSL@Duke_Template.pptx` (not
committed; keep a copy at that path). A few seconds for the default set; no simulator. Check without building:
`./run tools/build_report.py analysis/30_requirements --check`. For another target set add `--targets NAME`: the capability charts are then
redrawn into `build/cap/` and the limits are recomputed for that set.

The three data steps each rebuild alone:

```
./run uv run python analysis/30_requirements/capability.py
./run uv run python tools/limits.py --table
./run uv run python analysis/30_requirements/render_findings.py
```

## Simulations and models

No circuit simulation. Python arithmetic over models that already exist:

- `capability.py`: the capability brief. Receive chain, IF response, firmware FIR, noise folding, radar equation and TX power from
  `analysis/17_rf_chain/level_plan.py`; ADC numbers and the firmware data-path ceiling from `analysis/11_board_1rx/adc_numbers.py` and
  `analysis/11_board_1rx/data_path.py`; new arithmetic for beat frequency, range window, resolution, velocity and the ADF4158 register words
  of the firmware. Writes the charts and their CSV files to `capability/` (committed for the default set; `build/NAME/` for another set with
  `--targets NAME`). `--print` prints the headline numbers and writes nothing. Estimates of the 2026-12-03 review that no model backs are
  labelled ESTIMATE wherever they are drawn.
- `tools/limits.py`: loads `analysis/targets/limits.yaml` and recomputes each limit from the target set (`--table` prints them, `--targets
  NAME` checks another set). Open limits have no value; the file says what settles each.
- `render_findings.py`: writes `docs/findings.md` from `findings_register.yaml` (`--check` fails when the file is stale).

Nothing opens in a GUI; the tables are read in `docs/requirements.md`, `docs/board-parameters.md` and `docs/findings.md`.

## Inputs and sources

- `docs/requirements.md` (REQ-01 to REQ-11), `docs/board-parameters.md` (the parameter sheet), `docs/findings.md`, `docs/firmware-asbuilt.md`.
- `analysis/targets/default.yaml` and `analysis/targets/limits.yaml`.
- `analysis/17_rf_chain/` (level model, stage table, FIR file), `analysis/11_board_1rx/adc_numbers.py` and `analysis/11_board_1rx/data_path.py`, `data/fir20.coe`
  (a copy of the firmware low-pass, see `data/README.md`).
- Firmware `davidmhunt/fmcw3-ckflight-fw` at `cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5` and the host script `ckflight/FMCW_RADAR_2v2` at
  `9cb3c7e8cc75de9ceffed1ef78a6ac3c04d1018e`, read only.
- The review `reports/temp/design_plan_review_2026-12-03.md` (untracked) for the estimates and the seeded findings.
- `regulatory.md`: the FCC and ETSI texts as published, quoted not interpreted.
- The user's answers: `runs/spec-01/notes.md` (untracked).

## Outputs

- `capability/`: `beat_vs_range`, `range_window`, `if_response`, `range_resolution`, `velocity`, `max_range`, `noise_floor`, `ism_band`,
  `if_max_trade` as PNG with the numbers in the CSV of the same stem; `req_window.csv`, `power_vs_quoted_limits.csv`,
  `firmware_chirp_registers.csv`; `capability.json`.
- `brief.md` (the brief for the session), `regulatory.md`, `findings_register.yaml`, `data/`.
- `build/` (generated, gitignored): the report tables, `facts.json`.
- `writeup.md`, `deck.yaml` (written by `figures.py`) and the built `reports/30_requirements.pdf`, `.pptx`, `_ppt.pdf` (not committed).
- `docs/requirements.md`, `docs/board-parameters.md` and `docs/findings.md` live outside this folder.

## Tests

- Target set: `./run uv run pytest tests/test_targets.py -q`.
- Every limit by a hand-worked value, and the stale-value refusals: `./run uv run pytest tests/test_limits.py -q`.
- The findings register format and the rendered file: `./run uv run pytest tests/test_findings.py -q`.
- The capability functions against hand calculations: `./run uv run pytest tests/test_capability.py -q`.
- The parameter sheet format: `./run uv run pytest tests/test_board_parameters.py -q`.
- The report and deck: `./run tools/build_report.py analysis/30_requirements --check`.

## Known gaps

- The values of the parameter sheet are provisional: typical case from the rf-01 model, no temperature, the schematic of today plus par-20.
  ana-01 to ana-09 verify them at 0 and 70 C.
- The beat-frequency window uses the IF network of rf-01 for both boards; the ADC input RC is not in the window.
- Radar range in the charts is thermal-limited and ignores clutter, window loss and detection statistics (a fixed 13 dB SNR); it is an
  illustration, not a requirement. The phase noise on the TX leakage is an ESTIMATE from the review.
- Range resolution is c / 2B for the programmed bandwidth; the real swept bandwidth (VCO tuning range, loop settling) is not measured.
- Regulatory text is quoted, not interpreted; the eCFR could not be fetched directly (see `regulatory.md`).
- The committed charts follow `analysis/targets/default.yaml` as it stood when they were drawn; rerun `capability.py` after it changes.