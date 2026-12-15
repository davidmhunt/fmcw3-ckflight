# Firmware change for the 2-RX AD9238 (A2): U30 pin map, capture change, constraints

This document describes the AD9238 fallback, not the board as designed. par-20 (the user, 2026-12-03)
put the LTC2292 back at U8: `kicad/` has one multiplexed ADC bus on the upstream balls and the firmware
needs no ADC change. The AD9238 schematic is kept in commit 4e30259 and is the fallback if the LTC2292
cannot be bought. Review finding I2 (channel order and omissions in this document) was not corrected
here.

For the firmware owner (`davidmhunt/fmcw3-ckflight-fw`, read only here; nothing in it is changed by
par-16). The 2-RX board carries the AD9238BSTZ-65 (U8) in place of the LTC2292, with both output ports
on separate buses (option A2, chosen by the user on 2026-12-02). The schematic change is applied in
`kicad/` (par-16 step 6, commit 4e30259); the net list is `parts/adc2rx_changes.csv`, the records are in
`docs/board-changes.md`. The firmware reference points are `FMCW3.srcs/sources_1/new/adc.vhd`,
`top_module.vhd`, `control.vhd` and `constrs_1/new/pinout.xdc` as they are in the fnd-01 checkout
(`runs/fnd-01/fw/`). Option A1 (one multiplexed bus on today's pins) was not chosen, so there is no A1
phase and format check here.

## What changes for the firmware, in short

- The LTC2292 ran in multiplexed mode: one 12-bit bus (`adc_data`), channel 1 sampled on the rising
  edge and channel 2 on the falling edge of the 40 MHz clock. The AD9238 now outputs both channels at
  the same time on two 12-bit buses, both updated on the same clock edge. Both buses are sampled on
  one rising edge.
- Port B of the AD9238 is on today's `adc_data[11:0]` balls; port A is on 12 new balls (bank 35).
- Output coding: DFS is tied to AVDD, so the data are twos complement
  (`adi-ad9238-datasheet` p.19), the same as `adc.vhd` assumes with `resize(signed(...), 16)`. No
  format change.
- OEB and PDWN stay driven by the FPGA on today's balls (the user's choice, 2026-12-02); the firmware
  drives all four low at start-up (outputs enabled, both channels on), as the code already does
  (`adc_oe <= "00"`, `adc_shdn <= "00"`).
- Clock: unchanged. `/ADC_CLK` from U6 still feeds the ADC (both CLK_A and CLK_B), now through a
  68 ohm / 680 ohm divider (2.92 V swing), which does not change the frequency or the duty cycle
  seen by the FPGA.

## U30 pin map (old and new, per signal)

Ball = U30 (XC7A100T-1FTG256, `amd` package file `xc7a100tftg256pkg.txt`). Old = the par-12 and par-17
state (before par-16); the old pin is the LTC2292 pin on that net, the new pin is the AD9238 pin
(`adi-ad9238-datasheet` p.9, Table 6). Every ADC output has a 22 ohm series resistor at U8 (RN1-RN6,
R309, R310).

