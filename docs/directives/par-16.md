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
- 2026-12-02, the user (after step 4 stopped for it): OEB_A, OEB_B, PDWN_A and PDWN_B stay driven by
  the FPGA as par-15's A2 pin map has them (U30 balls B2, P1, B1, N2), for future flexibility, each
  with its BAT54C clamp: F4e is 5 BAT54C (VIN x 4, CLK, and the four control pins), and F3a is
  needed as well. The firmware drives all four LOW at start-up (outputs enabled, both channels on).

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

### 2026-12-02
Commits:
- 457f1a0 par-16 step 2: U39 (RT9013-30) and U8 (AD9238 LQFP) thermal check with the 2-RX copper
- 4dcc0b9 par-16 step 3: AD9238 supply-rejection check, RT9013-30 vs LP5907-3.0 (noise and 3V8 ripple spur at AVDD)
- bae7586 par-16 step 3: redo the supply-rejection check at the fitted 1.1 MHz buck, record the user's U39 decision
- fe18948 par-16 step 4: AD9238 power-up and 12 V removal on the 2-RX with U39 RT9013-30 at AVDD 3.0 V
Notes:
- Step 1 preconditions (2026-12-02): par-15 Status done; par-17 Status awaiting review (schematic changes committed); user choices recorded in par-16 Goal dated line: A2 flexible, VCM one 1.5 V divider per channel (/ADC_VCMA, /ADC_VCMB).
- tools/kicad_ipc.py status printed closed; file-level edits to kicad/ allowed (re-run status before each write).
- Step 2 thermal (analysis/20_adc_2rx_apply/thermal.py, sim/thermal.json; geometry read from kicad/fmcw3.kicad_pcb with pcbnew into sim/thermal_geom.json):
- U39 RT9013-30 PD = (VIN - VOUT) x IOUT + VIN x IQ (richtek-rt9013-datasheet p.8): 0.158 W typ (3.809 V, 3.0 V, 194.7 mA, 25 uA) and 0.205 W bound (VOUT 2.94 V at -2 % p.3, 235.7 mA, 50 uA); currents from analysis/16_adc_2rx/sim/power.json.
- U39 method A, datasheet 250 C/W (JEDEC 51-3 single-layer board, p.3 Note 2): 64.4 / 124.4 C typ and 76.2 / 136.2 C bound at 25 / 85 C ambient; the bound fails 125 C at 85 C on that board.
- U39 method B, JEDEC high-K stand-ins (no RT9013 figure): TLV755P DBV 231.1 C/W gives 132.4 C bound at 85 C; LP5907 DBV 193.4 C/W gives 124.6 C.
- U39 method C, 2-RX copper (TI SPRA953 network: thetaJB 64.4 C/W stand-in from ti-tlv755p-datasheet p.5, plus the lead copper and vias read from the board, plus plate-fin spreading in the GND planes, Incropera sec. 3.6, h 10 W/m^2 K still air): today's U39 copper gives 128.4 C/W (GND lead only, L2+L5 planes) = 51.3 / 111.3 C at 25 / 85 C bound; 107.2 C/W = 107.0 C with every GND fill counted; h 7 to 15 moves it 110.5 to 112.3 C. U8 at today's 8.4 mm adds 7.1 C locally at the bound (118.4 C), 2.7 C with all fills.
- Cross-check: the model's board part (lead copper + planes) is 64 C/W against 33 C/W on TI's TLV755 EVM (100.8 thetaJA - 67.8 psiJB, p.5): the model is the conservative side.
- U39 method D, board budget (psiJB 67.8 C/W, TLV755 EVM): Tj <= 125 C while the board next to U39 stays below 111.1 C (bound), 101.1 C with a 10 C margin.
- U8 AD9238 LQFP PD 0.613 W typ / 0.845 W bound (power.json; the bound counts DRVDD twice). Datasheet 54 C/W (JESD51-7 4-layer, p.7): 58.1 / 118.1 C typ, 70.6 / 130.6 C bound. 2-RX copper (54 C/W corrected by the plate-fin difference, 2-RX board vs the JESD51-7 board): 54.9 to 64.5 C/W, 131.4 to 139.4 C bound at 85 C, plus 0.7 to 1.7 C from U39; limit 150 C, at least 8.9 C of margin.
- Flag for the user (board level, not U39): the 2-RX board takes 8.1 W typ / 13.6 W bound from 12 V (power.json p12_W) on 4952 mm^2; in still air with h 10 to 20 W/m^2 K the whole board rises 41 to 82 C typ above the air. The 85 C "ambient" above is the air next to the board at the board's own temperature; with 85 C air and no airflow this crude whole-board estimate puts U39, U8 and the FPGA over their limits (not simulated further here). The operating ambient and cooling (airflow, enclosure) are an open decision.
- Hand-off for par-18 (U39 copper, GND lead only, conservative plate, 85 C ambient, bound; target 115 C = 125 C less 10 C margin): at least 2 GND vias (0.25 mm drill to L2 GND) at the pin-2 pad edge give 109.8 C; a 25 mm^2 F.Cu GND pour at pin 2 adds little (108.8 C with 2 vias); beyond 2 vias the package thetaJB and the planes dominate (6 vias: 108.0 C). Today's pin 2 has one GND via 0.78 mm away (0.25 mm of 0.5 mm track), two more at 2.3 and 2.9 mm, and 9.4 mm^2 of F.Cu GND: 111.3 C.
- Hand-off placement: keep U39's centre at least 11 mm from U8's centre (today 8.4 mm) so U8 adds no more than 5 C at U39; keep the /3V8 L3 pour (384 mm^2) and the 3V0 L3 pour under pins 1, 3 and 5 with their vias: they halve the lead resistance (20.9 to 6.6 C/W, all leads).
- Step 3 supply rejection (analysis/20_adc_2rx_apply/psrr.py, sim/psrr.json; tests/test_par16_psrr.py), corrected 2026-12-02 to the fitted 1.1 MHz buck (the first run, commit 4dcc0b9, wrongly treated the suffix as open and led with 500 kHz). The AD9238 datasheet's only supply-rejection figure is Table 1 p.4 "PSRR +-0.01 % FSR" (test level V, typical, Full temperature), defined on p.15 as the maximum change in full scale between the supply at its minimum and maximum limits (AVDD 2.7 to 3.6 V): a DC gain sensitivity (1.1e-4 per V). The datasheet has no AC or frequency PSRR, no PSRR curve (Figs. 5-28, p.10-13) and no additive (offset or noise) rejection. par-15 quoted no AD9238 PSRR ("no supply-rejection model of the ADC is on file", analysis/16_adc_2rx writeup sec. 2), so there was nothing to reuse.
- Step 3 references: ADC noise 0.27 LSB rms at 2 V span (p.4, 25 C) = 131.8 uVrms, so the 20 dB criterion is 13.2 uVrms; SFDR 86.0 dBc at 2.4 MHz, AIN -0.5 dBFS (p.5), so a spur must be below -86.5 dBFS = 47.3 uV peak (full scale 1 V peak).
- Step 3 LDO values, pages checked: RT9013 noise 30 uVrms at VOUT 1.5 V, COUT 1 uF, IOUT 0, bandwidth not stated (p.3); PSRR -50 dB at 10 kHz, 100 mA (p.4). LP5907 6.5 uVrms 10 Hz to 100 kHz, 250 mA, PSRR 90/82/65/60 dB at 100 Hz/1k/10k/100k, 20 mA (p.5): par-15's table pages and values match. One correction to par-15's RT9013 row: its "38 dB at 100 kHz" is the 300 mA curve; the 100 mA curve it names reads 36 dB at 100 kHz (p.7 graph, pixel reading).
- Step 3 buck (corrected): U17-U19 are LMR51420YFDDCR on both schematics (kicad/power.kicad_sch, kicad-1rx/power.kicad_sch, docs/par-03-choices.md lmr A), the 1.1 MHz FPWM trim: fSW 0.95 / 1.1 / 1.25 MHz min / typ / max (ti-lmr51420-datasheet p.5). All three are evaluated; no 500 kHz part is fitted and the 500 kHz case is dropped from psrr.json.
- Step 3 graph readings (re-read by pixel colour at 600 dpi, reading error about +-1.5 dB): RT9013 p.7 (VIN 2.5 to 2.6 V, RT9013-15, ends at 1 MHz): 300 mA -9.8 dB at 0.95 MHz, -9.5 dB at 1 MHz and still rising at the edge; 100 mA -21.6 dB at 0.95 MHz, resonance peak -2.9 dB at 614 kHz (the first run read -5.3); 10 mA peak -19.5 dB at 244 kHz. The peak moves up with load, so at U39's 195 to 236 mA it can sit on the 0.95 to 1.25 MHz buck band; nothing is given above 1 MHz. LP5907 Fig. 5-20 p.10 (least over all drawn curves): 0.95 MHz -37.0, 1.1 MHz -35.6, 1.25 MHz -34.1, 2.2 MHz -24.9, 3.3 MHz -7.8 (resonance near 3 MHz), 4.4 MHz -11.7 dB.
- Step 3 3V8 ripple at U39's input (eq. 10 and 13, p.18; L 26.4 uH, 8 x 10 uF = 80 uF nominal, D 0.317): fsw 0.95 / 1.1 / 1.25 MHz: dIL 0.104 / 0.090 / 0.079 A pp (1.1 MHz equals analysis/12_rail_loads/sim/loads.json), dV 0.171 / 0.127 / 0.099 mV pp, fundamental at most 109 / 81 / 63 uV peak (waveform bound 4/pi x dV/2; eq. 13's own triangle-into-C spectrum gives 85 / 64 / 49 uV). Harmonics at 1.1 MHz (ideal C): H2 2.2 MHz 8.6 uV, H3 3.3 MHz 0.4 uV, H4 4.4 MHz 0.9 uV. At 25 % of nominal C (DC-bias derating not on file) the ripple is 4x. ESR not on file: with no LDO rejection the 2.2 MHz harmonic reaches the SFDR limit at an effective bank ESR of 4.9 mohm (H3 68, H4 24 mohm).
- Step 3 where the tones land: the supply tone is additive at the ADC, so the analog IF filter does not act on it; after the firmware's decimation by 20 (2 MSPS, 1 MHz band, 21-tap FIR, rejection not evaluated, 0 dB credited) 1.1 MHz folds to 0.9 MHz, 1.25 MHz to 0.75 MHz, 0.95 MHz is in band directly, 2.2 MHz folds to 0.2 MHz, 3.3 MHz to 0.7 MHz, 4.4 MHz to 0.4 MHz: every case lands in the IF band unless the FIR stops it.
- Step 3 spur results, no ADC rejection credited (limit -86.5 dBFS): RT9013 with the 300 mA curve (-9.8 / -9.5 dB): -89.1 / -91.3 / -93.6 dBFS at fsw min / typ / max, passes (at 25 % C -77.0 / -79.3 / -81.5, fails); with the drawn resonance peak (-2.9 dB): -82.2 / -84.7 / -87.0 dBFS, fails at min and typ; with no LDO rejection (above 1 MHz nothing is given): -79.3 / -81.8 / -84.1, fails. RT9013 harmonics with 0 dB LDO rejection: H2 -101.3, H3 -127.5, H4 -121.0 dBFS, pass (ideal C). LP5907: fundamental -116.3 / -117.4 / -118.2 dBFS, harmonics -126 dBFS or lower: passes everywhere with 29 dB or more to spare. So the RT9013 spur passes on the datasheet curve nearest its load, but not if its resonance falls on the buck frequency; the bring-up measurement settles it.
- Step 3 noise (unchanged by the correction): RT9013 30 uVrms is 12.9 dB below the ADC noise (131.8 uVrms) with no ADC rejection, against the 20 dB criterion: it needs 7.1 dB of AD9238 supply rejection, which the datasheet does not give. LP5907 6.5 uVrms is 26.1 dB below: passes, but thermally marginal (step 2; 94 % of its 250 mA rating at the bound, par-15). Gain path (the only datasheet figure, k 1.1e-4 per V, DC only): sidebands near -170 dBc, negligible, but it does not cover the additive path.
- Step 3 note for the reviewer: the directive's criterion compares with the ADC's full-band noise (20 MHz at 40 MSPS). After the decimation by 20 the ADC noise in the 1 MHz band is 131.8 / sqrt(20) = 29.5 uVrms while an LDO's noise (specified to 100 kHz) stays in band, so in band both LDOs are closer to the ADC floor than the full-band comparison shows; this does not change the recorded verdicts.
- Step 3 decision (the user, 2026-12-02, after the first run stopped for it): keep U39 = RT9013-30GB(Z00). The broadband-noise criterion is UNRESOLVED from the datasheet (no AD9238 AC PSRR), recorded, not a stop; LP5907 passes but is thermally marginal per step 2. Directive Goal amendment line added.
- Step 3 hand-off for step 9 and the step 10 report (lay-03 bring-up measurement, text in sim/psrr.json bringup_measurement): with the ADC inputs terminated, measure (1) the AVDD tone at the buck frequency (about 1.1 MHz, 0.95 to 1.25 MHz) and its harmonics on /fpga/adc/3V0 at U8, and (2) the ADC output spectrum and noise floor, raw at 40 MSPS and after the decimation (1.1 MHz folds to 0.9 MHz); pass: no supply tone above -86.5 dBFS and a floor no higher than in the LP5907 case (the same measurement with an LP5907-3.0 on U39). ADI can be asked for the AD9238 AVDD PSRR (AC, additive) before bring-up.
- U8 placement notes: the LQFP has no exposed pad (adi-ad9238-datasheet p.8-9; only the LFCSP has one), so heat leaves through the 64 leads into F.Cu and down 0.11 mm of prepreg to L2 GND: keep L2 solid under and around U8 (the LTC2292 QFN exposed-pad vias go with the old footprint), give each AGND (1, 4, 13, 16) and DRGND (28, 40, 53) pin a short track and via to the GND planes, pour F.Cu GND inside the lead ring under the body stitched to L2, and keep U8 away from U39 and the bucks.
- Step 4 power-up and 12 V removal (analysis/20_adc_2rx_apply/powerup.py, sim/powerup.json; board facts read headless from kicad/ by powerup_board.py into sim/powerup_board.json; tests/test_par16_powerup.py). The rx1-05 method (powerup_sim.py BUCK, LD39200, TPS3808 subcircuits, the LT6231 model, the bat54c.py BAT54C fits, the 8 power corners) on the 2-RX power tree as kicad/ has it: U24 (3V3A) EN on /3V8, U23 EN on R308 10k to /3V8 with U50 RESET, U25 EN on R104 10k to /3V8 with the U23 PG and U51 RESET, U6 on 3V3D through FB1, PUDC_B tied low (R70 0 ohm). U39 is a behavioural RT9013-30 (no Richtek model on file): richtek-rt9013-datasheet p.3 (VOUT +/-2 %, ILIM 0.5/0.6/0.85 A, dropout 250/400 mV at 500 mA, VIN 2.2 V min), p.4 (EN 0.6 / 1.6 V), p.1 and p.5 (turn-on under 40 us, about 15 us in the plot), p.2 (PMOS pass device and a POR/EN output pull-down, resistance not given: none or 30 ohm, assumed). AD9238 pins per adi-ad9238-datasheet p.7 Table 5 (-0.3 V to AVDD + 0.3 V), p.4 (VIN 7 pF), p.6 (logic 2 pF, +/-10 uA input current = the pass mark), p.14 Figures 29 and 31 (clamp diodes at the pin; OEB and PDWN not drawn, same structure assumed). AVDD load 191.7 mA typ / 232.7 bound (analysis/16_adc_2rx/sim/power.json), 3V0 caps 11.4 uF with par-15's C222 10 uF (2.4 uF today as a sweep), 3V3D 82.67 uF with the DRVDD 10 uF, one 1k/1k VCM divider per channel.
- Step 4 driven pins (A2, par-15 pin map): VIN+_A 2, VIN-_A 3, VIN+_B 15, VIN-_B 14 (U45 through R97, R99, R100, R98 49.9 ohm, 3V3A); CLK_A 63 and CLK_B 18 (one net /ADC_CLK, U6 on 3V3D through R15); OEB_A 59, OEB_B 22, PDWN_A 60, PDWN_B 21 (U30 B2, P1, B1, N2, no series resistor; pulled up 90-330 uA to VCCO before configuration, amd-ds181-artix7-datasheet p.3). DFS, DCS, MUX_SELECT (A2 high) on AVDD and SENSE, SHARED_REF on AGND are tied to a rail and cannot leave the limit. AVDD to DRVDD stays under 3.0 V against the 3.9 V rating (p.7); VCCO - VCCAUX 1.498 V max against 2.625 V.
- Step 4 runs: 361 LTspice runs (main set 96: 8 corners x IF zero / full scale x U39 pull-down none / 30 ohm x fix sets none, chosen F3a+F4e, strap; 120 sweep runs, 14 variants x 2 corners x 2 U39 modes at IF zero; 85 steady-state CLK and 60 control-pin runs), 1367 of 1367 sanity checks pass (3V0 and 3V8 settle, 3V3D up before the removal, U23 EN released 20 ms after 1V0, no pin below AGND by 50 mV, no simulator warning); 3 runs stalled and were rerun. The IF level changes the pin over-voltage by at most 27 mV and the clamp current with a fix by under 0.0001 uA, so the sweeps run with the IF at zero.
- Step 4 result without any fix (the AD9238 on the 2-RX with R15 33 ohm and no diode): every driven pin fails, 0 of 32 main cases pass. VIN (all four) at power-up: up to 11.0 mA into the AD9238 clamps, 0.47 V over AVDD + 0.3 V, for up to 1.26 ms, because 3V3A (U24, EN on 3V8) starts 0.26 to 0.78 ms before 3V0 and U45 drives the pins to about 2.04 V while AVDD is lower; at removal VIN is fine (0.08 uA). CLK_A/B at removal: 5.7 mA, 0.43 V over, up to 1.6 ms (3V3D falls to 10 % 6.3 ms after removal, 3V0 2.3 to 2.6 ms). OEB/PDWN (pulled up) at removal: 74 uA, 0.29 V over, up to 3.9 ms.
- Step 4 F4e is needed on every driven pin (VIN x 4, CLK, and OEB/PDWN x 4 while they are FPGA-driven). With F3a + F4e (BAT54C anode on each of VIN+_A, VIN-_A, VIN+_B, VIN-_B, CLK, PDWN_A, PDWN_B, OEB_A, OEB_B, cathodes on 3V0) 32 of 32 main cases pass: at most 0.0028 uA into the AD9238 clamps; pins at most 0.024 V over AVDD + 0.3 V (VIN at power-up, the BAT54C drop) and CLK 0.003 V at removal; BAT54C peak 15.0 mA (VIN, power-up) and 10.3 mA (CLK, removal) against IF 200 mA. Every sweep passes (AD9238 clamp weak/strong, BAT54C weak/strong, AVDD bound, 3V0 2.4 uF, pull-up 90 uA, control pins driven high, RT9013 ILIM min / Ron typ, VPGMIN 2.0 / 2.8 V, Y2 late) except the weak BAT54C (Table 7 VF max) with the strong AD9238 clamp: 13.6 uA into VIN at power-up in the slow corner with the 30 ohm U39 pull-down (3 of 4 runs pass), the same two-assumption extreme as the 1-RX.
- Step 4 F3a is needed at AVDD 3.0 V. CLK steady state at 40 MSPS (both clock inputs on the net): R15 33 ohm alone 3.300 V nominal (on AVDD + 0.3 V), 0.126 V over at 3V3D +2 % / 3V0 -2 % (0.14 uA) and 0.302 V over at +/-5 % (124 uA). The BAT54C alone (R15 33, no R997) holds it inside with the typical diode (-0.046 V at +/-2 %) but not at the Table 7 VF maximum (+0.028 V at +/-2 %, +0.063 V at +/-5 %), and it conducts on every clock high (0.48 mA mean nominal, 2.5 mA at +/-5 %, 7 to 14 mA peaks). With F3a (68 ohm, 680 ohm) and the BAT54C: 2.922 V nominal, at least 0.26 V inside at +/-2 % and 0.089 V inside at +/-5 % over every BAT54C and clamp end; pulse width at least 10.9 ns against 6.2 ns (p.6 Table 4, -65), VIH/VIL met. At removal without F3a (diodes only) the AD9238 clamps stay at 0.004 uA, the CLK diode takes 17.7 mA (10.3 with F3a).
- Step 4 control pins held high in steady state (pulled up before configuration, or driven high by firmware): at 3V3D +2 % / 3V0 -2 % the pin is 0.125 V over AVDD + 0.3 V with no diode (0.14 uA typ clamp, 13.9 uA strong clamp when driven); with a BAT54C it is inside but takes up to 4.1 mA (+/-2 %) and 8.1 mA (+/-5 %) from a driven U30 output. Driven low (normal running) it is at 0 V.
- Step 4 straps: OEB_A, OEB_B, PDWN_A, PDWN_B are the pins simpler to strap. Tied to AGND (outputs always on, both channels always running) they are never outside the limit, need no diode (F4e drops from 9 anodes / 5 BAT54C to 5 anodes / 3 BAT54C: VIN x 4 and CLK), free U30 B2, P1, B1, N2, and remove the driven-high steady-state case; the strap set passes 32 of 32 main cases with the same pin results as the chosen set. Cost: no per-channel power-down from the FPGA (standby 2 mW against about 600 mW, p.4) and no output high-Z; the four firmware outputs and their pin constraints go. par-15's A2 pin map and the user's A2 choice keep them on U30, so strapping is the user's decision (step 5 depends on it). Not strappable: VIN (signal), CLK_A/B (clock).
- Step 4 assumptions to carry to the report: RT9013 behavioural (no vendor model; start level, start time and output pull-down are corners), AD9238 clamp Is/Rs (A1, swept), BAT54C fits of rx1-05, FPGA pin drive 40 ohm (driven-high case), constant-resistance loads, 12 V rise 1 ms and instant removal. An alternative for the VIN power-up case only, not proposed here (outside the directive): order U24 (3V3A) after 3V0 as the 1-RX does (rx1-seq).
Verify: not run
Independent review: not recorded
Blocked: step 4: Should OEB_A, OEB_B, PDWN_A and PDWN_B stay driven by the FPGA (par-15's A2 pin map: balls B2, P1, B1, N2), or be tied to AGND? Step 5's change list and the diode count depend on it. - **Driven by the FPGA:** needs 5 BAT54C (a diode on each of the four pins as well). When firmware drives a pin high, the diode takes up to 4 to 8 mA from the FPGA output at the supply ends. - **Tied to AGND:** needs 3 BAT54C (VIN x 4 and CLK only), frees four balls, and the pins can never exceed the limit. Both channels are always on with outputs enabled, so the firmware loses per-channel power-down (standby 2 mW against about 600 mW running) and output high-Z. My recommendation is to tie them to AGND, unless you want software power-down of a channel. F3a, and F4e on VIN x 4 and CLK, are needed either way.

### 2026-12-02
Unblocked: was blocked: step 4: Should OEB_A, OEB_B, PDWN_A and PDWN_B stay driven by the FPGA (par-15's A2 pin map: balls B2, P1, B1, N2), or be tied to AGND? Step 5's change list and the diode count depend on it. - **Driven by the FPGA:** needs 5 BAT54C (a diode on each of the four pins as well). When firmware drives a pin high, the diode takes up to 4 to 8 mA from the FPGA output at the supply ends. - **Tied to AGND:** needs 3 BAT54C (VIN x 4 and CLK only), frees four balls, and the pins can never exceed the limit. Both channels are always on with outputs enabled, so the firmware loses per-channel power-down (standby 2 mW against about 600 mW running) and output high-Z. My recommendation is to tie them to AGND, unless you want software power-down of a channel. F3a, and F4e on VIN x 4 and CLK, are needed either way.
