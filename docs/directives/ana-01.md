# ana-01: Power tree: rail loads, buck operating points, regulators, thermal and the 12 V input
Status: done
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

### 2026-12-08
Commits:
- 0b820fd ana-01 step 1: loads in analysis/31_power from the 2-RX netlist
- 78fd3c1 ana-01 step 2: bucks U17-U19 against the LMR51420 equations (31_power/bucks.py)
- 1002c1c ana-01 step 3: linear regulators U20-U25, U39 (31_power/regulators.py)
- 0e4e618 ana-01 step 4: thermal model of the 2-RX board (31_power/thermal.py)
- 01afa0b ana-01 step 5: temperature audit of every fitted 2-RX BOM line (31_power/temperature_audit.py)
- 87a4e49 ana-01 step 6: 12 V input (31_power/input12v.py): input capacitance, hot plug, reverse and over-voltage, protection options (P4)
- 13ee51e ana-01 step 7: power report and deck (31_power), findings P1/P2/P4/P6/P9 answered, P10-P12 added, BP-27/BP-28, 12_rail_loads retired
- 718b8f3 ana-01 review fixes: cold local temperature is the ambient minimum, hot-plug netlist and .asc, deck counts, J2 allowance raised (P13), runbook test, archived 12_rail_loads report
- ebe6695 ana-01 review gaps: Log records the removal of tests/test_rail_loads.py and the outside commits 2b4f8eb, 2f20a30, 2edc45d; MANUAL and runbook index rows of 31_power name the hot-plug circuit
- eb7b201 regenerated outputs from the spec-01 targets (outside ana-01 work, recorded so finish can run)
Notes:
2026-12-08: Dispatched from thinkpadP15v3 to thinkpadP15v3
- step 3 (regulators.py) candidate findings for step 7, P6: U21 (TPS7A4901, 10.1 V out) has C98 10 uF 25 V X5R 0805 as its only derated output capacitor; the DC-bias curve gives -77 % at 10 V, so 1.5 uF at the worst case (2.3 uF typical) against the 2.2 uF minimum (ti-tps7a49 p5). Option: add one more 10 uF 25 V part (min 2.96 uF).
- step 3, P6: U39 (LP5907, 3.0 V) output is 2 x 1 uF 0603 plus 4 x 100 nF with no DC-bias curve on file; the 0.7 uF minimum is met if they lose less than 62 % to bias; not shown from data on file.
- step 3, P6: LD39200 Figure 20 (p13) draws the stable area only above an ESR of about 21 mohm at 5 uF; a ceramic reads 3 to 10 mohm; the text of p1 and Figure 3 ask for a 10 uF ceramic. U23 (1V8) and U25 (3V3D) have 68 and 73 uF on the net, beyond the 22 uF edge of the plot (not a stated maximum). Needs the ST model (st-ld39200-model) or a bench load step.
- step 3, headroom: U22 (5V6 to 5.0 V) +18 mV and U24 (3V8 to 3.33 V) +168 mV at the real load, -112 and -76 mV with the sheet's 250 mV dropout at the rated 2 A; U25 +228 / +45 mV; set-point maximum of U24 3.49 V and U22 5.24 V (reference +-2 % and divider +-1 %). The sheets specify the accuracy band for VIN >= VOUT + 1 V: not met for U20, U39, U22, U24, U25.
- step 3, dissipation (bound from sheet RthJA, ambient 70 C, no board heating): U20 Tj 110 C (TA max 85 C, no margin at the 85 C goal), U22 111 C (1.0 W, PA current at the 22 dBm floor), U23 96 C; step 4 gives the board path.
- step 4 (thermal.py) for P9 and step 7: board dissipation 6.5 W typical, 11.4 W worst (12 V input 6.75 / 11.65 W less 275 mW RF at the SMA, PA at its 22 dBm floor current). Still air (h 10 W/m^2 K, no enclosure; h 7 to 15 spread) the board's own average rise is 65 C typical and 115 C worst (65 to 164 C over h 15 to 7), so at 70 C ambient every hot part is over its junction limit even at the typical power (only U17 and U18 pass, +8 and +6 K, typical case with all GND fills).
- step 4, worst case at 70 C, h 10 (Tj, margin to limit): U14 PA 320 C (-150, limit 170 C), U30 FPGA 214 C (-114, limit 100 C industrial; 85 C if the commercial grade of the schematic value is fitted), U22 222 C (-96), U39 208 C (-83), U20 217 C (-92), U8 198 C (-73), U23 211 C, U24 195 C, U25 212 C, U21 199 C, bucks 206 to 223 C (limit 150 C). Figures above about 150 C are not predictions (h rises with temperature); the verdict holds.
- step 4, the cooling the requirement implies (worst, 70 C): film coefficient that meets each limit: U24 25, U21 27, U8 27, U18 25, U19 27, U25 35, U23 35, U39 33, U20 42, U22 47 W/m^2 K (forced air; free convection plus radiation is 2 to 25, Incropera Table 1.1; the board average rise alone needs h about 50 for 11.4 W to stay near 25 K); U14 PA needs h about 450 (a heat sink or a conduction path off the board, not air), the FPGA at 100 C is not reachable by any h (its own package and spreading path is 28 K at 1.7 W with 30 K of room). The still-air ambient at which each part meets its limit is below 0 C for most.
- step 4, PA: the PA reaches 170 C at 70 C ambient with only 127 mA of supply current in still air (floor 650 mA, 29 C per 100 mA), so the PA needs a thermal path other than the board's copper whatever its current at 24.4 dBm; the QPA9501 current at the required power is not on file (lower bound used).
- step 6 (input12v.py) for P4 and step 7: the register's "25 V ceramics act as about 2 uF each at 12 V" is confirmed (1.88 uF typ, 1.2 uF at 12.6 V with K tolerance and X5R class). Each buck has one 10 uF (C60, C61, C62, 3.5 mm away) against the LMR51420's 4.7 uF recommendation (p19): 1.9 uF typ, 1.2 uF worst, so 4 of the part per buck would reach it; U21 has only C89 (1 uF 50 V, no curve) against the TPS7A49's 2.2 uF CIN minimum (p5), short even at nominal. Rail total 51 uF nominal, 10 uF typ, 6 uF worst against 16.3 uF recommended in all. 25 V rating is 0.2 V short of TI's "twice the maximum input" (25.2 V).
- step 6, buck input ripple estimate (charge balance, ESR left out): U18 144 mV typ / 217 mV worst, U19 134 / 207 mV, U17 20 / 30 mV p-p.
- step 6, hot plug: constant-C bound 2 Vin = 25.2 V already exceeds the 25 V capacitors; with the DC-bias charge the R = 0 bound is 49 V (jack node) and 46 V (whole input), above the 38 V absolute maximum of the LMR51420; the RLC estimate (cable L 0.5 to 2 uH, R 0.03 to 0.4 ohm, assumed, not on file) is 13 to 48 V, central (1 uH, 0.1 ohm) 42 V at the jack node and 32 V lumped; 0.45 ohm of series resistance is needed to hold the jack node at 24 V. Peaks above 25 V use the curve held flat at its 25 V value: good to tens of percent. Candidate finding for step 7 (new, B): hot-plug overshoot likely above the 25 V rating of C60 to C64, C70, C71 and the 24 V of the jack; option: electrolytic damper (Cd about 6 uF, Rd 0.5 ohm for 1 uH: peak 18 to 20 V in the model), TVS (Vc <= 24 V, Ipp >= 25 A), or 35 V or higher ceramics.
- step 6, faults: the lowest over-voltage limit is the jack's 24 V rating, then the 25 V capacitors, then the TPS7A49 36 V and LMR51420 38 V absolute maxima. Reversed adapter: U17 to U19 and U21 are 12.3 V outside the -0.3 V minimum (p4, p5), D3 is 7.6 V past its 5 V VR with R25 at 159 mW against 62.5 mW; current is set by the adapter (first-order bound 170 A through the jack contact and FB11, whose rating is 4 A); no sheet gives a survivable reverse current, so P4's "destroys" is likely but not shown. P4 stays C or becomes B (outside absolute maximum for a plausible user error): the user's call at the register.
- step 6, options (sizing only, parts are the user's): series Schottky drop at most 517 mV (the U21 worst-case headroom) at 1.02 A; P-FET Rds(on) at most 49 mohm for 50 mV; TVS VRWM >= 12.6 V, Vc <= 24 V (Vc/VRWM <= 1.90) at >= 25 A, with a fuse for reverse; fuse hold > 1.02 A, opening before FB11's 4 A.
- step 4 observations for step 5 and the register: U30 netlist value says XC7A100T-1FTG256C (commercial 0 to 85 C Tj) but the MPN is XC7A100T-1FTG256I (industrial, 100 C): which is fitted decides the limit and the 0 C cold end. The QPA9501 VCC range is 3.15 to 5.5 V (p2); U22 outputs 5.0 V typical and 5.24 V at its high corner, inside it. LTC2292 and LD39200 sheets do not name the board of theta JA (taken as JEDEC four-layer).
- step 2 rerun 2026-12-08: bucks.py was already committed (78fd3c1) and is unchanged; bucks.py --check passes and the 12 buck tests of tests/test_power.py pass; no tracked file changed.
Verify: Verify passed: ./run uv run pytest tests/test_power.py tests/test_temperature_audit.py -q && ./run tools/build_report.py analysis/31_power --check
Independent review: no gaps (independent review, every Acceptance item met). Outside work on the branch, not ana-01: the user's plan and deck-standard commits 2b4f8eb, 2f20a30, 2edc45d; eb7b201 commits regenerated outputs from the spec-01 targets (16_adc_2rx/sim/adc_input.json, 22_runbooks/deck.yaml) so finish can run
