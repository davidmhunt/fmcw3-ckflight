---
title: "2-RX ADC change applied: the AD9238 (option A2) and the RT9013-30 in kicad/"
---

# 1. Question and result

par-16 puts the JLC-stocked AD9238BSTZ-65 (C514277, `adi-ad9238-datasheet` Rev. D) in place of the LTC2292 as U8 on the 2-RX board, in the option you chose after par-15 (**A2 flexible**: both output ports on separate buses, one 1.5 V VCM divider per channel), with U39 changed to the Richtek RT9013-30GB(Z00) (C130823). This report shows the change as it is in the schematic, the thermal, supply-rejection and power-up results, the checks, the firmware change and the hand-off for the layout (par-18). **The schematic changed; no footprint position, track or board file did.** Placement, routing and Update PCB are yours.

- **Applied.** {{fact:n_rows}} rows of `parts/adc2rx_changes.csv` in the `adc`, `clock` and `fpga` sheets (commit 4e30259; the `power` sheet is unchanged): U8 and U39 swapped, {{fact:n_new}} parts added ({{fact:new_refs}}), {{fact:n_rem}} removed ({{fact:rem_refs}}), {{fact:n_val}} values changed ({{fact:val_refs}}).
- **Thermal.** On the 2-RX copper with 85 C air next to the board and the dissipation bound, U39 reaches {{fact:u39_cu_max85}} C (limit 125 C, margin {{fact:u39_margin}} C) and U8 {{fact:u8_cu_u39_85}} C (limit 150 C, margin {{fact:u8_margin}} C). On the datasheet's single-layer test board U39 would fail ({{fact:u39_a_max85}} C at the bound).
- **Supply rejection.** The AD9238 datasheet gives only a DC full-scale PSRR, so the broadband-noise criterion (20 dB below the ADC noise) is **unresolved**: the RT9013's noise is {{fact:rt_noise_db}} dB below the ADC noise with no ADC rejection and needs {{fact:rt_need_db}} dB of it. The 1.1 MHz buck spur passes on the datasheet curve nearest U39's load ({{fact:rt_curve}} dBFS against {{fact:spur_lim}}) and fails at the curve's resonance peak ({{fact:rt_peak}}). The bring-up measurement (lay-03) settles it.
- **Power-up.** Without the fix every driven AD9238 pin fails ({{fact:pu_none}} cases pass); with F3a (R15 68 ohm, R315 680 ohm) and F4e ({{fact:pu_bat}} BAT54C on {{fact:pu_anodes}} pins) {{fact:pu_chosen}} pass.
- **Checks.** ERC {{fact:erc_errors}} error (baseline {{fact:erc_base}}), DRC {{fact:drc_errors}} errors (baseline {{fact:drc_base}}), no error type above baseline; BOM check: {{fact:bom_summary}}.
- **Open for you:** bring-up measurement of the AVDD noise, the board ambient and cooling, Update PCB and layout (section 5).

# 2. Inputs and assumptions

- `parts/adc2rx_changes.csv` (the change rows) and the schematic of `kicad/` today (commits {{fact:commits}}).
- `docs/firmware-adc-change.md` for the U30 pin map.
- Stored results, read without a simulator: `sim/thermal.json` (step 2), `sim/psrr.json` (step 3), `sim/powerup.json` (step 4), from `analysis/20_adc_2rx_apply/` scripts; the power budget is `analysis/16_adc_2rx/sim/power.json` (par-15).
- Assumed, named in each result: the RT9013 is a behavioural model (no vendor model on file); the AD9238 clamp diodes are the datasheet's structure with swept parameters; heat spreading uses a plate-fin model of the GND planes with h = 10 W/m^2 K; the RT9013 PSRR is read from a graph (+-1.5 dB) and ends at 1 MHz; the decimation filter's rejection is not credited.
- AVDD stays 3.0 V on both boards (your decision, 2026-12-02), so F3a and F4e apply as on the 1-RX. U17-U19 are the 1.1 MHz LMR51420 (your decision), so the buck is 0.95 to 1.25 MHz.

# 3. Method

