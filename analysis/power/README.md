# Power Domain (`analysis/power/`)

## Question & Scope

**Question:** Does every power rail on the 2-RX board stay within the PDF-verified recommended operating
window of every powered IC supply pin across corners, and does every LDO maintain positive input
headroom?

**Covered now (PWR-01):**
- All 11 power rails (`/power/12V`, `/1V0`, `/3V8`, `/power/5V6`, `/10V`, `/5V`, `/1V8`, `/3V3A`,
  `/3V3D`, `/3V0`, `/fpga/adc/3V0`)
- All 7 LDO input-headroom paths (`U20`, `U21`, `U22`, `U23`, `U24`, `U25`, `U39`) and the 3 bucks
  (`U17`, `U18`, `U19`) as sources
- All 39 `(rail, part, pin_group)` supply-pin evaluations discovered from the live `kicad/` netlist,
  including series ferrite-bead DC drops (`BLM18PG181SN1D`, `MPZ2012S101AT000`) and series enable
  resistors (`R22`/`R23` on `U11`/`U16`)
- The set-point networks: the 12 V input path (`CON2`, `FB11`) and the seven feedback dividers

**Subject of `coverage.yaml`:** every part of class U, `Y2`, and every capacitor, resistor, inductor,
bead, LED and connector on a rail, behind a rail bead or choke, or on a regulator's switch, bootstrap,
feedback, adjust or LED net. Each is in a row or excluded with a reason that names the evaluation that
takes it up. `./run uv run python tools/coverage.py analysis/power` shows the counts.

**Not covered yet (added by later steps of `brd-01`):** load currents and dissipation (PWR-02, PWR-10),
buck operating points (PWR-03), loop stability and load steps (PWR-04, PWR-06), output capacitance
(PWR-05), the 12 V input transient (PWR-07, with P4 and P22), passive ratings (PWR-08) and output
overload (PWR-09). The supply passives those steps evaluate are in the exclusions of `coverage.yaml`
until then.

## Layout

- `models/` — pure, independently testable physics & SPICE modules (`common.py`, `input_rail.py`, `bucks.py` (set point; PWR-03: on-time against the 70 ns minimum, fold-back input, ripple current and inductor peak against saturation of U17-U19, published as `buck_operating_point`), `ldos.py`, `supply_pins.py`, `spice_tree.py`, `loads.py` (PWR-02: typical and maximum current of every load, sums per rail and at 12 V; named assumptions A-PA, A-J2, A-SD, A-FPGA, A-IO), `dissipation.py` (PWR-10: dissipation of every part on the rails, published as `dissipation_per_part`))
- `sim/` — committed SPICE netlist (`power_tree.cir`), LTspice schematic (`power_tree.asc`), custom symbols (`reg_ic.asy`, `bead.asy`), and `survey.json` (uses shared building blocks in `analysis/_shared/sim/spice/regulators_dc.lib` and `runner.py`)
- `views.py` — presentation tables, Rule 9 row assembly, and hand-over payload formatting (separated from physics)
- `diagrams.py` — generates KiCad schematic crops (`tools/pictures.py`) and netlist-derived connection diagrams into `build/fig/`
- `survey.py` — thin assembler wiring `models/` + `views.py` to write `sim/survey.json` and `analysis/_shared/handover/power.yaml`
- `run.py` — thin CLI (`--check`, `--show`, `--survey`, `--deep`, `--set`)
- `deep/` — deep-dive block models & cached SPICE testbenches (`deep/headroom/` for P10: `headroom_deep.py`, `headroom_bench.{cir,asc}`)

## Cross-Domain Hand-Overs

- **Consumes:** None (evaluates divider/passive TCR over `ambient` `0..70 °C` and fixed `rated_bound`
  `0..155 °C` without consuming `thermal.yaml`).
- **Publishes:** `analysis/_shared/handover/power.yaml` (`rail_setpoints`, `rail_voltage_at_pin`,
  `ldo_headroom` — published non-placeholder in one pass).

## Commands

```bash
# Run full domain (survey -> freshness -> domain tests -> card render -> index)
./run uv run python tools/analyze.py power

# Validate everything without writing any tracked files (Rules 2-6, 8, 9)
./run uv run python tools/analyze.py --check --strict-numbers power

# Check staleness only
./run uv run python tools/analyze.py --stale power

# Print aligned tables without writing files
./run uv run python analysis/power/run.py --show

# Render cards directly (outputs to gitignored reports/cards/power/)
./run uv run python tools/render_cards.py analysis/power/cards.yaml --strict-numbers
```

## What-If Examples

Test resistor changes without modifying `kicad/` or committed data:

```bash
# Re-center 3V3A (U24) from 18.7k/3.3k (3.333 V) to 17.5k/3.3k (3.152 V) for P15
./run uv run python analysis/power/run.py --set R47=17.5k

# Re-center 1V8 (U23) from 49.9k/18.7k (1.834 V) to 48.7k/18.7k (1.802 V) for P16
./run uv run python analysis/power/run.py --set R45=48.7k

# Raise 5V6 buck (U19) slightly to check U22 headroom vs 6.0 V VIN ceiling (P10)
./run uv run python analysis/power/run.py --set R36=105k
```
