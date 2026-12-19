# `analysis/digital_io/` — FPGA Pins, Configuration, USB, SD, and ADC Bus (`brd-09`)

Breadth screening of every pin of `U30` (`XC7A100T-1FTG256I`, all 256 pins) and every digital
interface on the 2-RX board (`DIO-01` to `DIO-07`).

## Hand-overs
- **Consumes:** `analysis/_shared/handover/power.yaml` (`rail_setpoints`, `rail_voltage_at_pin`).
- **Publishes:** `analysis/_shared/handover/digital_io.yaml` (`bank_vcco`, `configuration_and_jtag`,
  `interface_throughput`, `enable_reset_pg_polarity`, `interface_summary`).

## Commands
```bash
# Full build (survey + diagrams + tests + cardkit HTML/PPTX/PDF)
./run uv run python tools/analyze.py digital_io

# Strict breadth check (writes nothing)
./run uv run python tools/analyze.py --check --breadth-only --strict-numbers digital_io

# Quick aligned summary without writing files
./run uv run python analysis/digital_io/run.py --show

# What-if check (e.g. changing R300 pull-down on /PA_EN)
./run uv run python analysis/digital_io/run.py --set R300=2.2k

# Domain unit tests
./run uv run pytest -q analysis/digital_io/tests
```
