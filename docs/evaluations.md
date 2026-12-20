# Evaluations

Generated from `spec/evaluations.yaml`, each domain's `coverage.yaml` and `audit.yaml`, and `spec/findings.yaml` by
`tools/evaluations.py --write` (and by `tools/analyze.py` after a run); do not edit.

## How to read this

- One section per analysis domain, in the order of the goal's directives. A domain says what it covers, which directive
  owns it, the requirements it answers, the hand-overs it reads and what it publishes, where its report is, and its audit.
- Each evaluation has a permanent id, what is evaluated, how it is screened, the least method that counts (simulation,
  calculation or datasheet), the open findings it has to answer with their severity (A damages the board or it will not
  work without rework, B marginal or outside a datasheet limit, C robustness), and its status.
- † marks a finding `PLAN.md` names as mandatory depth: it is screened in breadth, stays flagged and cannot be
  closed there.
- The register is the only place an evaluation is planned; the status is worked out from the results: `planned` (no row
  answers it yet), `done` (answered, no answering row flagged), `flagged` (an answering row is flagged: a margin under
  10 % or 3 dB, out of range, no runnable model, or not evaluated beside other rows), `not evaluated` (answered only by
  `not evaluated` rows, each with its reason and finding).
- Audit: the independent audit records `pass`, `fixed` or `finding` per evaluation; a domain without `audit.yaml` is not
  audited yet.

## Contents

