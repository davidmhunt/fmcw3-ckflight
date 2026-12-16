# Evaluations

Generated from `spec/evaluations.yaml` and each domain's `coverage.yaml` by `tools/evaluations.py --write` (and by
`tools/analyze.py` after a run); do not edit. The register is the only place an evaluation is planned; the status
is worked out from the results: `planned` (no row answers it yet), `done` (answered, no answering row flagged),
`flagged` (an answering row is flagged: a margin under 10 % or 3 dB, out of range, no runnable model, or not
evaluated beside other rows), `not evaluated` (answered only by `not evaluated` rows, each with its reason and finding).

## Summary

| Domain | Directive | Evaluations | Planned | Done | Flagged | Not evaluated |
|---|---|---|---|---|---|---|
| `power` | brd-01 | 10 | 0 | 0 | 10 | 0 |
| `layout` | brd-07 | 9 | 9 | 0 | 0 | 0 |
| `thermal` | brd-02 | 3 | 3 | 0 | 0 | 0 |
| `clocks` | brd-08 | 9 | 9 | 0 | 0 | 0 |
| `digital_io` | brd-09 | 7 | 7 | 0 | 0 | 0 |
| `rf_chain` | brd-04 | 12 | 12 | 0 | 0 | 0 |
| `if_adc` | brd-05 | 9 | 9 | 0 | 0 | 0 |
| `supply_noise` | brd-06 | 8 | 8 | 0 | 0 | 0 |
| `sequencing` | brd-03 | 7 | 7 | 0 | 0 | 0 |
| `spurs` | brd-10 | 3 | 3 | 0 | 0 | 0 |
| `bringup` | brd-12 | 4 | 4 | 0 | 0 | 0 |
| `system` | brd-11 | 5 | 5 | 0 | 0 | 0 |
| All | | 86 | 76 | 0 | 10 | 0 |

## power (brd-01)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| PWR-01 | Rail voltage at every supply pin, regulator headroom | brd-01 | P10, P14, P15, P16, P17, R20, I13 | flagged |
| PWR-02 | Load current per rail and the 12 V total, with the PA, J2, SD and USB | brd-01 | P12, P13 | flagged |
| PWR-03 | Bucks U17-U19: on-time, fold-back, ripple, inductor peak against saturation | brd-01 | P1, P2† | flagged |
| PWR-04 | Buck loop phase margin and start-up peak | brd-01 | P18† | flagged |
| PWR-05 | Regulator output capacitance and stability, U20-U25 and U39 | brd-01 | P6, P11, P36† | flagged |
| PWR-06 | Load-step response per rail, PA enable included | brd-01 | P19 | flagged |
| PWR-07 | 12 V input: steady range, hot plug, plug-in current, reverse polarity, capacitor ripple current | brd-01 | P4†, P20, P21, P22†, P31 | flagged |
| PWR-08 | Ratings on the rails: capacitor voltage, bead current, resistor and LED power | brd-01 | T5 | flagged |
| PWR-09 | Overload or short on each regulator output | brd-01 | P43 | flagged |
| PWR-10 | Dissipation per part, published for `thermal` | brd-01 | - | flagged |

## layout (brd-07)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| LAY-01 | Schematic against board file: parts with no valid geometry, reported as "no geometry yet" | brd-07 | - | planned |
| LAY-02 | RF line impedance, loss and length per segment on JLC06161H-3313, mask openings included; the board file's own stackup reported as a mismatch | brd-07 | R7† | planned |
| LAY-03 | SMA launches and RF vias | brd-07 | - | planned |
| LAY-04 | 12 V trace inductance from the bucks to U21 | brd-07 | - | planned |
| LAY-05 | ERC and DRC: a disposition per violation type; project rules against JLC limits | brd-07 | - | planned |
| LAY-06 | Decoupling per power pin: value and distance | brd-07 | - | planned |
| LAY-07 | Exposed-pad vias and land patterns | brd-07 | - | planned |
| LAY-08 | Buck switch nodes, distance to RF and IF, ground continuity under RF and IF | brd-07 | - | planned |
| LAY-09 | RX1/RX2 length match, TX-RX and RX-RX connector spacing | brd-07 | - | planned |

