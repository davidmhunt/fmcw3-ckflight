# `analysis/clocks/` — clock tree, PLL loop, phase noise and chirp (`brd-08`)

Breadth screening of the clock tree (Y2 and U6 to the FPGA, the ADC and the ADF4158 reference), the PLL loop of U1, U7 and the
VCO U10, its programming as the firmware writes it, the chirp and the intrinsic phase noise (`CLK-01` to `CLK-09`). The as-built
40 MHz PFD (`_40` rows) is the main case; the 20 MHz PFD (`_20` rows) is a special case beside it and is never presented as the
board as built. The register words are what the firmware code computes; no board was read back.

## Hand-overs
- **Consumes:** `analysis/_shared/handover/power.yaml` (`rail_voltage_at_pin`); `spec/chirp.yaml` (the chirps and PFD cases).
- **Publishes:** `analysis/_shared/handover/clocks.yaml` (`publish.py`: clock frequencies, PFD rate, chirp timing, VCO tuning,
  loop margins and transfers, phase noise, clock jitter, spur positions, reference accuracy, probe levels, missing quantities).

## Layout
`models/` holds the physics (`registers`, `loop`, `chirp`, `phase_noise`, `pll_spurs`, `tree`, `reference`); `views.py` turns
their rows into the coverage rows of `sim/survey.json`; `survey.py` assembles it; `publish.py` writes the hand-over; `run.py`
runs both and writes the freshness record. `coverage.yaml` answers every evaluation by `answers:`.

## Commands
```bash
# Full build (survey, hand-over, freshness record; about two minutes) then the cardkit report
./run uv run python tools/analyze.py clocks

# Strict breadth check (writes nothing)
./run uv run python tools/analyze.py --check --breadth-only --strict-numbers clocks

# Print the committed survey
./run uv run python analysis/clocks/run.py --show

# Domain unit tests
./run uv run pytest -q analysis/clocks/tests
```