- [Summary](#summary)
- [power](#power-brd-01) (brd-01, 10 evaluations)
- [layout](#layout-brd-07) (brd-07, 9 evaluations)
- [thermal](#thermal-brd-02) (brd-02, 3 evaluations)
- [clocks](#clocks-brd-08) (brd-08, 9 evaluations)
- [digital_io](#digital-io-brd-09) (brd-09, 7 evaluations)
- [rf_chain](#rf-chain-brd-04) (brd-04, 12 evaluations)
- [if_adc](#if-adc-brd-05) (brd-05, 9 evaluations)
- [supply_noise](#supply-noise-brd-06) (brd-06, 8 evaluations)
- [sequencing](#sequencing-brd-03) (brd-03, 7 evaluations)
- [spurs](#spurs-brd-10) (brd-10, 3 evaluations)
- [bringup](#bringup-brd-12) (brd-12, 4 evaluations)
- [system](#system-brd-11) (brd-11, 5 evaluations)

## Summary

| Domain | Directive | Evaluations | Planned | Done | Flagged | Not evaluated |
|---|---|---|---|---|---|---|
| `power` | brd-01 | 10 | 0 | 0 | 10 | 0 |
| `layout` | brd-07 | 9 | 0 | 5 | 4 | 0 |
| `thermal` | brd-02 | 3 | 0 | 0 | 3 | 0 |
| `clocks` | brd-08 | 9 | 0 | 2 | 7 | 0 |
| `digital_io` | brd-09 | 7 | 0 | 1 | 6 | 0 |
| `rf_chain` | brd-04 | 12 | 0 | 0 | 12 | 0 |
| `if_adc` | brd-05 | 9 | 0 | 0 | 9 | 0 |
| `supply_noise` | brd-06 | 8 | 0 | 0 | 8 | 0 |
| `sequencing` | brd-03 | 7 | 0 | 1 | 6 | 0 |
| `spurs` | brd-10 | 3 | 0 | 1 | 2 | 0 |
| `bringup` | brd-12 | 4 | 0 | 0 | 4 | 0 |
| `system` | brd-11 | 5 | 5 | 0 | 0 | 0 |
| All | | 86 | 5 | 10 | 71 | 0 |

## power (brd-01)

Rail voltages, loads, regulator and buck behaviour, input protection and fault response of the 12 V supply tree.

- Directive: brd-01. Requirements: REQ-06, REQ-04.
- Reads: nothing. Publishes: hand-over `analysis/_shared/handover/power.yaml`.
- Report: `reports/cards/power/power_cards.pdf` (built, not committed).
- Audit: brd-01, 2026-12-15, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| PWR-01 | Rail voltage at every supply pin, regulator headroom | corner arithmetic, SPICE DC tree | simulation | P10 (severity B), P14 (severity B), P15 (severity B), P16 (severity B), P17 (severity B), R20 (severity C), I13 (severity C) | flagged | pass |
| PWR-02 | Load current per rail and the 12 V total, with the PA, J2, SD and USB | sum of datasheet typical and maximum | calculation | P12 (severity B), P13 (severity C) | flagged | fixed |
| PWR-03 | Bucks U17-U19: on-time, fold-back, ripple, inductor peak against saturation | datasheet equations | calculation | P1 (severity C), P2† (severity B) | flagged | pass |
| PWR-04 | Buck loop phase margin and start-up peak | behavioural SPICE | simulation | P18† (severity B) | flagged | fixed |
| PWR-05 | Regulator output capacitance and stability, U20-U25 and U39 | derated value against the datasheet window | calculation | P6 (severity C), P11 (severity B), P36† (severity B) | flagged | pass |
| PWR-06 | Load-step response per rail, PA enable included | behavioural SPICE | simulation | P19 (severity B) | flagged | pass |
| PWR-07 | 12 V input: steady range, hot plug, plug-in current, reverse polarity, capacitor ripple current | compact SPICE, datasheet limits | simulation | P4† (severity A), P20 (severity C), P21 (severity C), P22† (severity B), P31 (severity C) | flagged | pass |
| PWR-08 | Ratings on the rails: capacitor voltage, bead current, resistor and LED power | stress against rating | calculation | T5 (severity B) | flagged | pass |
| PWR-09 | Overload or short on each regulator output | current limit against inductor, bead and source | calculation | P43 (severity B) | flagged | pass |
| PWR-10 | Dissipation per part, published for `thermal` | from rows 1 to 3 | calculation | - | flagged | fixed |

## layout (brd-07)

Board-file checks: RF line impedance and loss, SMA launches, 12 V trace inductance, ERC and DRC dispositions, RX array pitch and phase match.

- Directive: brd-07. Requirements: REQ-01, REQ-12, REQ-13.
- Reads: nothing. Publishes: hand-over `analysis/_shared/handover/layout.yaml`.
- Report: `reports/cards/layout/layout_cards.pdf` (built, not committed).
- Audit: brd-07, 2026-12-16, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| LAY-01 | Schematic against board file: parts with no valid geometry, reported as "no geometry yet" | netlist against `fmcw3.kicad_pcb` | calculation | - | done | fixed |
| LAY-02 | RF line impedance, loss and length per segment on JLC06161H-3313, mask openings included; the board file's own stackup reported as a mismatch | KiCad calculator's line formulas, calibrated to JLC's calculator with and without solder mask; both readings given | calculation | R7† (severity B) | flagged | pass |
| LAY-03 | SMA launches and RF vias | one EM run per structure, modelled and run in this domain; no 3D parameter study | simulation | - | done | fixed |
| LAY-04 | 12 V trace inductance from the bucks to U21 | geometry estimate | calculation | - | done | pass |
| LAY-05 | ERC and DRC: a disposition per violation type; project rules against JLC limits | report join | datasheet | LY3 (severity C) | flagged | pass |
| LAY-06 | Decoupling per power pin: value and distance | board extraction against datasheet | calculation | LY1 (severity C) | flagged | pass |
| LAY-07 | Exposed-pad vias and land patterns | board extraction against datasheet | calculation | LY2 (severity C) | flagged | pass |
| LAY-08 | Buck switch nodes, distance to RF and IF, ground continuity under RF and IF | board extraction | calculation | - | done | pass |
| LAY-09 | RX1/RX2 length match, TX-RX and RX-RX connector spacing | board extraction | calculation | - | done | fixed |

## thermal (brd-02)

Board heat balance, junction temperatures and temperature ratings of every part.

- Directive: brd-02. Requirements: REQ-05.
- Reads: `power`. Publishes: hand-over `analysis/_shared/handover/thermal.yaml`.
- Report: `reports/cards/thermal/thermal_cards.pdf` (built, not committed).
- Audit: brd-02, 2026-12-17, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| THM-01 | Board heat balance and local temperature per part, 0 to 70 C and the -40 to 85 C goal, and the cooling each limit needs | plate model, still air (10 W/m2K, pessimistic) and vented (20 W/m2K, the likely drone case) side by side | calculation | P9 (severity B), T11 (severity C) | flagged | pass |
| THM-02 | Junction temperature of every heat-making part, FPGA at most 100 C | thermal resistance on local temperature | calculation | T2 (severity B), T7 (severity B), T8 (severity A), T9 (severity A), T10 (severity C) | flagged | fixed |
| THM-03 | Temperature rating of every BOM line | rating against local temperature | calculation | T1 (severity B), T3 (severity B), T4 (severity B) | flagged | fixed |

## clocks (brd-08)

PLL stability and programming, VCO chirp, clock tree and jitter, TCXO and USB crystal margins.

- Directive: brd-08. Requirements: REQ-01, REQ-08.
- Reads: `power`. Publishes: hand-over `analysis/_shared/handover/clocks.yaml`, `spec/chirp.yaml`.
- Report: `reports/cards/clocks/clocks_cards.pdf` (built, not committed).
- Audit: brd-08, 2026-12-18, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| CLK-01 | PLL loop stability as fitted, over the tuning-gain range, at the as-built 40 MHz PFD, with 20 MHz as a special case | linear loop model | calculation | R2† (severity B), N2† (severity B) | flagged | finding |
| CLK-02 | PLL programming against the datasheet: PFD limit, cycle-slip bit, charge-pump code, ramp words | register decode | datasheet | CK4 (severity C) | flagged | finding |
| CLK-03 | VCO tuning over 5.60 to 5.90 GHz; chirp linearity, settling and flyback against the repetition rate | loop model | calculation | N1 (severity B), CK2 (severity C) | flagged | finding |
| CLK-04 | Intrinsic phase noise at the VCO output | noise budget | calculation | - | flagged | finding |
| CLK-05 | Clock tree Y2, U6, FPGA, ADC, REFIN as fitted: level and edge at each load | datasheet levels, RC | calculation | N4 (severity B) | flagged | finding |
| CLK-06 | Clock jitter against ADC signal-to-noise at 2 and 3 MHz | arithmetic | calculation | - | done | pass |
| CLK-07 | PLL spur positions over the chirp | arithmetic | calculation | - | done | pass |
| CLK-08 | TCXO accuracy, drift and ageing as a range-scale error | arithmetic | calculation | CK3 (severity B) | flagged | finding |
| CLK-09 | USB crystal Y1: load capacitance, start-up margin, drive level and frequency tolerance at the FT2232H | datasheet arithmetic | calculation | CK1 (severity B) | flagged | finding |

## digital_io (brd-09)

FPGA pin assignments and levels, ADC bus timing, configuration and boot, USB, SD, J2, ESD and decoupling.

- Directive: brd-09. Requirements: REQ-03.
- Reads: `power`. Publishes: hand-over `analysis/_shared/handover/digital_io.yaml`.
- Report: `reports/cards/digital_io/digital_io_cards.pdf` (built, not committed).
- Audit: brd-09, 2026-12-18, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| DIO-01 | Every FPGA pin: bank, VCCO, I/O standard, far-end part and its limit | netlist and firmware constraints | datasheet | IO1 (severity B), IO2 (severity B) | flagged | finding |
| DIO-02 | ADC bus: levels, setup and hold, channel order | timing sum | calculation | IO3 (severity C) | flagged | finding |
| DIO-03 | Overstress in steady state and during configuration | level against absolute maximum | calculation | P30 (severity C) | flagged | finding |
| DIO-04 | Boot: mode pins, flash, configuration signals, JTAG through the FT2232H | datasheet check | datasheet | - | done | pass |
| DIO-05 | USB stream rate, SD card and the J2 header | throughput arithmetic | calculation | IO4 (severity B), IO5 (severity C) | flagged | finding |
| DIO-06 | ESD on USB, SD and J2; digital LEDs and buttons | datasheet check | datasheet | P7 (severity B) | flagged | finding |
| DIO-07 | FPGA decoupling count per rail | count against the Xilinx guide | datasheet | IO6 (severity B) | flagged | finding |

## rf_chain (brd-04)

TX, LO and RX signal path: levels, match, gain, noise figure, leakage, linearity, stability and harmonics.

- Directive: brd-04. Requirements: REQ-01, REQ-04.
- Reads: `power`, `layout`, `thermal`. Publishes: hand-over `analysis/_shared/handover/rf_chain.yaml`, `analysis/_shared/rf_nets.yaml`.
- Report: `reports/cards/rf_chain/rf_chain_cards.pdf` (built, not committed).
- Audit: brd-04, 2026-12-19, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| RFC-01 | VCO level, star splitter and the PLL arm | S-parameter cascade | calculation | R5† (severity B), R10 (severity B) | flagged | finding |
| RFC-02 | PA: drive, pin 9, first-stage feed, supply, enable, detector | datasheet, DC bias | calculation | R1 (severity A), R21 (severity C), R22 (severity C) | flagged | finding |
| RFC-03 | TX power at the SMA over band and temperature | cascade with corners | calculation | R16 (severity B), R17 (severity C), N7 (severity B) | flagged | finding |
| RFC-04 | Coupler Z1, LO path and LO level at the mixer, with the TX load as a corner | cascade on one coupler EM run made in this domain | simulation | R6 (severity B), R18 (severity B), R19 (severity C), R23 (severity C) | flagged | finding |
| RFC-05 | RX1 and RX2: match, gain and noise figure to the mixer output | cascade | calculation | R12 (severity C), R13 (severity B), R24 (severity C) | flagged | finding |
| RFC-06 | Mixer bias, VSET, IF pull-ups and their resistor power | DC solve | calculation | R8 (severity B), R11 (severity B), T6 (severity B) | flagged | finding |
| RFC-07 | TX leakage, compression and the isolation the receiver needs | level plan | calculation | R4† (severity B), R15† (severity C) | flagged | finding |
| RFC-08 | ESD and DC return at the antenna ports | datasheet check | datasheet | R14 (severity B) | flagged | finding |
| RFC-09 | Linearity, IIP3 and IIP2, with leakage and strong targets | cascade | calculation | - | flagged | finding |
| RFC-10 | Stability of the LNAs, gain blocks and PA | stability factor where a file exists, else flagged | calculation | - | flagged | finding |
| RFC-11 | RX1-RX2 isolation through the shared mixer and LO | datasheet, cascade | calculation | - | flagged | finding |
| RFC-12 | TX harmonic levels at the SMA, second and third | datasheet harmonics of the VCO, gain block and PA through the chain; flagged where no sheet gives one | calculation | - | flagged | finding |

## if_adc (brd-05)

IF amplifier and ADC chain: gain, noise floor, decimator, headroom, loop margin and RX1-RX2 match.

- Directive: brd-05. Requirements: REQ-02, REQ-03, REQ-10.
- Reads: `power`, `thermal`, `clocks`, `rf_chain`. Publishes: hand-over `analysis/_shared/handover/if_adc.yaml`, `spec/firmware/decimator.yaml`.
- Report: `reports/cards/if_adc/if_adc_cards.pdf` (built, not committed).
- Audit: brd-05, 2026-12-19, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| IFA-01 | IF gain, corners and flatness, 20 kHz to 3 MHz | SPICE AC | simulation | N3 (severity B) | flagged | finding |
| IFA-02 | Board noise figure and noise floor, antenna port to the decimated output, clock jitter included | noise cascade on the `rf_chain` and `clocks` results | calculation | I3 (severity C) | flagged | finding |
| IFA-03 | As-built decimator: alias rejection, rate and output width against the limits | filter response | calculation | I1 (severity B), I14 (severity C) | flagged | finding |
| IFA-04 | Leakage step at the ramp start, headroom, overdrive at the ADC pins | compact SPICE transient | simulation | I7 (severity B), I9† (severity B), I12 (severity B) | flagged | finding |
| IFA-05 | U45 loop margin, common mode and settling into the ADC | SPICE, datasheet | simulation | I6 (severity C) | flagged | finding |
| IFA-06 | ADC supply, references and straps | datasheet check | datasheet | - | flagged | finding |
| IFA-07 | Thermal-noise range for the planning chirp | range equation on placeholders | calculation | I10 (severity C) | flagged | finding |
| IFA-08 | Harmonics of the leakage beat in U45 and the ADC, which look like targets | datasheet, level plan | calculation | - | flagged | finding |
| IFA-09 | RX1-RX2 gain and phase match, and crosstalk in U45 and the ADC | tolerances, datasheet | calculation | I11 (severity C) | flagged | finding |

## supply_noise (brd-06)

How regulator and clock-supply ripple and noise reach the VCO, PA, RF stages, IF band and ADC.

- Directive: brd-06. Requirements: REQ-11.
- Reads: `power`, `layout`, `clocks`, `rf_chain`, `if_adc`. Publishes: hand-over `analysis/_shared/handover/supply_noise.yaml`.
- Report: `reports/cards/supply_noise/supply_noise_cards.pdf` (built, not committed).
- Audit: brd-06, 2026-12-19, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| SNS-01 | Buck ripple through each regulator to every sensitive pin | SPICE AC, rejection curves | simulation | P34 (severity C), SN1 (severity C), SN4 (severity C) | flagged | finding |
| SNS-02 | 12 V tones on the 10 V tune line as a VCO spur | transfer chain | calculation | P33 (severity B) | flagged | finding |
| SNS-03 | Ripple as AM and FM on the VCO, PA, gain blocks, LNAs and mixer | sensitivity times ripple | calculation | P42 (severity C), SN2 (severity C), SN3 (severity C) | flagged | finding |
| SNS-04 | PA keying step on 5V6, 5 V and in the IF band | compact SPICE transient | simulation | P35 (severity C) | flagged | finding |
| SNS-05 | Buck tone level at the converter | SPICE AC | simulation | I8 (severity C) | flagged | finding |
| SNS-06 | Clock supply ripple as jitter and reference spurs; digital load noise on 3V3D | sensitivity times ripple | calculation | P5 (severity C), SN5 (severity C) | flagged | finding |
| SNS-07 | Receive floor set by phase noise on the TX leakage | range correlation on the `clocks` phase noise | calculation | R3 (severity B) | flagged | finding |
| SNS-08 | Regulator output noise at the VCO, tune line and gain blocks | datasheet noise density | calculation | - | flagged | finding |

## sequencing (brd-03)

Power-up and power-down order, supervisor margins, cross-rail drive and the table of safe powered states.

- Directive: brd-03. Requirements: REQ-06.
- Reads: `power`, `thermal`, `supply_noise`. Publishes: hand-over `analysis/_shared/handover/sequencing.yaml`.
- Report: `reports/cards/sequencing/sequencing_cards.pdf` (built, not committed).
- Audit: brd-03, 2026-12-19, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| SEQ-01 | Power-up ramps, overshoot and order of the FPGA and ADC rails | compact SPICE transient | simulation | P3 (severity B), P23 (severity B), N6 (severity B), SQ1 (severity C), SQ2 (severity C) | flagged | finding |
| SEQ-02 | Supervisor release margins, U50 and U51 | corner arithmetic | calculation | P26 (severity B) | flagged | finding |
| SEQ-03 | 12 V removal: rail order, reverse voltage on regulators, ADJ pins below ground | compact SPICE transient | simulation | P25 (severity C), P27 (severity B), P39 (severity A), SQ3 (severity B), SQ4 (severity C) | flagged | finding |
| SEQ-04 | Pins driven from another rail: PLL, ADC, PA, mixer, tune amplifier, op-amp | level difference over time | calculation | P24 (severity B), P29 (severity B), P32 (severity C), P37 (severity B), P38 (severity A), P40 (severity B), P41 (severity B), N5 (severity B), SQ5 (severity B) | flagged | finding |
| SEQ-05 | USB plugged in with 12 V off | back-power path | calculation | P28 (severity B), SQ6 (severity C) | flagged | finding |
| SEQ-06 | Short 12 V dip, and off-on into charged rails | compact SPICE transient | simulation | SQ7 (severity C) | flagged | finding |
| SEQ-07 | Table of safe powered states, for `bringup` | from rows 1 to 6 | datasheet | - | done | pass |

## spurs (brd-10)

Frequency plan of every clock and switching source against the IF and RF bands, in-band spur levels and TX harmonics.

- Directive: brd-10. Requirements: REQ-01, REQ-11.
- Reads: `power`, `clocks`, `rf_chain`, `if_adc`, `supply_noise`. Publishes: hand-over `analysis/_shared/handover/spurs.yaml`.
- Report: `reports/cards/spurs/spurs_cards.pdf` (built, not committed).
- Audit: brd-10, 2026-12-19, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| SPR-01 | Frequency plan: every clock, buck, PFD, USB and FPGA source against the IF and RF bands, aliasing included | arithmetic | calculation | SP3 (severity C) | done | finding |
| SPR-02 | Level of each in-band spur against the limit | published hand-overs only | calculation | SP1 (severity C), SP2 (severity C), SP4 (severity C) | flagged | finding |
| SPR-03 | TX harmonics against the cited emission text | level from `rf_chain` | calculation | R9 (severity B), SP5 (severity C), SP6 (severity B) | flagged | finding |

## bringup (brd-12)

Probe access, rail isolation options, staged first power-up and bench measurements for bring-up.

- Directive: brd-12. Requirements: nothing.
- Reads: `power`, `sequencing`, `clocks`, `digital_io`. Publishes: `docs/bringup-procedure.md`.
- Report: `reports/cards/bringup/bringup_cards.pdf` (built, not committed).
- Audit: brd-12, 2026-12-19, verifier.

| Id | Evaluation | How | Method | Findings | Status | Audit |
|---|---|---|---|---|---|---|
| BRU-01 | Probe access per rail, enable, clock, reset and configuration signal | netlist and board file | datasheet | BU1 (severity C), BU2 (severity C), BU3 (severity C) | flagged | finding |
| BRU-02 | The three rail-isolation options named in `PLAN.md`, stated side by side | option table, none applied | datasheet | BU4 (severity B), BU5 (severity B), BU6 (severity B) | flagged | finding |
| BRU-03 | Staged first power-up: order, expected voltages, supply current limits | generated from hand-overs | datasheet | BU7 (severity B), BU8 (severity C) | flagged | finding |
| BRU-04 | RF access, and the bench measurements the findings already ask for | findings register | datasheet | BU9 (severity B), BU10 (severity C) | flagged | finding |

## system (brd-11)

Convergence of all domains: requirement compliance, board parameter sheet, findings reconciliation and coverage.

- Directive: brd-11. Requirements: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11.
- Reads: every domain's hand-over. Publishes: `spec/board_parameters.yaml`.
- Report: `reports/cards/system/system_cards.pdf` (built, not committed).
- Audit: not audited yet.

| Id | Evaluation | How | Method | Findings | Status |
|---|---|---|---|---|---|
| SYS-01 | Convergence sweep with no placeholders and with `archive/` absent, cross-domain consistency, re-audit of changed results | `analyze.py --all` in a checkout without `archive/` | datasheet | - | planned |
| SYS-02 | Requirement compliance and the board parameter sheet | published hand-overs | datasheet | - | planned |
| SYS-03 | Findings reconciled, one severity per consequence, Depth Backlog ranked | findings register | datasheet | I5 (severity C) | planned |
| SYS-04 | Every part and net is in at least one domain's coverage, or excluded with a reason | union of every domain's coverage, through `analysis/index.yaml` | datasheet | - | planned |
| SYS-05 | Firmware extracts against the firmware commit they came from | file comparison | datasheet | - | planned |

† A finding `PLAN.md` names as mandatory depth: it is screened in breadth, stays flagged and cannot be closed there.
