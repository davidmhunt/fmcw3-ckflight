# ana-01: Power tree: rail loads, buck operating points, regulators, thermal and the 12 V input
Status: approved
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_power.py tests/test_temperature_audit.py -q && ./run tools/build_report.py analysis/31_power --check
Hardware: none

## Goal
One model of the power tree of the 2-RX board, read from today's netlist: the load on every rail,
whether each buck runs where its datasheet says it should, whether each regulator has headroom, a
stable output capacitance and a safe junction temperature at the required ambient, whether every
fitted part is inside its rated temperature range there, and what the 12 V input survives. It holds when the `31_power` report gives each check a typical and a
worst-case value against its limit, and findings P1, P2, P4, P6 and P9 are
answered in `docs/findings.md`.

## Steps
1. Loads. Move `analysis/12_rail_loads` (`consumers.py`, `currents.py`, `loads.py`, `vccint.py`)
   and the rail tables of `analysis/16_adc_2rx/power.py` into `analysis/31_power`, reading the
   2-RX netlist. Refresh every row for the parts in today's netlist (the LTC2292 with the
   LP5907-3.0 at U39 after par-20, the QPA9501 at the required TX power,
   with its current marked unknown where the datasheet does not give it), each with typical and
   maximum and the datasheet page.
2. Bucks U17-U19, from the LMR51420 datasheet equations, per rail and over the required 12 V input
   range and the switching-frequency minimum and maximum: duty and on-time against the minimum
   on-time, and the input voltage at which frequency foldback starts (P1); ripple current with the
   APS0650M330A and its tolerance against the recommended ripple range (P2); peak current against
   the inductor saturation current and the current limit; output ripple with the output capacitors
   derated; what the datasheet lets one say about loop stability with the fitted L and C, and what
   cannot be shown without the encrypted model. Options for the register: inductor value, the
   500 kHz variant for U17, U17 fed from 5V6, each with its effect on every check above.
3. Regulators U20-U25, U21, U39: input headroom at the worst case, load against
   rating, dissipation, and the derated output capacitance against each datasheet's stability
   range (P6).
4. Thermal. Reuse the board-copper method of `analysis/20_adc_2rx_apply/thermal.py` (that folder
   is the AD9238 fallback record since par-20). Total dissipation of the board; junction
   temperature of the PA (junction-to-case plus the board path, not junction-to-case from
   ambient), U8, U39, the LD39200s and the FPGA at the maximum required ambient, with the board's
   own heating included; the cooling the requirement implies, or the margin (P9).
5. Temperature audit of every fitted BOM line of the 2-RX (`temperature_audit.py`, from the
   netlist, `parts/final_parts.csv` and `parts/decisions.csv`). Per line: the rated operating
   range with its datasheet id and page (the JLC attribute where no sheet is on file, marked as
   such); for capacitors the dielectric class with its temperature limit and change, and the
   rated against the applied voltage; for resistors the power against the rating at temperature,
   and the TCR of the dividers that set a voltage or a current (the regulator feedback dividers,
   RSET R1, the VCM and CLK dividers); for inductors and beads the current rating at
   temperature; and the local temperature at the part from step 4 at the minimum and maximum
   required ambient. Outputs `temperature_audit.csv` (one row per BOM line and board) and
   `local_temperature.csv`, which the later analyses read for their corners (goal rule). A part
   outside its range, a commercial-grade part (0 to 70 C) and a line with no rating on file each
   become a row in `docs/findings.md`.
6. 12 V input: derated input capacitance against the LMR51420 recommendation, a hot-plug overshoot
   estimate against the 25 V capacitors and the regulator maximum, and what a reversed or
   over-voltage adapter does. Protection options for the register (P4).
7. Tests (`tests/test_power.py`: each headline by an independent hand calculation; the netlist
   dependency test; `tests/test_temperature_audit.py`: every fitted BOM line of the 2-RX has a
   row, and a part hand-checked from its datasheet per class), report and deck with runbook,
   `docs/findings.md`, BP-27 (12 V input range and current) and BP-28 (ambient) of
   `docs/board-parameters.md` set to this analysis's worst-case value with its source, and the
   superseded folders retired as the goal rule says (`12_rail_loads`; the power part of 16).

## Acceptance
- Every load row cites a datasheet id and page and gives typical and maximum, and is the part in
  today's netlist (the LTC2292, the LP5907-3.0 and the QPA9501), not one since
  replaced.
- The on-time, ripple-ratio, saturation and current-limit checks are stated per rail, at the
  worst case over the required input range, each against a datasheet limit with its page.
- Each junction temperature includes board self-heating and names the ambient it assumes.
- Every fitted BOM line of the 2-RX has a row in `temperature_audit.csv` with its rated range,
  the source of that rating and its local temperature at both ends of the required ambient;
  every part outside its range and every line with no rating on file is a finding.
- P1, P2, P4, P6 and P9 each end confirmed, corrected or closed in `docs/findings.md`, with options
  where a change is proposed.
- BP-27 and BP-28 in docs/board-parameters.md carry this analysis's worst-case value and source.
- The deck has no more than 25 slides.

## Out of scope
- Start-up and shut-down behaviour (ana-02) and ripple reaching the loads (ana-05).
- Any change to the schematics. Layout parasitics.

## Allowed commands
- `./run *`

## Log
- 2026-12-08: amended to the 2-RX only (the user shelved the 1-RX, goal rx1-shelved); the 1-RX
  netlist, AD9237 row and per-board results dropped, and BP-27 and BP-28 added to the records step.
- 2026-12-08: `analysis/12_rail_loads` retired (`fallback: true`, superseded by `31_power`), and
  `tests/test_rail_loads.py` removed with it (13ee51e): its checks were of the retired 1-RX and
  2-RX rail model, and their 2-RX content now lives in `tests/test_power.py` against `31_power`.
- 2026-12-08: commits 2b4f8eb, 2f20a30 and 2edc45d on `friday/analysis` are outside work (plan and
  deck-standard commits the user directed), not ana-01 work; they carry no `Directive: ana-01`
  line on purpose (decision relayed by the orchestrating session).