Port B (today's balls, net names unchanged; the data now come from AD9238 port B):

| Signal | U30 ball | Net | Old pin (LTC2292) | New pin (AD9238) |
|---|---|---|---|---|
| adc_data[0] | L2 | /fpga/D0 | DA0 (43) | D0_B (25) |
| adc_data[1] | K2 | /fpga/D1 | DA1 (44) | D1_B (26) |
| adc_data[2] | K1 | /fpga/D2 | DA2 (45) | D2_B (27) |
| adc_data[3] | J3 | /fpga/D3 | DA3 (46) | D3_B (30) |
| adc_data[4] | H1 | /fpga/D4 | DA4 (47) | D4_B (31) |
| adc_data[5] | H2 | /fpga/D5 | DA5 (48) | D5_B (32) |
| adc_data[6] | H3 | /fpga/D6 | DA6 (51) | D6_B (33) |
| adc_data[7] | G2 | /fpga/D7 | DA7 (52) | D7_B (34) |
| adc_data[8] | G1 | /fpga/D8 | DA8 (53) | D8_B (35) |
| adc_data[9] | F2 | /fpga/D9 | DA9 (54) | D9_B (36) |
| adc_data[10] | E1 | /fpga/D10 | DA10 (55) | D10_B (37) |
| adc_data[11] | E2 | /fpga/D11 | DA11 (56) | D11_B (38) |
| adc_of[1] | M1 | /fpga/OFB | OFB (40) | OTR_B (39) |

Port A (new balls, new nets; bank 35, VCCO 3V3D, so LVCMOS33 as the other ADC pins; the balls were
unconnected before):

| Signal | U30 ball | Net | Old pin | New pin (AD9238) |
|---|---|---|---|---|
| adc_data_a[0] | F3 | /fpga/DA0 | none | D0_A (44) |
| adc_data_a[1] | F4 | /fpga/DA1 | none | D1_A (45) |
| adc_data_a[2] | E3 | /fpga/DA2 | none | D2_A (46) |
| adc_data_a[3] | E5 | /fpga/DA3 | none | D3_A (47) |
| adc_data_a[4] | D1 | /fpga/DA4 | none | D4_A (48) |
| adc_data_a[5] | D3 | /fpga/DA5 | none | D5_A (49) |
| adc_data_a[6] | D4 | /fpga/DA6 | none | D6_A (50) |
| adc_data_a[7] | D5 | /fpga/DA7 | none | D7_A (51) |
| adc_data_a[8] | C1 | /fpga/DA8 | none | D8_A (54) |
| adc_data_a[9] | C3 | /fpga/DA9 | none | D9_A (55) |
| adc_data_a[10] | C4 | /fpga/DA10 | none | D10_A (56) |
| adc_data_a[11] | A2 | /fpga/DA11 | none | D11_A (57) |
| adc_of[0] | C2 | /fpga/OFA | OFA (57) | OTR_A (58) |

Control pins (balls and nets unchanged, each net also has a BAT54C clamp to 3V0 at U8):

| Signal | U30 ball | Net | Old pin (LTC2292) | New pin (AD9238) |
|---|---|---|---|---|
| adc_oe[0] | B2 | /fpga/ADC_OE1 | OEA (58) | OEB_A (59) |
| adc_oe[1] | P1 | /fpga/ADC_OE2 | OEB (23) | OEB_B (22) |
| adc_shdn[0] | B1 | /fpga/ADC_SHDN1 | SHDNA (59) | PDWN_A (60) |
| adc_shdn[1] | N2 | /fpga/ADC_SHDN2 | SHDNB (22) | PDWN_B (21) |

The names `adc_data_a` for port A and the existing `adc_data` for port B are a suggestion; the
net names on the board are `/fpga/DA0-DA11` (port A) and `/fpga/D0-D11` (port B). The ball to net
table above is checked against the schematic netlist by `tests/test_par16_firmware_doc.py`.

## Capture change for `adc.vhd`

Today (fnd-01 `adc.vhd`): one input `adc_data(11 downto 0)`; process `rising` registers it into
`data_a_buffer` on `rising_edge(clk)`, process `falling` into `data_b_buffer` on `falling_edge(clk)`;
`fir1_data_in` takes `data_b_buffer` and `fir2_data_in` takes `data_a_buffer` (so `data_a` out is the
falling-edge sample and `data_b` out the rising-edge sample).

With A2 (both ports valid at the same time):

- Add an input `adc_data_a : in std_logic_vector(11 downto 0)` (port A, balls above); `adc_data` stays
  port B.
- Delete the `falling` process. Register both buses in one process on `rising_edge(clk)`:
  `data_a_buffer <= adc_data_a; data_b_buffer <= adc_data;` (or the other way round, see below).
- Keep the twos-complement `resize(signed(...), 16)` and the two FIR instances as they are. Both
  channels now have the same sample instant, so the half-period offset between the two channels of
  the multiplexed LTC2292 (12.5 ns) is gone; nothing else in the data path depends on it.
- Channel order: keep the old order at the output (`data_a` out, `data_b` out) by matching channels,
  not buses. The AD9238 channel A inputs are `VIN+_A` / `VIN-_A` (pins 2, 3) on the R97 and R99 nets, channel B
  `VIN+_B` / `VIN-_B` (pins 15, 14) on R100 and R98 (unchanged from the LTC2292 channel nets). Which
  of the two buffers the old code fed from which channel (the multiplex phase of the LTC2292) is not
  stated in the datasheets on file; confirm it at bring-up with a tone on one channel and swap the
  two buffer assignments if the tone appears in the other output.
- Timing (`adi-ad9238-datasheet` p.6, Table 4 and Figure 2): output delay 2.0 to 6.0 ns after the ADC
  clock edge, pipeline latency 7 clock cycles. The ADC clock and the FPGA clock are the same 40 MHz
  source (`/ADC_CLK`), and the data change 2 to 6 ns after a rising edge, so capture on the next rising
  edge leaves about 19 ns of the 25 ns period for the 22 ohm resistors, the traces and the clock skew
  between U6's outputs. The latency of 7 cycles is the same for both buses; a firmware that trims the start of
  a capture by the LTC2292's pipeline latency has to use this value instead (the LTC2292 figure is not
  re-checked here).