## thermal (brd-02)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| THM-01 | Board heat balance and local temperature per part, 0 to 70 C and the -40 to 85 C goal, and the cooling each limit needs | brd-02 | P9 | planned |
| THM-02 | Junction temperature of every heat-making part, FPGA at most 100 C | brd-02 | T2, T7 | planned |
| THM-03 | Temperature rating of every BOM line | brd-02 | T1, T3, T4 | planned |

## clocks (brd-08)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| CLK-01 | PLL loop stability as fitted, over the tuning-gain range, at the as-built 40 MHz PFD, with 20 MHz as a special case | brd-08 | R2†, N2† | planned |
| CLK-02 | PLL programming against the datasheet: PFD limit, cycle-slip bit, charge-pump code, ramp words | brd-08 | - | planned |
| CLK-03 | VCO tuning over 5.60 to 5.90 GHz; chirp linearity, settling and flyback against the repetition rate | brd-08 | N1 | planned |
| CLK-04 | Intrinsic phase noise at the VCO output | brd-08 | - | planned |
| CLK-05 | Clock tree Y2, U6, FPGA, ADC, REFIN as fitted: level and edge at each load | brd-08 | N4 | planned |
| CLK-06 | Clock jitter against ADC signal-to-noise at 2 and 3 MHz | brd-08 | - | planned |
| CLK-07 | PLL spur positions over the chirp | brd-08 | - | planned |
| CLK-08 | TCXO accuracy, drift and ageing as a range-scale error | brd-08 | - | planned |
| CLK-09 | USB crystal Y1: load capacitance, start-up margin, drive level and frequency tolerance at the FT2232H | brd-08 | - | planned |

## digital_io (brd-09)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| DIO-01 | Every FPGA pin: bank, VCCO, I/O standard, far-end part and its limit | brd-09 | - | planned |
| DIO-02 | ADC bus: levels, setup and hold, channel order | brd-09 | - | planned |
| DIO-03 | Overstress in steady state and during configuration | brd-09 | P30 | planned |
| DIO-04 | Boot: mode pins, flash, configuration signals, JTAG through the FT2232H | brd-09 | - | planned |
| DIO-05 | USB stream rate, SD card and the J2 header | brd-09 | - | planned |
| DIO-06 | ESD on USB, SD and J2; digital LEDs and buttons | brd-09 | P7 | planned |
| DIO-07 | FPGA decoupling count per rail | brd-09 | - | planned |

## rf_chain (brd-04)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| RFC-01 | VCO level, star splitter and the PLL arm | brd-04 | R5†, R10 | planned |
| RFC-02 | PA: drive, pin 9, first-stage feed, supply, enable, detector | brd-04 | R1, R21, R22 | planned |
| RFC-03 | TX power at the SMA over band and temperature | brd-04 | R16, R17, N7 | planned |
| RFC-04 | Coupler Z1, LO path and LO level at the mixer, with the TX load as a corner | brd-04 | R6, R18, R19, R23 | planned |
| RFC-05 | RX1 and RX2: match, gain and noise figure to the mixer output | brd-04 | R12, R13, R24 | planned |
| RFC-06 | Mixer bias, VSET, IF pull-ups and their resistor power | brd-04 | R8, R11, T6 | planned |
| RFC-07 | TX leakage, compression and the isolation the receiver needs | brd-04 | R4†, R15† | planned |
| RFC-08 | ESD and DC return at the antenna ports | brd-04 | R14 | planned |
| RFC-09 | Linearity, IIP3 and IIP2, with leakage and strong targets | brd-04 | - | planned |
| RFC-10 | Stability of the LNAs, gain blocks and PA | brd-04 | - | planned |
| RFC-11 | RX1-RX2 isolation through the shared mixer and LO | brd-04 | - | planned |
| RFC-12 | TX harmonic levels at the SMA, second and third | brd-04 | - | planned |