Each step has its script, command and test in `analysis/20_adc_2rx_apply/README.md`. The change list was applied to the sheets by a text-level edit (`apply_adc.py`) with KiCad closed, and checked by `tests/test_par16_adc.py` (the netlist difference from the par-12/par-17 state equals the csv rows; U8's 64 pins against Table 6, `adi-ad9238-datasheet` p.9; MPN and LCSC on every new part). The power-up check is the rx1-05 method (LTspice transient of the 2-RX power tree against -0.3 V / AVDD + 0.3 V, `adi-ad9238-datasheet` p.7) with U39 and the AD9238 pins added. The report's tables and sheet images are written by `figures.py` from those records.

# 4. Findings

## 4.1 The change as applied

{{table:changes.csv}}

Sheets with the changed parts boxed in red (parts on each sheet: {{fact:on_sheets}}):

![Sheet adc: U8](build/sheet_adc_u8.png)

![Sheet adc, all changed parts](build/sheet_adc.png)

![Sheet fpga: U30 and the new bus](build/sheet_fpga.png)

![Sheet adc: U39](build/sheet_adc_u39.png)

![Sheet clock: R15](build/sheet_clock.png)

The `power` sheet has no change (U39 is on the `adc` sheet); U18, which makes /3V8 for U39, is boxed:

![Sheet power: unchanged](build/sheet_power.png)

U8 pins as applied (read from the netlist; names and numbers match Table 6, p.9):

{{table:u8pins.csv}}

## 4.2 U30 pin map (for the firmware owner)

{{table:pinmap.csv}}

## 4.3 Thermal (step 2)

Method: dissipation from par-15's power budget ({{fact:u39_pd_typ}} W typical and {{fact:u39_pd_max}} W bound for U39, {{fact:u8_pd_typ}} and {{fact:u8_pd_max}} W for U8); junction temperature at 25 C and 85 C air with the datasheet theta-JA, with JEDEC high-K stand-ins, and with a thermal-resistance network built from the 2-RX copper (TI SPRA953 method: junction-to-board resistance, plus the lead copper and vias read from the board, plus spreading in the GND planes). Limits: 125 C for U39 (recommended operating, `richtek-rt9013-datasheet` p.3), 150 C for U8 (`adi-ad9238-datasheet` p.7).

{{table:thermal.csv}}

- The datasheet's 250 C/W is for a single-layer JEDEC board; the 2-RX has GND planes, so the copper estimate is the one that applies. The model's board part is 64 C/W against 33 C/W on TI's TLV755 evaluation board, so it is on the conservative side.
- Hand-off: at least {{fact:u39_vias}} GND vias at U39's pin 2 give {{fact:u39_via85}} C (target 115 C); keep U39 at least {{fact:u8_dist_5c}} mm from U8 (today {{fact:u8_u39_dist}} mm). U8 has no exposed pad, so its heat leaves through the leads into L2.
- **Board level (open decision).** The board takes {{fact:board_typ_w}} W typical ({{fact:board_max_w}} W bound) from 12 V. In still air the whole board rises {{fact:board_rise_lo}} to {{fact:board_rise_hi}} C above the air, so "85 C air next to the board" is not a free choice: with 85 C air and no airflow the crude whole-board estimate puts U39, U8 and the FPGA over their limits. The ambient and cooling are yours to set.

## 4.4 Supply rejection (step 3)

Datasheet values only. The AD9238's only figure is PSRR +-0.01 % FSR (Table 1, p.4; defined on p.15 as the full-scale change over the supply range): a DC gain sensitivity. It has no AC or noise rejection and no curve, so the supply-to-input transfer at the ripple frequencies is not given. ADC noise is {{fact:adc_noise}} uVrms (0.27 LSB, p.4), so the 20 dB criterion is {{fact:adc_noise_lim}} uVrms; SFDR is 86 dBc (p.5), so a spur must be below {{fact:spur_lim}} dBFS.

{{table:psrr.csv}}

- RT9013 against LP5907: the LP5907 passes everything with 29 dB or more to spare (spur {{fact:lp_curve}} dBFS) but is thermally marginal (94 % of its 250 mA rating at the bound, par-15). The RT9013's noise is {{fact:rt_noise_db}} dB below the ADC's (LP5907 {{fact:lp_noise_db}} dB) against 20 dB: unresolved, because the ADC's own rejection is not given.
- The 1.1 MHz buck tone folds to 0.9 MHz after the firmware's decimation by 20, inside the IF band, so the analog filter does not remove it. With no LDO rejection above 1 MHz the RT9013 spur would be {{fact:rt_none}} dBFS (fails).
- Your decision (2026-12-02): keep U39 = RT9013-30GB(Z00); the criterion is recorded as unresolved, not as a stop.
- **Bring-up measurement (lay-03):** {{fact:bringup}}

## 4.5 Power-up and 12 V removal (step 4)

{{table:powerup.csv}}

- {{fact:pu_runs}} LTspice runs; the main set (8 power corners, IF at zero and full scale, U39 pull-down none or 30 ohm) passes {{fact:pu_chosen}} with the fix, {{fact:pu_none}} without; {{fact:pu_checks}} sanity checks pass. Without the fix, VIN is up to {{fact:pu_vin_none_ma}} mA into the AD9238 clamps and {{fact:pu_vin_none_over}} V over the limit at power-up (3V3A starts before 3V0), and CLK is {{fact:pu_clk_none_ma}} mA and {{fact:pu_clk_none_over}} V over at removal.
- With F3a and F4e the worst pin is {{fact:pu_chosen_over}} V over the limit and the clamp current is {{fact:pu_chosen_ua}} uA, against the 10 uA pass mark (p.6). Every sweep passes except one extreme pair of assumptions (weak BAT54C with a strong AD9238 clamp, 13.6 uA in the slow corner), the same as on the 1-RX.
- F3a is needed at AVDD 3.0 V: R15 33 ohm alone puts the clock 0.126 V over AVDD + 0.3 V at 3V3D +2 % / 3V0 -2 %. With R15 68 ohm and R315 680 ohm the clock is 2.92 V, at least 0.26 V inside at +-2 %.
- OEB and PDWN stay FPGA-driven (your decision); the firmware drives all four low, so the pins sit at 0 V. Driven high, each BAT54C takes 4 to 8 mA from the U30 output at the supply extremes. Before configuration the pull-ups put OEB and PDWN high, so the ADC stays powered down until the firmware drives them low; discard the first 5 ms of samples after wake-up.
- Caveat: with DCS on, the clock of a powered-down channel must be stopped (`adi-ad9238-datasheet` p.18); both channels share /ADC_CLK, so power down both together or not at all.

## 4.6 Checks

{{table:checks.csv}}

## 4.7 Firmware summary

The LTC2292 ran multiplexed: one 12-bit bus, channel 1 on the rising and channel 2 on the falling edge. The AD9238 gives both channels together on two buses: `adc.vhd` captures both on one rising edge, and gets a new input `adc_data_a` on balls {{fact:port_a_balls}} (LVCMOS33, bank 35). Port B and the control pins keep their balls; twos complement stays (DFS on AVDD); the pipeline latency is 7 clocks and the output delay 2 to 6 ns (p.6). Confirm the channel order at bring-up with a tone on one channel. The firmware repository is read only here; `docs/firmware-adc-change.md` describes the change and the constraint lines.

## 4.8 Hand-off for par-18

{{table:handoff.csv}}

# 5. Open decisions for the user

{{table:decisions.csv}}

# 6. Checks and reproduction

The one command that rebuilds this report is `./run tools/build_report.py analysis/20_adc_2rx_apply`; the runbook with each model step, its command and its test is `analysis/20_adc_2rx_apply/README.md`.

# 7. Sources

`adi-ad9238-datasheet` (Rev. D, p.4, p.5, p.6, p.7, p.8, p.9, p.14, p.15, p.16, p.18, p.19, p.23, p.45), `richtek-rt9013-datasheet` (p.2, p.3, p.4, p.5, p.7, p.8), `ti-lp5907-datasheet` (p.5, p.10), `ti-tlv755p-datasheet` (p.5), `ti-lmr51420-datasheet` (p.5, p.18), `amd-ds181-artix7-datasheet` (p.3), `nexperia-bat54-datasheet`, the records `parts/adc2rx_changes.csv`, `docs/firmware-adc-change.md`, `docs/board-changes.md`, `checks/baseline.json`, and the stored results `sim/thermal.json`, `sim/psrr.json`, `sim/powerup.json`. Graph readings are named where they appear.
