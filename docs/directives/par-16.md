# par-16: 2-RX ADC change: the AD9238 in place of the LTC2292 in kicad/, as the user chose after par-15
Status: approved
Goal: parts
Node: any
Deliverable: code
Accept: user
Verify: ./run checks/run_checks.sh && ./run parts/bom.py --offline --check && ./run uv run pytest tests/test_par16_adc.py -q
Hardware: none

## Goal
`kicad/` (2-RX) carries the AD9238BSTZ-65 (JLC C514277) as U8 in the option the user chose from
par-15 (A1: multiplexed output on today's bus; A2: both output ports on separate buses), with the
U39 option the user chose, so the user can run Update PCB once for par-12 and this change together.
It holds when every netlist difference from the par-12 state is a row of `parts/adc2rx_changes.csv`,
the new symbol and footprint match `adi-ad9238-datasheet` p.8-9 and p.45, ERC has no error type
above the baseline, and the BOM check passes with the AD9238's fields.

## Steps
1. Preconditions. Stop with `blocked` if par-15 is not accepted, or if its accept note does not
   record the user's choices: A1 or A2, the U39 option, and the VCM bias (one divider or two). Run
   `./run --native tools/kicad_ipc.py status`; if it does not print `closed`, stop and ask the user
   to close KiCad.
2. `parts/adc2rx_changes.csv` (columns as `parts/par03_changes.csv`): one row per ref and net change,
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
   - U39: the part the user chose (unchanged, or the new LDO with its footprint and caps).
   Every new part JLC-stocked for 3 boards (Basic first), 0402 where one exists.
3. Apply step 2 to the `kicad/` sheets (`adc`, `fpga`, `power` as needed) by text-level edit with
   KiCad closed, as par-12 did; only the rows of `parts/adc2rx_changes.csv`. Run `status` right
   before each write.
4. Checks: `./run checks/run_checks.sh` (ERC and DRC at baseline; a new warning type is named and
   explained in the Log); the netlist against the par-12 state equals the csv rows
   (`tests/test_par16_adc.py`, which also checks the U8 pin numbers and names against p.9 and that
   every new part has MPN and LCSC fields); `./run parts/bom.py --offline --check`.
5. Records: `docs/board-changes.md` rows for U8, U39 (if changed), the straps, the series
   resistors, the VCM divider and the removed parts, status `applied` with the step commit and
   par-15 as evidence; `docs/firmware-adc-change.md`: the U30 pin map for the chosen option (old and
   new pin per signal), the capture change for `adc.vhd` (A1: phase and format check; A2: both
   buses on one edge), and the pin-constraint lines, for the firmware owner.
6. Hand-off for the user's Update PCB (2-RX), in `runs/par-16/notes.md` and the Log: which
   footprints change (U8 and U39 if changed), the parts added, the parts removed, and par-15's
   placement and routing proposal to start from. Update PCB, placement and routing are the user's.

## Review
- Open `kicad/` sheet `adc`: U8 (AD9238), its straps, clocks, series resistors, reference and supply
  decoupling, the VCM bias divider; sheet `fpga`: the new or changed nets to U30 against
  `docs/firmware-adc-change.md`; sheet `power` if U39 changed.
- Open the U8 footprint and compare it with the ST-64-1 drawing (p.45).
- Read `parts/adc2rx_changes.csv` and the ERC result in the Log.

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