- Optional (suggestion, not a measured value): input delay constraints for the new buses, for example
  `set_input_delay -clock sysclk -max 7.0 -min 2.0 [get_ports {adc_data[*] adc_data_a[*]}]`, taking the
  datasheet 2 to 6 ns and 1 ns for the series resistor and routing as an assumption; the real
  skew follows from the user's layout.
- `adc_sim.vhd` needs the second bus in its stimulus; the `adc` component in `top_module.vhd` gets the
  new port and the top-level entity the new `adc_data_a` port.
- `adc_oe` and `adc_shdn`: no change to the logic (still `"00"` for outputs enabled and both channels
  on). Driving a control pin high is still allowed, but each pin now has a BAT54C clamp to 3V0: with
  the output high the diode can take up to 4.1 mA at 3V3D +2 % / 3V0 -2 % and 8.1 mA at +-5 %
  (par-16 step 4); the firmware should leave them low.

## Pin-constraint lines

In `pinout.xdc`, the existing `adc_data[*]`, `adc_of`, `adc_oe` and `adc_shdn` lines stay as they are
(same balls). Add the port A bus:

```
set_property -dict { PACKAGE_PIN F3   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[0] }];
set_property -dict { PACKAGE_PIN F4   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[1] }];
set_property -dict { PACKAGE_PIN E3   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[2] }];
set_property -dict { PACKAGE_PIN E5   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[3] }];
set_property -dict { PACKAGE_PIN D1   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[4] }];
set_property -dict { PACKAGE_PIN D3   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[5] }];
set_property -dict { PACKAGE_PIN D4   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[6] }];
set_property -dict { PACKAGE_PIN D5   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[7] }];
set_property -dict { PACKAGE_PIN C1   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[8] }];
set_property -dict { PACKAGE_PIN C3   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[9] }];
set_property -dict { PACKAGE_PIN C4   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[10] }];
set_property -dict { PACKAGE_PIN A2   IOSTANDARD LVCMOS33 } [get_ports { adc_data_a[11] }];
```

The comment line `# LTC2292 - Clock is same for fpga, adc and adf ref in` becomes `# AD9238`. Bank 35 is
powered from 3V3D like bank 34, so LVCMOS33 holds. Today's `adc_of`, `adc_oe` and `adc_shdn` lines are
unchanged.

## Not changed and open

- No firmware repo file was modified; this note describes the change.
- The bring-up checks in `runs/par-16/notes.md` and the par-16 Log (AVDD tone at the buck frequency and
  the ADC noise floor with the inputs terminated) are board measurements, not firmware changes.
- Placement and routing of the new buses, and the final input timing, follow from the user's layout.