## if_adc (brd-05)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| IFA-01 | IF gain, corners and flatness, 20 kHz to 3 MHz | brd-05 | N3 | planned |
| IFA-02 | Board noise figure and noise floor, antenna port to the decimated output, clock jitter included | brd-05 | I3 | planned |
| IFA-03 | As-built decimator: alias rejection, rate and output width against the limits | brd-05 | I1, I14 | planned |
| IFA-04 | Leakage step at the ramp start, headroom, overdrive at the ADC pins | brd-05 | I7, I9†, I12 | planned |
| IFA-05 | U45 loop margin, common mode and settling into the ADC | brd-05 | I6 | planned |
| IFA-06 | ADC supply, references and straps | brd-05 | - | planned |
| IFA-07 | Thermal-noise range for the planning chirp | brd-05 | I10 | planned |
| IFA-08 | Harmonics of the leakage beat in U45 and the ADC, which look like targets | brd-05 | - | planned |
| IFA-09 | RX1-RX2 gain and phase match, and crosstalk in U45 and the ADC | brd-05 | I11 | planned |

## supply_noise (brd-06)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| SNS-01 | Buck ripple through each regulator to every sensitive pin | brd-06 | P34 | planned |
| SNS-02 | 12 V tones on the 10 V tune line as a VCO spur | brd-06 | P33 | planned |
| SNS-03 | Ripple as AM and FM on the VCO, PA, gain blocks, LNAs and mixer | brd-06 | P42 | planned |
| SNS-04 | PA keying step on 5V6, 5 V and in the IF band | brd-06 | P35 | planned |
| SNS-05 | Buck tone level at the converter | brd-06 | I8 | planned |
| SNS-06 | Clock supply ripple as jitter and reference spurs; digital load noise on 3V3D | brd-06 | P5 | planned |
| SNS-07 | Receive floor set by phase noise on the TX leakage | brd-06 | R3 | planned |
| SNS-08 | Regulator output noise at the VCO, tune line and gain blocks | brd-06 | - | planned |

## sequencing (brd-03)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| SEQ-01 | Power-up ramps, overshoot and order of the FPGA and ADC rails | brd-03 | P3, P23, N6 | planned |
| SEQ-02 | Supervisor release margins, U50 and U51 | brd-03 | P26 | planned |
| SEQ-03 | 12 V removal: rail order, reverse voltage on regulators, ADJ pins below ground | brd-03 | P25, P27, P39 | planned |
| SEQ-04 | Pins driven from another rail: PLL, ADC, PA, mixer, tune amplifier, op-amp | brd-03 | P24, P29, P32, P37, P38, P40, P41, N5 | planned |
| SEQ-05 | USB plugged in with 12 V off | brd-03 | P28 | planned |
| SEQ-06 | Short 12 V dip, and off-on into charged rails | brd-03 | - | planned |
| SEQ-07 | Table of safe powered states, for `bringup` | brd-03 | - | planned |

## spurs (brd-10)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| SPR-01 | Frequency plan: every clock, buck, PFD, USB and FPGA source against the IF and RF bands, aliasing included | brd-10 | - | planned |
| SPR-02 | Level of each in-band spur against the limit | brd-10 | - | planned |
| SPR-03 | TX harmonics against the cited emission text | brd-10 | R9 | planned |

## bringup (brd-12)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| BRU-01 | Probe access per rail, enable, clock, reset and configuration signal | brd-12 | - | planned |
| BRU-02 | The three rail-isolation options named in `PLAN.md`, stated side by side | brd-12 | - | planned |
| BRU-03 | Staged first power-up: order, expected voltages, supply current limits | brd-12 | - | planned |
| BRU-04 | RF access, and the bench measurements the findings already ask for | brd-12 | - | planned |

## system (brd-11)

| Id | Evaluation | Directive | Findings | Status |
|---|---|---|---|---|
| SYS-01 | Convergence sweep with no placeholders and with `archive/` absent, cross-domain consistency, re-audit of changed results | brd-11 | - | planned |
| SYS-02 | Requirement compliance and the board parameter sheet | brd-11 | - | planned |
| SYS-03 | Findings reconciled, one severity per consequence, Depth Backlog ranked | brd-11 | I5 | planned |
| SYS-04 | Every part and net is in at least one domain's coverage, or excluded with a reason | brd-11 | - | planned |
| SYS-05 | Firmware extracts against the firmware commit they came from | brd-11 | - | planned |

† A finding `PLAN.md` names as mandatory depth: it is screened in breadth, stays flagged and cannot be closed there.
