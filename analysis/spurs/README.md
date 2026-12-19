# `analysis/spurs/` — frequency plan, in-band spur levels, and TX harmonics (`brd-10`)

Places every periodic source of the 2-RX board against the IF and RF bands (aliasing through the 40 MSPS ADC and the decimate-by-20 FIR included), judges each in-band coincidence by its published hand-over level against `spur_limit_dbm`, and checks TX harmonics against the cited regulatory texts (`SPR-01` to `SPR-03`).

## Hand-overs
- **Consumes:** `power` (buck operating points, switching frequency spread and fold-back), `clocks` (clock frequencies, PFD rates, chirp timing, PLL spur positions), `rf_chain` (TX power, TX harmonics, leakage beat, front-end gain/NF), `if_adc` (IF gain, decimator response, board noise figure, converter full scale), `supply_noise` (supply-tone spurs in TX and decimated IF). Read by `inputs.py`, never recomputed.
- **Publishes:** `analysis/_shared/handover/spurs.yaml` (`spur_table`, `frequency_plan`, `not_published`, `tx_harmonics_vs_regulatory`).

## Layout
- `inputs.py` — reads the five consumed hand-overs and `spec/` (`limits.yaml`, `targets.yaml`, `firmware/decimator.yaml`, `regulatory.md`), lists unpublished levels.
- `models/plan.py` — `SPR-01` frequency plan: harmonics of every periodic source, chirp mixing products, ADC and decimator aliasing.
- `models/levels.py` — `SPR-02` in-band spur levels from published hand-overs against `spur_limit_dbm`, evaluated per row as the if_adc floor at the spur's folded frequency plus 10 log10(1/T) (the way supply_noise does); the band-average form is a stated reference only.
- `models/harmonics.py` — `SPR-03` TX harmonic levels against `spec/regulatory.md` (FCC 15.247 with the restricted-band sentence via 15.209(a), FCC 15.249, ETSI EN 300 440; the fundamental rows too; `spec/regulatory-restricted-bands.md`), row by row "if this rule applies".
- `views.py` — formats model outputs into `coverage.yaml` rows and `spurs.yaml` hand-over structures.
- `survey.py` — thin assembler writing `sim/survey.json` and checking/writing `coverage.yaml`.
- `publish.py` — writes `analysis/_shared/handover/spurs.yaml`.
- `diagrams.py` — generates frequency-plan and spur-level charts into `build/fig/`.
- `run.py` — CLI driver called by `tools/analyze.py`.

## Commands
```bash
./run uv run python tools/analyze.py spurs
./run uv run python analysis/spurs/inputs.py
./run uv run python analysis/spurs/survey.py --set antenna_gain_dbi=12   # what-if, writes nothing
./run uv run pytest -q analysis/spurs/tests
```
