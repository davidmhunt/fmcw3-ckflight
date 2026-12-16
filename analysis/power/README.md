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

**Covered by later steps:** load currents and dissipation (PWR-02, PWR-10), buck operating points
(PWR-03), and the loop and load steps (PWR-04, PWR-06): phase margin and start-up peak of U17-U19 by a
behavioural averaged loop fitted to the LMR51420's Figure 9-6, checked by a cycle-by-cycle switching
model (`sim/buck_*.cir`), and the load step of every regulated rail, the PA enable included, the LDOs
by closed-loop models fitted to each sheet's load transient (`sim/ldo_step_*.cir`). Both use the shared
`analysis/_shared/sim/spice/regulators_ac.lib`.

The output capacitance and ESR of the seven linear regulators (PWR-05) are put against each datasheet's
stability window after derating the ceramics for DC bias, tolerance and 70 °C (`cap_*` and `esr_*` rows).

The 12 V input (PWR-07) is screened by `models/input_rail.py`: the steady range at 11.4 and 12.6 V, the
hot plug and plug-in current (ngspice decks `sim/hotplug_{typ,cmin,cmax}.cir`: the ceramics as charge-state
elements built from their DC-bias curve, FB11 as TDK's SPICE model, the adapter lead swept over an assumed
0.5 to 2 uH and 0.03 to 0.4 ohm because none is on file), the reversed supply, the ripple current of the
three bucks in the input capacitors as their self-heating (`sim/ripple_12v.cir` and Samsung's
temperature-rise curve), and a buck's high-side switch failed short (P20).

The ratings on the rails (PWR-08, `models/ratings.py`) put each capacitor's DC voltage (every fitted capacitor on a rail, behind a bead or
R302, on a bootstrap net or on an adjust pin) against the rated voltage on its own sheet, each bead's and RF choke's load against its rated
current, and each resistor's and LED's PWR-10 power against its rating, all at the 70 C board ambient (`rate_*` rows; named assumptions
A-NET, A-VEN, A-TAMB). The overload of each regulator output (PWR-09, `models/faults.py`) takes the regulator at its current limit:
the buck's inductor peak and 12 V input current (Equation 8 of the sheet, A-ETA, A-SHORT) and, for each linear regulator, the
current its source must give against what the source guarantees and the current through the beads between it and a shorted load
(A-ISCMAX; `fault_*` rows).

**Not covered here:** a bench measurement of any current the sheets do not give (the PA stage-1 current through R302, the LNA enable
current), and the temperatures of the shorted parts (brd-02).

## Layout

- `models/` — pure, independently testable physics & SPICE modules (`common.py`, `input_rail.py` (the 12 V rail corners; PWR-07: steady range, hot plug, plug-in current, reversed supply, input-capacitor ripple, buck switch short; named assumptions A-CABLE, A-PLUG, A-BEAD, A-RIPPLE), `bucks.py` (set point; PWR-03: on-time against the 70 ns minimum, fold-back input, ripple current and inductor peak against saturation of U17-U19, published as `buck_operating_point`), `ldos.py`, `supply_pins.py`, `spice_tree.py`, `loads.py` (PWR-02: typical and maximum current of every load, sums per rail and at 12 V; named assumptions A-PA, A-J2, A-SD, A-FPGA, A-IO), `ratings.py` (PWR-08: capacitor voltage, bead and choke current, resistor and LED power against the ratings at the board ambient; A-NET, A-VEN, A-TAMB), `faults.py` (PWR-09: each regulator output overloaded or shorted against its inductor, beads and source; A-ETA, A-SHORT, A-ISCMAX), `dissipation.py` (PWR-10: dissipation of every part on the rails, published as `dissipation_per_part`), `output_caps.py` (capacitance at each regulator output derated for DC bias, tolerance and 70 °C; PWR-05: that capacitance and its ESR against the stability window of U20-U25 and U39, A-CBIAS, A-CESR), `buck_loop.py` (PWR-04, PWR-06 of U17-U19: the amplifier fit to Figure 9-6, phase margin, start-up peak and load step, named assumptions A-EA, A-SE, A-FP, A-ANC, A-STEP, A-CLAMP), `ldo_step.py` (PWR-06 of the seven LDOs: closed-loop fits to the sheets' load transients, A-FIGC, A-LDOPM, A-LPWI, A-FIX))
- `sim/` — committed SPICE netlist (`power_tree.cir`), LTspice schematic (`power_tree.asc`), custom symbols (`reg_ic.asy`, `bead.asy`), the loop and load-step decks (`buck_ss_u1x.cir` averaged loop and step, `buck_sw_step_u1x_{t,w}.cir` and `buck_sw_start_u1x_{t,w}.cir` switching step and start-up, `buck_sw_anchor.cir` the Figure 9-6 check, `ldo_step_uxx.cir`), the 12 V input decks (`hotplug_{typ,cmin,cmax}.cir`, `ripple_12v.cir`; they include TDK's `datasheets/files/tdk/mpz2012s101at000_p.mod`), and `survey.json` (uses shared building blocks in `analysis/_shared/sim/spice/regulators_dc.lib`, `regulators_ac.lib` and `runner.py`)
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
