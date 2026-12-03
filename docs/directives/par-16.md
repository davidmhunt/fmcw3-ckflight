# par-16: 2-RX ADC change: the AD9238 in place of the LTC2292 in kicad/, as the user chose after par-15
Status: approved
Goal: parts
Node: any
Deliverable: code
Accept: user
Verify: ./run checks/run_checks.sh && ./run parts/bom.py --offline --check && ./run uv run pytest tests/test_par16_adc.py -q && ./run tools/build_report.py analysis/20_adc_2rx_apply --check
Hardware: none

## Goal
`kicad/` (2-RX) carries the AD9238BSTZ-65 (JLC C514277) as U8 in the option the user chose from
par-15 (A1: multiplexed output on today's bus; A2: both output ports on separate buses), with the
U39 option the user chose, so the user can run Update PCB once for par-12 and this change together.
It holds when every netlist difference from the par-12 state is a row of `parts/adc2rx_changes.csv`,
the new symbol and footprint match `adi-ad9238-datasheet` p.8-9 and p.45, ERC has no error type
above the baseline, and the BOM check passes with the AD9238's fields.

Amended 2026-12-02 (the user's decisions):
- AVDD stays 3.0 V on both boards (fewest differences between the boards), so the 1-RX fixes F3a
  (clock divider R15 68 ohm / R997 680 ohm) and F4e (BAT54C clamps to 3V0) apply as on the 1-RX
  unless step 4 shows a pin does not need them.
- U39 becomes the Richtek RT9013-30GB(Z00), LCSC C130823 (3.0 V, 500 mA, SOT-23-5, same pinout as
  the LP5907: 1 VIN, 2 GND, 3 EN, 4 NC, 5 VOUT; richtek-rt9013-datasheet p.2), on the existing pads
  and capacitors (1 uF in and out minimum, p.2-3).
- The user's A1/A2 and VCM-bias choices are recorded here, as a dated line below, when made
  (par-15's accept note does not carry them).
- 2026-12-02, the user: **A2 flexible** (both output ports on separate buses, par-15's flexible
  placement as the starting proposal). par-16 changes the schematic only; the re-layout around U8
  is a later interactive directive with the user. VCM bias: one 1.5 V divider per channel
  (/ADC_VCMA and /ADC_VCMB), as par-15 designed and checked.
- 2026-12-02, the user (after step 3's first run stopped for it): U17-U19 are LMR51420YFDDCR (1.1 MHz
  FPWM) on both boards, so step 3 uses 1.1 MHz (0.95 to 1.25 MHz) and its harmonics, not 500 kHz.
  U39 stays RT9013-30GB(Z00). The AD9238 gives only a DC full-scale PSRR, so the broadband-noise
  criterion is recorded as unresolved from the datasheet (no ADC rejection: RT9013 12.9 dB below the
  ADC noise against 20 dB; LP5907 passes but is thermally marginal per step 2), not as a stop. Steps
  9 and 10 carry a lay-03 bring-up measurement: the AVDD tone at the buck frequency and the ADC noise
  floor with the input terminated, against the LP5907 case; ADI can be asked for the AVDD PSRR.

## Steps
1. Preconditions. Stop with `blocked` if par-15 is not done, if par-17 is neither done nor
   awaiting review (its schematic changes are committed either way), or if neither par-15's
   accept note nor a dated amendment line in this Goal records the user's choices: A1 or A2 (and
   which A2 variant and placement), and the VCM bias (one divider or two). Run
   `./run --native tools/kicad_ipc.py status`; if it does not print `closed`, stop and ask the user
   to close KiCad.
2. [heavy] U39 and U8 thermal check with the board's copper. Heavy because: a junction-temperature
   estimate on a 6-layer board needs a named method beyond the datasheet theta-JA.
   - Dissipation from par-15 (`analysis/16_adc_2rx/sim/power.json`, typical and bound) for U39
     ((3V8 - 3.0 V) x I + 3V8 x IQ) and U8.
   - Junction temperature at 25 C and 85 C ambient with the datasheet theta-JA (RT9013 SOT-23-5
     250 C/W on a JEDEC low-K board, p.3; AD9238 LQFP, p.7) and with an estimate for the 2-RX
     copper (6 layers, GND planes; method and source named, e.g. a vendor app note or the JEDEC
     high-K figure), against 125 C (RT9013 recommended TJ, p.3) and 150 C (AD9238).
   - Hand-off: the copper area and number of thermal vias U39 needs to stay under 125 C with
     margin at 85 C ambient; U8 placement notes (no exposed pad: heat leaves through the leads and
     planes).
3. [heavy] Power-supply rejection check, datasheet values only, nothing assumed. Heavy because:
   supply noise and spurs referred to the ADC input against its noise and SFDR.
   - The AD9238 power-supply rejection figure(s) from adi-ad9238-datasheet (Table 1 or the typical
     curves; quote page and conditions). If the datasheet gives none, say so and stop with
     `blocked`. Reuse par-15's PSRR table where it already quotes them, and check its pages.
   - RT9013 output noise (30 uVrms, p.3) and PSRR (-50 dB at 10 kHz, 100 mA, p.4), and the 3V8
     ripple at U39's input from the existing analyses (buck frequency and amplitude from
     analysis/12_rail_loads or the buck datasheet).
   - The supply-induced noise and any spur at the ADC, input-referred, against the AD9238 noise
     and SFDR; criterion: broadband supply noise at least 20 dB below the ADC noise, and any spur
     below the ADC SFDR. Compare with the LP5907 case.
4. [heavy] Power-up and power-down check for the AD9238 on the 2-RX with the RT9013 at 3.0 V, by
   the rx1-05 method (analysis/15_rx1_powerup models). Heavy because: a transient simulation of
   every driven ADC input against its absolute maximum while AVDD rises and falls. Every AD9238
   input driven by the FPGA, the clock or the U45 stage against -0.3 V / AVDD + 0.3 V (p.7); the
   clamp currents with F4e; whether F3a is needed at AVDD 3.0 V; which pins are simpler to strap
   (OEB_A/B, PDWN_A/B) per par-15's pin map and the user's choice.
5. `parts/adc2rx_changes.csv` (columns as `parts/par03_changes.csv`): one row per ref and net change,
   from par-15's pin map and the user's choices:
   - U8: a project symbol for the AD9238 (64 pins, names and numbers per p.9 Table 6) and the
     footprint `Package_QFP:LQFP-64_7x7mm_P0.4mm` checked against p.45 (ST-64-1). Keep U8's symbol
     UUID so Update PCB replaces the footprint in place. Fields: MPN AD9238BSTZ-65, Manufacturer,
     LCSC C514277, DigiKey 505-AD9238BSTZ-65-ND, Assembly, Datasheet.
   - Straps: DFS to the level that gives twos complement (adc.vhd expects twos complement), DCS
     per par-15, SHARED_REF low, SENSE for the 2 V span (internal 1.0 V), MUX_SELECT on the clock
     net (A1) or high (A2), DNC pins 23, 24, 42, 43 unconnected with no-connect flags.
   - Clocks: CLK_A and CLK_B on /ADC_CLK (the existing R21/R15 network stays; par-15 says whether
     the 1-RX F3a divider applies to this AVDD).
   - Outputs: series resistors at the ADC on every used output (value from par-15, 22 or 33 ohm,
     arrays or 0402 per par-15), port B on today's FPGA nets (/fpga/D0-D11, OTR_B to /fpga/OFB),
     port A on the new FPGA balls of par-15's pin map (A2) or on today's nets in mux mode (A1);
     OEB and PDWN on today's control nets or merged as par-15 and the user chose. New net names
     /fpga/DB0-DB11 for the second bus (A2).
   - Removed: the LTC2292-only parts (MODE and SENSE straps, VCMA/VCMB caps) that par-15 listed;
     their references are recorded as removed.
   - Reference: REFT_A/B, REFB_A/B, VREF decoupling per p.19-20 (0.1 uF to ground on each, 0.1 uF
     plus 10 uF across REFT-REFB, 10 uF plus 0.1 uF on VREF); AVDD and DRVDD decoupling per p.9.
   - VCM bias for U45: the divider par-15 designed on /ADC_VCMA and /ADC_VCMB from /fpga/adc/3V0.
   - U39: RT9013-30GB(Z00), LCSC C130823, on the existing SOT-23-5 footprint and capacitors.
   - F3a and F4e on the 2-RX as on the 1-RX, unless step 4 shows a pin does not need them.
   Every new part JLC-stocked for 3 boards (Basic first), 0402 where one exists.
6. Apply step 5 to the `kicad/` sheets (`adc`, `fpga`, `power` as needed) by text-level edit with
   KiCad closed, as par-12 did; only the rows of `parts/adc2rx_changes.csv`. Run `status` right
   before each write.
7. Checks: `./run checks/run_checks.sh` (ERC and DRC at baseline; a new warning type is named and
   explained in the Log); the netlist against the par-12 state equals the csv rows
   (`tests/test_par16_adc.py`, which also checks the U8 pin numbers and names against p.9 and that
   every new part has MPN and LCSC fields); `./run parts/bom.py --offline --check`.
8. Records: `docs/board-changes.md` rows for U8, U39 (RT9013-30GB(Z00), C130823), the F3a/F4e
   parts on the 2-RX, the straps, the series resistors, the VCM divider and the removed parts,
   status `applied` with the step commit and par-15 as evidence; the thermal (step 2) and PSRR
   (step 3) results in the Log; `docs/firmware-adc-change.md`: the U30 pin map for the chosen option (old and
   new pin per signal), the capture change for `adc.vhd` (A1: phase and format check; A2: both
   buses on one edge), and the pin-constraint lines, for the firmware owner.
9. Hand-off for the user's Update PCB (2-RX), in `runs/par-16/notes.md` and the Log: which
   footprints change (U8), the parts added, the parts removed, the U39 copper and thermal-via note
   from step 2, and par-15's placement and routing proposal to start from. Update PCB, placement and routing are the user's.
10. Report and deck `analysis/20_adc_2rx_apply` (goal rule "Reports"): the AD9238 A2 change as
   applied (sheet images of `adc`, `fpga`, `power`; the changes table from
   `parts/adc2rx_changes.csv`; the U30 pin map), the thermal (step 2), supply-rejection (step 3) and
   power-up (step 4) results with sources, the ERC/BOM checks, the firmware summary, and the
   hand-off for par-18. (Added 2026-12-02 at the user's request.)

## Review
- Open `kicad/` sheet `adc`: U8 (AD9238), its straps, clocks, series resistors, reference and supply
  decoupling, the VCM bias divider; sheet `fpga`: the new or changed nets to U30 against
  `docs/firmware-adc-change.md`; sheet `power` if U39 changed.
- Open the U8 footprint and compare it with the ST-64-1 drawing (p.45).
- Read `parts/adc2rx_changes.csv` and the ERC result in the Log.
- Read the U39 thermal result (step 2), the PSRR result (step 3) and the power-up check (step 4)
  in the Log.

## Out of scope
- Placement, routing and Update PCB (the user).
- The firmware change itself (`docs/firmware-adc-change.md` describes it for the firmware repo).
- `kicad-1rx/` (the 1-RX keeps the AD9237).
- Any change par-15 did not propose or the user did not choose.

## Rules
- Write `kicad/` files only right after `./run --native tools/kicad_ipc.py status` prints `closed`.
- Only the changes in `parts/adc2rx_changes.csv`; no other symbol, value, footprint, wire or
  position change.

## Allowed commands
- `./run *`

## Log
