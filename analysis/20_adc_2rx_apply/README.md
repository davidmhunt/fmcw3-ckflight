# 20_adc_2rx_apply: runbook

par-16: the AD9238BSTZ-65 (U8, option A2) and the RT9013-30GB(Z00) (U39) in the 2-RX schematic, with the
thermal, supply-rejection and power-up checks, and the report and deck. Placement, routing and
Update PCB are not part of it (par-18).

## Rebuild

```
./run tools/build_report.py analysis/20_adc_2rx_apply
```

Writes `reports/20_adc_2rx_apply.pdf`, `.pptx` and `_ppt.pdf` (gitignored). `--check` validates the
deck and the write-up without building. `figures.py` runs first and writes `build/` and `deck.yaml`.
It reads `kicad/` only (it runs `kicad-cli` ERC, DRC, a netlist export and a schematic PDF, and
`parts/bom.py --offline --check` into `build/`); it writes nothing under `kicad/`.

## Steps

| Step | Command | Output | Test |
|---|---|---|---|
| Thermal (step 2) | `./run --native python3 analysis/20_adc_2rx_apply/thermal.py` (`--geom` re-reads the board with pcbnew; `--check` compares with the stored file) | `sim/thermal.json`, `sim/thermal_geom.json` | `tests/test_par16_thermal.py` |
| Supply rejection (step 3) | `./run --native python3 analysis/20_adc_2rx_apply/psrr.py` | `sim/psrr.json` | `tests/test_par16_psrr.py` |
| Power-up board facts (step 4) | `./run --native python3 analysis/20_adc_2rx_apply/powerup_board.py` | `sim/powerup_board.json` | `tests/test_par16_powerup.py` |
| Power-up simulation (step 4) | `./run --sim sh -c "xvfb-run -a python3 -u analysis/20_adc_2rx_apply/powerup.py"` (`--quick`, `--jobs N`; `--verdict-only` recomputes the verdict of the stored result without a simulator) | `sim/powerup.json` | `tests/test_par16_powerup.py` |
| Apply the change list (step 6, done once) | `python3 analysis/20_adc_2rx_apply/apply_adc.py --dry-run` (refuses to run twice; writes `kicad/` only when `./run --native tools/kicad_ipc.py status` prints `closed`) | the `kicad/` sheets and `libs/fmcw3.lib` | `tests/test_par16_adc.py` |
| Report and deck (step 10) | the rebuild command above | `build/*.csv`, `build/sheet_*.png`, `build/facts.json`, `deck.yaml` | `tests/test_par16_report.py` |

The simulation run takes a long time (361 LTspice runs); the stored `sim/powerup.json` is what the
report reads, so the report builds without a simulator. Opening a model in a GUI: the power-up runs
generate their LTspice netlists in a temporary directory and keep none, so there is no `.asc` to open
with `./run --sim-gui ltspice` (a known gap below). The thermal and supply-rejection steps are
closed-form Python (no GUI).

What to probe in the stored results:
- `sim/thermal.json`: `u39.A_datasheet`, `u39.B_jedec_highk`, `plates["L2+L5"].by_h["10"]` (2-RX copper),
  `handoff.proposal` (2 vias), `board_flag` (whole-board rise).
- `sim/psrr.json`: `ldo["RT9013-30"].spur_fundamental` (curve, peak, none), `noise_vs_adc_dB_no_rejection`,
  `ripple_3v8`, `bringup_measurement`.
- `sim/powerup.json`: `verdict` (per pin, none and chosen fix sets), `sets.main` (the 96 main runs),
  `steady` (clock and control pins at 40 MSPS), `decision`.

## Inputs

- `parts/adc2rx_changes.csv`: 53 rows, par-16 step 5 (from par-15's pin map and your choices).
- `docs/firmware-adc-change.md`: the U30 pin map (three tables read as data by `figures.py`).
- `kicad/fmcw3.kicad_sch` and `.kicad_pcb`: the schematic and board today.
- `analysis/16_adc_2rx/sim/power.json`: the power budget (par-15).
- `analysis/15_rx1_powerup/`: the power-up models (buck, LD39200, TPS3808, LT6231, BAT54C fits).
- `checks/baseline.json`: the ERC and DRC baseline of upstream.
- Datasheets by manifest id and page: `adi-ad9238-datasheet`, `richtek-rt9013-datasheet`,
  `ti-lp5907-datasheet`, `ti-tlv755p-datasheet`, `ti-lmr51420-datasheet`, `amd-ds181-artix7-datasheet`,
  `nexperia-bat54-datasheet`.
- `reports/templates/CPSL@Duke_Template.pptx` (not committed) for the deck.

## Outputs

- `writeup.md`, `deck.yaml` (written by `figures.py`), `reports/20_adc_2rx_apply.*` (built, not committed).
- `build/`: `changes.csv`, `pinmap.csv`, `u8pins.csv`, `thermal.csv`, `psrr.csv`, `powerup.csv`,
  `checks.csv`, `handoff.csv`, `decisions.csv`, `sheet_*.png`, `facts.json`, `checks_cache.json`.

## Tests of the headline numbers

`./run uv run pytest tests/test_par16_report.py -q`: the thermal, supply-rejection and power-up
numbers of the report against the stored `sim/*.json`, every change row in a group, the pin map against
the firmware doc, and the deck's "How to reproduce" slide. The step tests are listed in the table above.

## Known gaps

- The RT9013 power-up model is behavioural (no vendor model on file); the AD9238 clamp parameters are
  swept, not given; the RT9013 PSRR is a graph reading that ends at 1 MHz.
- The AD9238 has no AC PSRR in its datasheet, so the broadband-noise criterion stays unresolved until
  the lay-03 bring-up measurement or an answer from ADI.
- No LTspice `.asc` is kept for the power-up runs.
- The thermal model is a conservative network estimate, not a field simulation; the board-level
  ambient and cooling are not modelled.
- ERC and DRC are re-run by `figures.py` and cached in `build/checks_cache.json` while `kicad/` and the
  baseline are unchanged; only errors by type are compared (warning counts jitter).
