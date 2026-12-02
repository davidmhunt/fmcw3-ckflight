---
title: "1-RX power-up and power-down order for the ADC and the FPGA, with the chosen fixes F1c, F1d, F3a and F4e"
---

# 1. Question and result

On the 1-RX board (`kicad-1rx/` with the rx1-02 changes) do the AD9237 pins with an AVDD + 0.3 V limit (VIN+, VIN-, CLK,
PDWN; `adi-ad9237-datasheet` p.7) pass current into their clamp diodes while the rails come up and go down? Does CLK stay
inside its limit in steady state at 20, 30 and 40 MSPS? Does the FPGA come up in the DS181 order by design? This is
asked with the four fixes you chose on 2026-12-01 and part models fitted to their datasheets. Nothing under `kicad/` or
`kicad-1rx/` was written; the board is read headless. The 2026-11-25 run (no fix) stays in `sim/powerup.json` as the
"before"; the step 4 run with F1c, F3a and F4e stays in `sim/chosen.json` as "F1c only"; the run with F1d is `sim/chosen_f1d.json`.

The chosen fixes:

- **F1c**: TI TPS3808G09DBVR (SOT-23-6, LCSC C24584) on 1V0: SENSE on 1V0 (threshold 0.84 V), open-drain RESET on the U23
  EN node (R996 10k to 3V0 is the pull-up), VDD from 3V8, MR and CT open (20 ms delay). U23 starts only after 1V0,
  U25 follows on the U23 power-good. Both boards (the 2-RX through par-12).
- **F1d** (added after the step 4 A6 result): TI TPS3808G18DBVR (SOT-23-6, LCSC C129330, U51) on 1V8: SENSE on 1V8 (threshold {{fact:g18_vit}} V,
  {{fact:g18_vit_lo}} to {{fact:g18_vit_hi}} V over the sheet's accuracy), open-drain RESET on the U25 EN node (the U23 power-good node; R104 10k to 3V8 is the pull-up), VDD from 3V8, MR and CT open
  (20 ms delay). It holds U25 off from VDD 0.8 V until 1V8 is up, so 3V3D (VCCO) follows 1V8 (VCCAUX) even when the LD39200 power-good cannot pull low at low VIN (A6). Both boards (the 2-RX through par-12).
- **F3a**: R15 33 ohm becomes 68 ohm and a new 680 ohm 0402 (R997) goes from the CLK node to GND.
- **F4e**: two Nexperia BAT54C,215 (common cathode SOT-23, LCSC C37704): D8 with its anodes on VIN+ and VIN-, D9 on CLK
  and PDWN, both cathodes on 3V0 at the AD9237 AVDD decoupling.
- FPGA power-off order: accepted as is (DS181 p.8 gives it for minimum current and 3-stated I/O, not as a damage limit).

**Result.**

- **Power-up passes** in all {{fact:n_main}} main cases (8 power corners, mixer IF at zero and full scale, two U39 models). No pin is over
  AVDD + 0.3 V; the closest is {{fact:up_worst_pin}} at {{fact:up_over_worst}} V (before: CLK and PDWN at {{fact:b_up_over_clk}} V, resting on an assumption about the LD39200
  power-good). The AD9237 clamp current at power-up is at most {{fact:up_clamp_na_pdwn}} nA.
- **12 V removal passes the clamp-current mark** in every run except those of the weak BAT54C with the strong AD9237 clamp (next item): at most {{fact:adc_clamp_max_na_all}} nA into the AD9237 clamps of the main set
  against the 10 uA input current of `adi-ad9237-datasheet` p.4 (before: {{fact:b_dn_ma_vinp}} mA on VIN, {{fact:b_dn_ma_clk}} mA on CLK, {{fact:b_dn_ma_pdwn}} mA on PDWN). The BAT54C take up to
  {{fact:bat_ti_D9A}} mA (D9A) and {{fact:bat_ti_D8A}} mA (D8A) for up to {{fact:dn_over_ms}} ms, under a tenth of their 200 mA rating. With the TI U39 model the pins still sit up to {{fact:dn_over_worst_ti}} V
  over AVDD + 0.3 V for that time (the diode drop); with a one-way U39 output none is over ({{fact:dn_over_worst_ns}} V).
- **The one set that does not pass** is the weak BAT54C (Table 7 VF maximum) with the AD9237 clamp at its strong end: {{fact:wcs_vin_ua}} uA into VIN and {{fact:wcs_clk_ua}} uA
  into CLK with the TI U39 ({{fact:wcs_ns_vin_ua}} and {{fact:wcs_ns_clk_ua}} uA with a one-way U39). It rests on two assumptions at once (A1, A9); the sheet gives no AD9237 clamp.
- **CLK in steady state passes** at 20, 30 and 40 MSPS: {{fact:clk_nom_hi}} V nominal, {{fact:clk_hi2_hi}} V at the sheets' +/-2 % and {{fact:clk_hi5_hi}} V at an assumed +/-5 %, all under
  3V0 + 0.3 V ({{fact:clk_max_over_all}} V at most). The shortest pulse is {{fact:clk_min_pw_40}} ns at 40 MSPS against 8.8 ns.
- **The clock path does not matter for IF up to 1 MHz** at any clock-net noise up to 10 mV rms. It starts to matter above about {{fact:f01_10mv}} MHz with 10 mV rms on the clock
  net, {{fact:f01_5mv}} MHz with 5 mV and {{fact:f01_1mv}} MHz with 1 mV (0.1 dB lost); the oscillator and buffer alone matter only above {{fact:f01_src}} MHz.
- **FPGA power-up order is held by design** with F1c and F1d in every main case and every A6 case (the {{fact:n_runs_f1d}} runs of `sim/chosen_f1d.json`): 1V8 follows 1V0 by {{fact:m_on-VCCINT-VCCAUX}} ms, 3V3D follows 1V8 by {{fact:m_on-VCCAUX-VCCO}} ms (F1c only: {{fact:m4_on-VCCAUX-VCCO}} ms) and 1V0 by {{fact:m_on-VCCINT-VCCO}} ms
  (before the fixes: {{fact:mb_on-VCCINT-VCCAUX}} and {{fact:mb_on-VCCINT-VCCO}} ms, timing only), also with both supervisors at either end of their sheet spread. VCCO - VCCAUX peaks at {{fact:f1d_vm_all}} V in every F1d run against 2.625 V.
  **A6 is covered**: if the LD39200 power-good pulls low only from VIN 2.0 or 2.8 V (the sheet states nothing below 1.25 V), 3V3D (VCCO) with F1c only started at {{fact:a6_vcco_start}} ms, before 1V0 and 1V8, and VCCO - VCCAUX reached {{fact:a6_vm_28}} V ({{fact:a6_vm_margin}} V under the limit); with F1d it
  starts at {{fact:f1d_a6_vcco_start}} ms, after 1V0 ({{fact:f1d_a6_vccint_vit}} ms) and 1V8 ({{fact:f1d_a6_vccaux_start}} ms), and VCCO - VCCAUX stays at {{fact:f1d_a6_vm}} V. Power-up pins with F1d: the same as step 4 to {{fact:f1d_up_same_mv}} mV, CLK peak {{fact:f1d_up_clk_peak}} V, PDWN {{fact:f1d_up_pdwn_peak}} V, no AD9237 clamp current above {{fact:f1d_up_clamp_all_na}} nA in any F1d run.
  Power-off: {{fact:n_off_hold}} of {{fact:n_off}} rows hold; the DS181 recommendation fails for 1V8 and 3V3D against 1V0 and is accepted by you.
- **Supervisor spots (pick one per supervisor, section 6b and 14)**: bottom side with no change of the board (U50 {{fact:SUP1_bottom_dist}} mm from U23 pin 6, U51 {{fact:U51_bottom_dist}} mm from U25 pin 5), or the top side. On the top side a near spot needs the top edge moved up: **{{fact:sw_U50_min_ext_best}} mm** (the smallest tested) gives U50
  a spot {{fact:sw_U50_1_dist}} mm from U23 pin 6; with no move U50 has only a far spot ({{fact:sw_U50_0_dist}} mm). U51 likewise has only a far spot at 0 mm ({{fact:sw_U51_0_dist}} mm, the same place) and **{{fact:sw_U51_min_ext_best}} mm** gives it a near spot {{fact:sw_U51_1_dist}} mm from U25 pin 5. {{fact:pair_short}}
- **Open**: the weak-diode and strong-clamp combination above; the PDWN low level at a 125 C diode ({{fact:pdwn_low_125}} V against 0.8 V; {{fact:pdwn_low_85}} V at 85 C); the supervisor spots (your pick);
  the fast-corner 1V8 and 3V3D ramps are under the 0.2 ms of DS181 Table 7; the U25 EN node reaches {{fact:f1d_en_peak_hi}} V for under 1 ms while 3V8 rises, between the LD39200 EN levels 0.5 V and 1.2 V (A16).

# 2. Facts from the datasheets

Every number has its manifest id and PDF page; the simulation uses nothing else except the assumptions of section 5.

- **AD9237** (`adi-ad9237-datasheet`): VIN+, VIN-, CLK and PDWN are AGND - 0.3 V to AVDD + 0.3 V absolute maximum (p.7; AVDD is
  3V0, so the ceiling is 3.3 V at 3.0 V). Figures 4 and 7 (p.10): the VIN diodes to AVDD and ground sit at the pin; the CLK and PDWN
  diode pair sits at the pin ahead of a 375 ohm resistor. The sheet states no clamp current or latch-up rating (text search of
  the whole sheet), so the pass mark is the 10 uA logic input current (p.4 Table 2). Input capacitance 7 pF per VIN pin (p.3
  Table 1), 2 pF on logic inputs; VIL 0.8 V max, VIH 2.0 V min (p.4). Table 4 (p.5), AD9237BCP-40: clock period 25 ns min, pulse width high
  and low 8.8 ns min with DCS enabled, aperture jitter 0.5 ps rms. SNR 66.6 dBc typ at 19.6 MHz (p.4 Table 3). DCS: duty cycle retiming (p.19, Figure 17
  p.12); MODE at 2/3 AVDD enables DCS, twos complement (p.21 Table 10); jitter limit SNR = 20 log10(1 / (2 pi f tj)) (p.19).
- **LTC2292** (`adi-ltc2293-2292-2291-datasheet` p.5 note 3): inputs take more than 100 mA without latch-up; this is why the 2-RX board is
  the reference and the AD9237 is the case.
- **TPS3808G09** (`ti-tps3808-datasheet`): G09 threshold VIT 0.84 V (p.3 Table 4-1); accuracy -1.5 / +1.5 % over -40 to 125 C so 0.8274 to 0.8526 V, hysteresis 1 to 2.5 %
  of VIT, VPOR 0.8 V max, VDD 1.7 to 6.5 V (p.6); CT open gives 12 / 20 / 28 ms, SENSE to RESET 20 us (p.7 Table 6.6); SOT-23-6 pinout 1 RESET, 2 GND, 3 MR, 4 CT,
  5 SENSE, 6 VDD, MR has an internal 90 kohm pull-up, RESET pull-up 10 kohm to 1 Mohm (p.4 Figure 5-1, Table 5-1); RESET current 0.0003 to 5 mA (p.5).
- **BAT54C** (`nexperia-bat54-datasheet`): VF max 240 mV at 0.1 mA, 320 mV at 1 mA, 400 mV at 10 mA, 500 mV at 30 mA, 800 mV at 100 mA, IR max 2 uA at 25 V, Cd max 10 pF at 1 V
  (p.1 Table 1, p.3 Table 7); IF 200 mA, IFRM 300 mA (p.2 Table 5); typical curves of IF against VF at 25, 85 and 125 C (p.3 Figure 1), IR against VR (p.3 Figure 2) and Cd
  against VR (p.4 Figure 3), read from the plots; common cathode pinout 1 A1, 2 A2, 3 K1 K2 (p.1 Table 2). The sheet gives no SPICE model.
- **LP5907** (`ti-lp5907-datasheet`), U39 3V0: output tolerance -2 to +2 % (p.5), turn-on time 80 typ / 150 max us, EN high 1.2 V min, low 0.4 V max (p.6); an internal 230 ohm
  output pull-down acts only while EN is low (p.3). U39 IN and EN are both on 3V8, so the pull-down switches on only after 3V8 is under about 0.4 V: it does not help in the first
  millisecond, where the clamp currents occur. This is why both U39 modes are cases (A9).
- **LD39200** (`st-ld39200-datasheet`), U23, U24, U25: accuracy -2 to +2 % over -40 to 125 C (p.7), EN high 1.2 V min, low 0.5 V max (p.7, p.8), PG rising 0.92 x VOUT, falling
  0.8 x VOUT, open drain (p.7, p.8), start-up plots p.13 Figures 21 to 24. ST publishes no model.
- **LMR51420** (`ti-lmr51420-datasheet`), U17 (1V0), U18 (3V8), U19 (5V6): EN rising 1.1 / 1.227 / 1.36 V, VIN UVLO rising 3.89 typ / 4.5 max, soft start 3.2 / 4.0 / 5.4 ms (p.5); no
  power-good (p.3). All three have EN and VIN on 12 V.
- **XC7A100T** (`amd-ds181-artix7-datasheet`): power-on order VCCINT, VCCBRAM, VCCAUX, VCCO and power-off in reverse, for minimum current and 3-stated I/O (p.8); VCCO - VCCAUX not above 2.625 V
  for longer than TVCCO2VCCAUX, 300 ms at 125 C (p.8, p.9); ramp GND to 90 % in 0.2 to 50 ms (p.9 Table 7); pad pull-up 90 to 330 uA at VCCO 3.3 V (p.3).
  VCCINT and VCCBRAM are 1V0 (U17), VCCAUX and VCCADC 1V8 (U23), VCCO 3V3D (U25).
- **PL133-37** (`microchip-pl133-37-datasheet`) U6: VOH 2.4 V min at -12 mA, IOSD 12 mA, rise and fall 2 ns typ and 3 ns max at 15 pF, duty 45 / 50 / 55 % (p.3); output impedance 20 ohm
  typical (p.2); additive phase jitter 70 fs at 26 MHz, 80 fs at 100 MHz (p.4).
- **Y2 Epson TG2520SMN** (`epson-tg2520smn-datasheet`): 40 MHz (p.1), symmetry 40 / 50 / 60 % (p.5), phase noise chart at 40 MHz (p.11); the sheet states no rms jitter.
- Bypass capacitors (`kicad-1rx/` netlist with the rx1-02 changes): 3V0 12.4 uF with C994, 3V3A 10.87 uF, 1V8 68.75 uF, 3V3D 82.57 uF with C995, 1V0 178.28 uF, 3V8 80 uF, 5V6 50 uF, 12 V 51 uF.
  R97 and R99 49.9 ohm, C163 to C165 100 pF, R992 10k in PDWN, R991/R990 and MODE divider R91 5.1k / R92 12k from 3V0.

# 3. What the ADC and the FPGA need

Each requirement, where it comes from, whether it is a damage limit or a recommendation, what holds it, and the result with the chosen set.

**ADC (AD9237):**

{{fact:md_adc_needs}}

**FPGA (XC7A100T):**

{{fact:md_fpga_needs}}

# 4. Power tree and rail order

![Power tree](build/power_tree.png)

The 12 V regulators U17 (1V0), U18 (3V8), U19 (5V6) and U21 start together. Four links set an order: 3V0 from U39 enables U24 (3V3A) and U23 (1V8) through R993 and R996; the U23
power-good enables U25 (3V3D); with F1c the supervisor U50 holds the U23 EN node low until 1V0 is above 0.84 V; and with F1d the supervisor U51 holds the U25 EN node (the U23 power-good node) low until 1V8 is above {{fact:g18_vit}} V. Nothing orders the rails at power-off.

**Power-up, step by step** (times from the {{fact:n_main}} main cases of `sim/chosen_f1d.json`):

1. 12 V rises. U17, U18 and U19 start together at {{fact:1V0_start}} ms and reach 90 % at {{fact:1V0_up90}} ms. U50 and U51 have VDD from 3V8 and hold the U23 and U25 EN nodes low (RESET is low from VDD 0.8 V).
2. U39 follows 3V8: 3V0 reaches 90 % at {{fact:3V0_up90}} ms and passes the EN level at {{fact:t_en_min}} to {{fact:t_en_max}} ms. U24 (3V3A) starts {{fact:start_3v3a_after_3v0}} ms after 3V0 starts and reaches 90 % at {{fact:3V3A_up90}} ms.
3. 1V0 passes 0.84 V at {{fact:t_1v0vit_min}} to {{fact:t_1v0vit_max}} ms; U50 releases the U23 EN node {{fact:tps_td_min}} to {{fact:tps_td_max}} ms later: U23 starts at {{fact:t_u23_min}} to {{fact:t_u23_max}} ms and reaches 90 % at {{fact:1V8_up90}} ms.
4. 1V8 passes {{fact:g18_vit}} V (plus hysteresis) at {{fact:t_1v8vit_min}} to {{fact:t_1v8vit_max}} ms; U51 releases the U25 EN node ({{fact:t_u25_rel}} ms later, CT open) at {{fact:t_u25_min}} to {{fact:t_u25_max}} ms. U25 starts and 3V3D reaches 90 % at {{fact:3V3D_up90}} ms,
   {{fact:m_on-VCCAUX-VCCO}} ms after 1V8 (F1c only: 3V3D at {{fact:s4_3V3D_up90}} ms, {{fact:m4_on-VCCAUX-VCCO}} ms after 1V8).

![Power-up timeline](build/timeline_up.png)

**Power-down at 12 V removal, step by step** (removal at {{fact:t_off}} ms):

1. 12 V falls at once and the bucks stop at their input UVLO; every LDO loses its input. No enable or power-good can set an off order, because it acts after its source rail has fallen.
2. Each rail falls through its own stored charge into its load. Time to 10 % after removal: 3V0 {{fact:fall10_ti_3V0}} ms with the TI U39 model or {{fact:fall10_ns_3V0}} ms with a one-way U39, 3V3A {{fact:3V3A_fall10}} ms (over all cases), 1V0 {{fact:1V0_fall10}} ms,
   1V8 {{fact:1V8_fall10}} ms, 3V3D {{fact:3V3D_fall10}} ms.
3. U50 pulls the U23 EN node low {{fact:t_u23off_min}} ms after removal, when 1V0 is under 0.84 V; U51 pulls the U25 EN node low {{fact:t_u25off}} ms after removal, when 1V8 is under its threshold (the F1d run, removal at {{fact:t_off_f1d}} ms).
4. VIN, CLK and PDWN follow 3V0 down; the pins sit above AVDD + 0.3 V for up to {{fact:dn_over_ms}} ms and the BAT54C take the current.

![Power-down timeline](build/timeline_down.png)

**Order tables.** Margin is the later rail's 90 % time minus the earlier rail's over the 8 power corners x 2 IF levels x 2 U39 modes; "ends" are the four combinations of U50 and U51 each at its
early (VIT -1.5 %, td 12 ms) or late (VIT +1.5 %, hysteresis 2.5 %, td 28 ms) end. Before is the 2026-11-25 run; "F1c only" is the step 4 run. Design means an enable or power-good chain forces it; a
chain from 3V0 forces the start of 3V3A, 1V8 and 3V3D but not the 90 % time.

Power-up:

{{fact:md_order_on}}

Power-off (sudden 12 V removal):

{{fact:md_order_off}}

An enable or power-good chain acts only after its source has fallen below its low threshold, so it cannot make the dependent rail fall first, and every LDO runs from 3V8. The off orders are
set by each rail's stored charge against its load. The ADC rows hold by {{fact:adc_off_min}} to {{fact:adc_off_max}} ms, but the ADC pins are protected by the clamps (F4e), not by the order. The two FPGA rows that fail are the
DS181 recommendation for minimum current and 3-stated I/O; you accepted the power-off order as it is (2026-12-01).

FPGA ramps against DS181 Table 7:

{{fact:md_ramps}}

# 5. Simulation and assumptions

LTspice transient through `./run --sim` (`powerup_sim.py`; the chosen set by `chosen_sim.py`, results in `sim/chosen.json`, and with F1d by `chosen_sim.py --f1d`, `sim/chosen_f1d.json`, {{fact:n_runs_f1d}} runs and {{fact:n_checks_f1d_ok}} of {{fact:n_checks_f1d}} sanity checks; the report rebuilds from the JSON without the
simulator): bucks U17, U18, U19 behavioural (the TI model is encrypted) with their UVLO and soft start; U39 the TI LP5907-3.0 model on file; U23, U24, U25 LD39200
behavioural (start-up fitted to Figure 23, scaled to 0.1 and 0.3 ms); U45 the LT6231 subcircuit; U6 a 3.3 V CMOS source on 3V3D through R15; each AD9237 pin as its
capacitance with clamp diodes to AVDD and AGND. With the chosen set: **U50** a TPS3808 subcircuit (RESET falls when SENSE is under VIT, released td after SENSE passes VIT + VHYS,
SENSE to RESET 20 us, driven only while VDD is at least VPOR 0.8 V, 750 ohm low-side), **R15 68 ohm and R997 680 ohm**, and **D8, D9** BAT54C models fitted to the Nexperia curves
(`bat54c.py`): typical {{fact:bat_fit_typ}} mV rms against Figure 1 at 25 C, weak {{fact:bat_fit_weak}} mV rms against Table 7, strong (125 C) {{fact:bat_fit_strong}} mV rms; capacitance from Figure 3 within {{fact:bat_cap_max}} pF up to 5 V.
{{fact:n_runs}} LTspice runs; {{fact:n_checks_ch_ok}} of {{fact:n_checks_ch}} sanity checks pass (rails settle at their set voltage, the U23 release is td after 1V0 passes VIT, no simulator warning, no pin dips below ground by more than 50 mV).
The clock runs (`clock_sim.py`, {{fact:clk_n_runs}} runs, {{fact:clk_n_checks}} sanity checks) toggle CLK at 20, 30 and 40 MSPS.

The sets: the main set (8 power corners x IF zero and full scale x U39 TI model and one-way), the TPS3808 at its early and late ends, the BAT54C weak, weak with the strong AD9237 clamp, and
strong, and the VPGMIN sweep (A6). With F1d (**U51**, a second TPS3808 subcircuit as U50: G18 VIT {{fact:g18_vit}} V +/-1.5 %, hysteresis 1 to 2.5 %, RESET low from VPOR 0.8 V, CT-open delay 12 / 20 / 28 ms, SENSE on 1V8, RESET on the U25 EN node with R104 10k to 3V8): the main set again, the four combinations of U50 and U51
at their early and late ends (8 corners, IF full scale, both U39 modes), and the VPGMIN sweep (1.25, 2.0, 2.8 V, BAT54C typical, weak, weak with a strong clamp). The BAT54C, removal-diode and clock results of steps 4 and 5 are not rerun; the F1d run removes 12 V at {{fact:t_off_f1d}} ms and puts at most {{fact:f1d_dn_clamp_na}} nA into the AD9237 clamps at removal (step 4: {{fact:adc_clamp_max_na_all}} nA over the main set).

Assumptions, each stated and swept or a datasheet corner:

{{fact:md_assumptions}}

# 6. F1c: the supervisor on 1V0

TPS3808G09DBVR, SOT-23-6, LCSC C24584 (JLC library type Extended, 558 in stock in the database read on 2026-12-01). SENSE on 1V0, VDD from 3V8, open-drain RESET on the U23 EN node (R996 10k to 3V0
is the pull-up, the sheet allows 10 kohm to 1 Mohm), MR and CT open. The simulated U23 EN release is td + 0.02 ms after 1V0 passes VIT + VHYS in every run.

![F1c: power-up and removal, fast and slow corner](build/f1c_result.png)

**Result.** With F1c (the step 4 run, `sim/chosen.json`) the FPGA power-up order is held by design in the main set (the LD39200 power-good as assumed; the A6 case was the exception, now covered by F1d, section 6b): the 1V8 90 % point follows 1V0's by {{fact:m4_on-VCCINT-VCCAUX}} ms and 3V3D's by {{fact:m4_on-VCCINT-VCCO}} ms; 3V0 stays ahead of 1V8 and 3V3D
by {{fact:m4_on-3V0-1V8}} and {{fact:m4_on-3V0-3V3D}} ms. With F1d added the 1V8 margin is the same ({{fact:m_on-VCCINT-VCCAUX}} ms; with both supervisors at their ends {{fact:mt_on-VCCINT-VCCAUX}} ms). VCCO - VCCAUX peaks at {{fact:vcco_vccaux_max}} V. No pin result depends on the TPS3808 end: the pins are within 1 mV across `main`, `tps_early` and `tps_late`.

**Placement options** (`chosen_space.py`; the part's courtyard clear of every courtyard on its side, pads clear of every pad, track, via and non-GND pour; each pad routed with the grid
router of `analysis/11_board_1rx/route_space.py`; placement and routing stay yours):

![Option 1, bottom side](build/sup_place_bottom.png)

![Option 2, top side](build/sup_place_top.png)

The search keeps every pad inside the board outline (read headless) by a set clearance. Option 1 (bottom side, 7.7 mm from U23 pin 6): room found and every pad routes, longest route {{fact:SUP1_bottom_len}} mm, {{fact:SUP1_bottom_vias}} vias in total, pads {{fact:edge_SUP1_bottom}} mm from the board edge.
Top side, up to 30 mm from U23 pin 6: **no spot with the pads 1.0 mm from the board edge** ({{fact:edge_SUP1_top}}). The first search did not check the outline and returned a spot 0.01 mm from the edge; that spot is dropped. With the clearance
relaxed to 0.5 mm the top side has one spot (option 2): {{fact:SUP1_top_edge05_dist}} mm from U23 pin 6, pads {{fact:edge_SUP1_top_edge05}} mm from the edge, every pad routes, longest route {{fact:SUP1_top_edge05_len}} mm, {{fact:SUP1_top_edge05_vias}} vias in total. The EN and SENSE lines are DC, so route length does not matter electrically.

Supervisor options in JLC stock (database read 2026-12-01, as recorded in the Rev A mockup):

{{fact:md_sup_options}}

The top-edge search and the pick-one options for U50 and U51 are in section 6b. **Open.** (a) The supervisor spot (section 6b). (b) 1V8 and 3V3D ramp GND to 90 % in {{fact:ramp_1v8}} and {{fact:ramp_3v3d}} ms at the fast LDO corner, under the 0.2 ms minimum of DS181 Table 7; 1V8 was so before and 3V3D is new
with F1c ({{fact:ramp_3v3d_before}} ms before: it now starts on a settled 3V8). The fast reading of Figure 23 is 0.10 ms, the fit gives 0.18 ms. No fix is proposed; the bench should read the ramps. (c) The 2-RX
supervisor comes with par-12.

# 6b. F1d: the supervisor on 1V8

**Part and why.** U51 is a TPS3808G18DBVR, SOT-23-6, LCSC C129330 (JLC library type Extended, 7,723 in stock in the database read on 2026-12-01). SENSE on 1V8 (G18 threshold {{fact:g18_vit}} V, {{fact:g18_vit_lo}} to {{fact:g18_vit_hi}} V at the -1.5 / +1.5 % accuracy, `ti-tps3808-datasheet` p.3 Table 4-1 and p.6),
VDD from 3V8, open-drain RESET on the U25 EN node (the net `Net-(U23-PG)`: R104 10k to 3V8 is the pull-up, shared with the U23 power-good; the sheet allows 10 kohm to 1 Mohm), MR and CT open (CT open gives 20 ms, 12 to 28 ms, p.7 Table 6.6). RESET is low from VDD 0.8 V (VPOR, p.6),
so U25 is held off until 1V8 is above the threshold, whatever the LD39200 power-good does. **Why**: the step 4 A6 case. The LD39200 sheet states nothing about PG below VIN 1.25 V; if PG pulls low only from VIN 2.0 or 2.8 V, U25 followed its EN (R104 to 3V8) and 3V3D (VCCO) started at {{fact:a6_vcco_start}} ms, before 1V0 passes 0.84 V and before 1V8 starts,
with VCCO - VCCAUX up to {{fact:a6_vm_28}} V ({{fact:a6_vm_margin}} V under the 2.625 V limit). Records: `parts/rx1_changes.csv` rx1-103, `parts/final_parts.csv` U51, `docs/board-changes.md`. Both boards (the 2-RX through par-12).

![F1d: power-up, fast and slow corner, and the A6 sweep against step 4](build/f1d_result.png)

**Result against step 4** ({{fact:n_runs_f1d}} LTspice runs, {{fact:n_checks_f1d_ok}} of {{fact:n_checks_f1d}} sanity checks; `chosen_sim.py --f1d`):

{{fact:md_f1d_vs_step4}}

- U51 releases the U25 EN node {{fact:t_u25_rel}} ms after 1V8 passes its threshold plus hysteresis (CT open, td 20 ms); with both supervisors at their ends ({{fact:f1d_n_ends}} runs) the release spans {{fact:f1d_ends_u25_min}} to {{fact:f1d_ends_u25_max}} ms and 3V3D reaches 90 % by {{fact:f1d_ends_3v3d_up90_max}} ms at the latest. Every power-up order holds in all of them (1V8 before 3V3D {{fact:f1d_ends_m_vccaux_vcco}} ms).
- Pins at power-up: unchanged from step 4 to {{fact:f1d_up_same_mv}} mV (CLK peak {{fact:f1d_up_clk_peak}} V, PDWN {{fact:f1d_up_pdwn_peak}} V, VIN {{fact:f1d_up_vin_peak}} V); the AD9237 clamp current is at most {{fact:f1d_up_clamp_all_na}} nA at power-up in every F1d run, ends and A6 sweep included, against the 10 uA mark. With F1c only the A6 runs that pair the weak BAT54C with a strong clamp let up to {{fact:s4_a6_up_clamp_ua}} uA into the AD9237 at power-up (sets: {{fact:s4_a6_up_clamp_set}}); F1d takes that away with the early 3V3D.
- Power-down: the rows are those of step 4. U50 late with U51 gives a worst margin of {{fact:f1d_off_vccovccaux_worst_us}} us on 3V3D off before 1V8 (step 4, U50 late: {{fact:s4_off_vccovccaux_worst_us}} us): a tie, not a new order.
- Ramps (DS181 Table 7): the 1V8 and 3V3D ramps are those of the LD39200 start-up, 0.10 to 0.30 ms, as before (the fast corner under 0.2 ms, section 6).

**A6 with F1d**, the same sweep as step 4 (VPGMIN 1.25, 2.0 and 2.8 V on two corners, three diode and clamp sets; {{fact:f1d_a6_n}} runs):

{{fact:md_vpgmin_f1d}}

In all {{fact:f1d_a6_n}} runs 3V3D starts after 1V0 and 1V8 and the DS181 order holds ({{fact:f1d_a6_n_up_ok}} of {{fact:f1d_a6_n}} runs have no clamp current above 10 uA at power-up; the {{fact:f1d_a6_n_ok}} that pass in all phases are all but the weak-diode, strong-clamp runs at removal, the case of section 8). CLK is {{fact:f1d_a6_clk_over}} V and PDWN {{fact:f1d_a6_pdwn_over}} V
against AVDD + 0.3 V at power-up (CLK was {{fact:vpg20_clk_over}} V over at VPGMIN 2.0 V with F1c only). A6 moves from open to covered. The U25 EN node still follows 3V8 until U51's VDD passes VPOR 0.8 V: it peaks at {{fact:f1d_en_peak_lo}} to {{fact:f1d_en_peak_hi}} V for under 1 ms (F1c only: {{fact:s4_en_peak_lo}} to {{fact:s4_en_peak_hi}} V),
between the LD39200 EN low maximum 0.5 V and high minimum 1.2 V (`st-ld39200-datasheet` p.7); the model switches at 1.2 V and U25 starts in no run, but the sheet states no response between the levels (A16).

Every F1d main case, release times and order:

{{fact:md_cases_f1d}}

**Where U51 can go** (`chosen_space.py`, as for U50; placement and routing stay yours). Bottom side, within 12 mm of U25 pin 5: room found at ({{fact:U51_bottom_dist}} mm from the anchor), every pad routes, longest route {{fact:U51_bottom_len}} mm, {{fact:U51_bottom_vias}} vias in all, pads {{fact:edge_U51_bottom}} mm from the board edge.
Top side, within 30 mm, pads 1.0 mm from the edge: {{fact:edge_U51_top}}. With the pads 0.5 mm inside, one spot {{fact:U51_top_edge05_dist}} mm from U25 pin 5, longest route {{fact:U51_top_edge05_len}} mm, {{fact:U51_top_edge05_vias}} vias (the far spot of the top-edge search below, with pads and courtyard 0.3 mm inside: {{fact:sw_U51_0_dist}} mm).

![U51, bottom side](build/u51_place_bottom.png)

![U51, top side, pads 0.5 mm from the edge](build/u51_place_top.png)

**Top-edge search for U50 and U51** (the top edge, today the line y = 66.8 mm, moved up 0, 1, 2 and 3 mm in the computed outline only; pads and courtyard at least 0.3 mm inside Edge.Cuts; the board file is not changed):

{{fact:md_place_edge}}

- **U50** (F1c): at 0 mm only the far spot ({{fact:sw_U50_0_dist}} mm from U23 pin 6, route {{fact:sw_U50_0_len}} mm, {{fact:sw_U50_0_vias}} vias). The smallest tested extension that gives a near spot is **{{fact:sw_U50_min_ext_best}} mm**: ({{fact:sw_U50_1_x}}, {{fact:sw_U50_1_y}}) rot {{fact:sw_U50_1_rot}}, {{fact:sw_U50_1_dist}} mm from U23 pin 6, longest route {{fact:sw_U50_1_len}} mm, {{fact:sw_U50_1_vias}} via; its pads sit within today's outline and its courtyard needs the 0.3 mm. The same spot at 2 and 3 mm (pad clearance {{fact:sw_U50_2_edge}} and {{fact:sw_U50_3_edge}} mm).
- **U51** (F1d): at 0 mm only the far spot ({{fact:sw_U51_0_dist}} mm from U25 pin 5, route {{fact:sw_U51_0_len}} mm, {{fact:sw_U51_0_vias}} vias), the same place as the far spot of U50. The smallest tested extension that gives a near spot is **{{fact:sw_U51_min_ext_best}} mm**: ({{fact:sw_U51_1_x}}, {{fact:sw_U51_1_y}}) rot {{fact:sw_U51_1_rot}}, {{fact:sw_U51_1_dist}} mm from U25 pin 5, longest route {{fact:sw_U51_1_len}} mm, {{fact:sw_U51_1_vias}} vias. The same spot at 2 and 3 mm.
- **Search grid**: both supervisors are searched on one board-fixed 0.05 mm grid. The first run used a 0.1 mm grid anchored at each part's own pad; U51's grid stepped over the far spot, whose window at the edge is about 0.05 mm wide, and reported none at 0 mm (corrected after the review).
- **Both at once**: the far spots at 0 mm are one place and so are the near spots at 1 to 3 mm (the two parts cannot both take the same one). {{fact:pair_how_text}}

![U50 near spot with the top edge moved up 1 mm (dashed)](build/u50_place_ext1.png)

![U51 near spot with the top edge moved up 1 mm (dashed)](build/u51_place_ext1.png)

**Pick one per supervisor** (the options in one table; the extension is the move of the top edge, today's outline otherwise):

{{fact:md_sup_pick}}

**Open.** (a) The supervisor spots: your pick of A, B or C for each. (b) The U25 EN node peaks at {{fact:f1d_en_peak_hi}} V for under 1 ms while 3V8 rises (A16); the bench should look at U25 EN and 3V3D in the first millisecond. (c) The 2-RX supervisors come with par-12.

# 7. F3a: the CLK divider

R15 33 ohm becomes 68 ohm 0402 (C25131) and a new R997 680 ohm 0402 (C25130) goes from the CLK node to GND at the pin; 3.3 V over R15, R997 and the 20 ohm U6 output is 4.3 mA against IOSD 12 mA.

![F3a: R997 at R15 pad 1](build/f3a_place.png)

R997 sits 1.0 mm from R15 pad 1 on the top side with a 1.0 mm route on L1, {{fact:edge_R_CLK}} mm from the board edge. The AD9237 CLK pin is not on `kicad-1rx/` until rx1-03, so the spot is taken at R15 pad 1 (the net `/ADC_CLK`).

![CLK high level and pulse width](build/clk_ss.png)

CLK high level, 40 MSPS, 2 ns U6 edge: today (R15 33 ohm) {{fact:clk_before_nom_over}} V nominal (on the limit), {{fact:clk_before_hi2_over}} V over at 3V3D +2 % and 3V0 -2 %, {{fact:clk_before_hi5_over}} V over at +/-5 % ({{fact:clk_before_hi5_ua}} uA peak and {{fact:clk_before_hi5_mean}} uA mean into the AD9237
clamp, a hundred times its 10 uA). With F3a: {{fact:clk_nom_hi}} V nominal ({{fact:clk_nom_margin}} V), {{fact:clk_f3a_hi2_hi}} V at 2 % ({{fact:clk_f3a_hi2_over}} V), {{fact:clk_f3a_hi5_hi}} V at 5 % ({{fact:clk_f3a_hi5_over}} V); with the BAT54C {{fact:clk_hi5_hi}} V at 5 % ({{fact:clk_hi5_margin}} V). Rise {{fact:clk_nom_rise}} ns, duty {{fact:clk_nom_duty}} % at 40 MSPS nominal.
R15 at 100 ohm alone did not lower the pin voltage in the 2026-11-25 run (it only limits the clamp current).

CLK at 20, 30 and 40 MSPS, F3a and the BAT54C D9A (typical), duty 50 %, 2 ns edge:

{{fact:md_clk_ss}}

The worst of every run of the chosen fix (supply nominal, +/-2 %, +/-5 %; U6 duty 45 / 50 / 55 %; U6 edge 1 / 2 / 3 ns; BAT54C typical, weak, strong):

{{fact:md_clk_ends}}

Pulse width against the AD9237 minimum (p.5 Table 4): at least {{fact:clk_min_pw_40}} ns at 40 MSPS ({{fact:clk_pw_45_40}} ns at U6 duty 45 %), {{fact:clk_min_pw_30}} ns at 30 and {{fact:clk_min_pw_20}} ns at 20 MSPS, against 8.8 ns; period 25 ns min is met at 40 MSPS.
The duty at the pin ranges {{fact:clk_duty_lo}} to {{fact:clk_duty_hi}} %. MODE sits at {{fact:mode_frac}} AVDD ({{fact:mode_lo}} to {{fact:mode_hi}} with 1 % resistors), the 2/3 AVDD level of Table 10: the DCS is on, so the duty cycle is covered by Figure 17 (nearly flat over 30 % of duty). The 8.8 ns holds down to a duty of
{{fact:pw_duty_window_40}} % at 40 MSPS, {{fact:pw_duty_window_30}} % at 30 and {{fact:pw_duty_window_20}} % at 20 MSPS at the pin; Y2's own symmetry is 40 / 50 / 60 % (`epson-tg2520smn-datasheet` p.5).

**Open.** The AD9237 sheet gives no CLK threshold: the runs use 1.4 V, the middle of VIL max 0.8 V and VIH min 2.0 V (A13); a 0.1 V shift moves an edge by {{fact:thr_shift_ns}} ns at the slowest slew ({{fact:slew_worst}} V/ns). The real U6 edge into the board trace is not on file (the runs cover 1 to 3 ns).

# 8. F4e: two BAT54C clamp VIN, CLK and PDWN to 3V0

D8 (anodes VIN+ and VIN-) and D9 (anodes CLK and PDWN), common-cathode SOT-23, cathodes on 3V0 at the AVDD decoupling. JLC library type Preferred, 396,613 in stock (database read 2026-12-01).

![F4e: D8 and D9 under U8](build/f4e_place.png)

D8 sits {{fact:edge_D_VIN}} mm and D9 {{fact:edge_D_CLK}} mm from the board edge on the bottom side under U8, the cathodes {{fact:cath_D_VIN}} mm ({{fact:cap_D_VIN}}) and {{fact:cath_D_CLK}} mm ({{fact:cap_D_CLK}}) from the 3V0 decoupling caps; all pads route. The AD9237 is not on `kicad-1rx/`
yet, so the pins are taken at the LTC2292 pads (A14).

![12 V removal with the chosen set, worst case](build/removal_chosen.png)

Worst case: {{fact:worst_dn_case}}. The AD9237 clamp current stays at nanoamps; the BAT54C carry up to {{fact:bat_ti_D8A}} mA (D8A, VIN+) and {{fact:bat_ti_D9A}} mA (D9A, CLK) with the TI U39 model ({{fact:bat_ns_D8A}} and {{fact:bat_ns_D9A}} mA with a one-way U39). The cause of the
VIN current before F4e was the 5V6 IF pull-up rail collapsing in 0.7 ms through C37 and C38 into the U45 inverting stages; that part is unchanged, the diodes now take it.

**Open.**

- Weak diode with a strong clamp: the BAT54C at its Table 7 VF maximum together with the AD9237 clamp at the strong end (A1) lets {{fact:wcs_vin_ua}} uA into VIN ({{fact:wcs_vin_us}} us above 10 uA) and {{fact:wcs_clk_ua}} uA into CLK ({{fact:wcs_clk_us}} us) at removal with the TI U39; with a one-way U39 {{fact:wcs_ns_vin_ua}} and {{fact:wcs_ns_clk_ua}} uA.
  Against {{fact:b_dn_ma_vinp}} and {{fact:b_dn_ma_clk}} mA before this is a factor of {{fact:wcs_ratio_vin}} (VIN) and {{fact:wcs_ratio_clk}} (CLK) less, but not zero. The weak diode alone (AD9237 clamp typical) gives {{fact:bw_dn_clk_na}} nA on CLK.
- PDWN low level: D9B's reverse current through R992 10k raises the low level the FPGA output can hold: {{fact:pdwn_low_25}} V at 25 C, {{fact:pdwn_low_85}} V at 85 C ({{fact:pdwn_low_85_ua}} uA), {{fact:pdwn_low_125}} V at 125 C ({{fact:pdwn_low_125_ua}} uA) against VIL 0.8 V max (`adi-ad9237-datasheet` p.4). The reverse
  currents are the typical curves of Figure 2 (the sheet gives only 2 uA at 25 V, 25 C maximum). For you: keep D9B on PDWN, lower R992, or take 85 C as the stated limit. Not a fix proposed here.
- IF path: each VIN pin gains the BAT54C capacitance (8 pF at 0 V, 10 pF max at 1 V) next to the 7 pF of the AD9237. The runs include it at 200 kHz full scale; no IF gain or settling figure was taken.
- Clock at +5 %: D9A conducts at the top of each pulse, {{fact:clk_diode_hi5_mean}} uA mean and {{fact:clk_diode_hi5_peak}} mA peak at 3V3D +5 % and 3V0 -5 %; at the weak end {{fact:clk_weak_mean_ua}} uA mean, {{fact:clk_weak_peak_ma}} mA peak; at the 125 C end {{fact:clk_strong_mean_ua}} uA of
  reverse and mean current, {{fact:clk_strong_peak_ma}} mA peak; all far under IF 200 mA.

# 9. Pins and clamp currents, before and after

Over = pin voltage minus (its AVDD at that instant + 0.3 V), worst over the cases; negative is inside the limit. Clamp = peak current into the AD9237 diodes; before in mA, after in nA; the pass mark is 10 uA.

{{fact:md_pins_after}}

Every case of the main set, each pin's peak voltage, its voltage over AVDD + 0.3 V and the current into its AD9237 clamps. Power-up:

{{fact:md_cases_up}}

12 V removal:

{{fact:md_cases_down}}

The current into each BAT54C diode in every case (the anode of D8A is VIN+, D8B VIN-, D9A CLK, D9B PDWN):

{{fact:md_cases_diodes}}

The sets, at the weak and strong ends of each model and the sweeps (worst over the runs of the set):

{{fact:md_sets}}

The same sets, pin by pin and diode by diode (worst over the runs of each set):

{{fact:md_sets_pins}}

A6: the PG behaviour of the LD39200 below VIN 1.25 V is not on its sheet. If PG pulls low only from VPGMIN 2.0 or 2.8 V, U25 follows its EN (R104 10k to 3V8) and, without F1d, 3V3D starts before 3V0. With F1c and F4e only (the step 4 run, `sim/chosen.json`); the same sweep with F1d is in section 6b:

{{fact:md_vpgmin}}

With F1c only, at VPGMIN 2.0 V CLK is {{fact:vpg20_clk_over}} V over at power-up with the typical BAT54C but no clamp current; VCCO - VCCAUX during that pulse peaks at {{fact:vpg_vm_max}} V, under 2.625 V (at VPGMIN 2.8 V it reaches {{fact:a6_vm_28}} V, {{fact:a6_vm_margin}} V under the limit: a thin margin). In that case the FPGA order also failed: 3V3D (VCCO) started at {{fact:a6_vcco_start}} ms, before 1V0 passes 0.84 V ({{fact:a6_vccint_vit}} ms; 90 % at {{fact:a6_vccint_up90}} ms) and before 1V8 starts ({{fact:a6_vccaux_start}} ms). DS181 p.8 gives the order as a recommendation for minimum current and 3-stated I/O, not as a damage limit. Before the fixes the same case was {{fact:vpgmin_2_up_over}} to {{fact:vpgmin_28_up_over}} V over. With F1c the 3V3D pulse is no
longer followed by 3V3D staying up: once 3V8 passes VPGMIN the U23 PG pulls low (U50 holds U23 off) and U25 stops until U50 releases U23. **With F1d this is closed**: U51 holds U25 off until 1V8 is up, 3V3D starts at {{fact:f1d_a6_vcco_start}} ms in every A6 run and VCCO - VCCAUX stays at {{fact:f1d_a6_vm}} V. The bench should still measure the PG level at low VIN.

# 10. Clock analysis: jitter

![Clock jitter against input frequency](build/jitter_snr.png)

SNR_jitter = -20 log10(2 pi f tj) (`adi-ad9237-datasheet` p.19). The AD9237 aperture jitter of 0.5 ps (p.5) alone allows {{fact:snr_ap_0p2}} dB at 0.2 MHz, {{fact:snr_ap_1}} dB at 1 MHz, {{fact:snr_ap_5}} dB at 5 MHz and {{fact:snr_ap_20}} dB at 20 MHz; it equals
the ADC's own 66.6 dBc typ only at {{fact:f_aperture_equals_adc}} MHz. The clock source: Y2 {{fact:y2_12k_fs}} fs integrated from its phase-noise chart over 12 kHz to 5 MHz ({{fact:y2_1k_fs}} fs from 1 kHz, {{fact:y2_100_fs}} fs from 100 Hz, the chart is flat above 1 MHz by assumption), the PL133-37 adding {{fact:pl133_fs}} fs, in
all {{fact:tj_src_fs}} fs ({{fact:tj_src_100hz_fs}} fs from 100 Hz).

{{fact:md_jitter}}

Added jitter from the edge slew (noise / slew at 1.4 V): nominal slew {{fact:slew_after}} V/ns with the BAT54C ({{fact:slew_f3a}} without it, {{fact:slew_before}} today with R15 33 ohm), {{fact:slew_worst}} V/ns at the slowest edge, {{fact:slew_best}} V/ns at the fastest. For 1, 5 and 10 mV rms on the clock net: {{fact:addj_1mv}}, {{fact:addj_5mv}}
and {{fact:addj_10mv}} ps with the diode ({{fact:addj_1mv_f3a}}, {{fact:addj_5mv_f3a}}, {{fact:addj_10mv_f3a}} ps without; {{fact:addj_1mv_worst}}, {{fact:addj_5mv_worst}}, {{fact:addj_10mv_worst}} ps at the slowest slew). The diode costs 8 % of slew, so 8 % of the slew-noise jitter. This is a straight noise-over-slew
conversion with no model; the real noise on the clock net is not measured (A13).

Where the clock path starts to matter (loss of the ADC's 66.6 dBc typ when the clock path adds its jitter to the source's, BAT54C fitted, nominal slew):

{{fact:md_matter}}

**Plain answer.** For IF at or below 1 MHz the clock path does not matter at any noise level up to 10 mV rms (0.2 MHz, the top of the IF band here: at most {{fact:loss_10mv_0p2}} dB). It starts to matter above about {{fact:f01_10mv}} MHz when the clock net carries 10 mV rms, above about {{fact:f01_5mv}} MHz at 5 mV and above
about {{fact:f01_1mv}} MHz at 1 mV (0.1 dB); the oscillator and the buffer alone matter only above {{fact:f01_src}} MHz, far above the 20 MHz Nyquist of 40 MSPS. The noise on the clock net that costs 0.1 dB is {{fact:noise_01db_02mhz}} mV at 0.2 MHz, {{fact:noise_01db_1mhz}} mV at 1 MHz, {{fact:noise_01db_5mhz}} mV at 5 MHz and {{fact:noise_01db_20mhz}} mV at 20 MHz.

# 11. The chosen fixes in the records

{{fact:md_records}}

Placement and routing of every part (`chosen_space.py`, read only; the AD9237 is not on `kicad-1rx/` yet, so its pins are taken at the LTC2292 pads and the nets of the same signals):

{{fact:md_placement}}

# 12. Declined or replaced fixes

Declined by you on 2026-12-01 with their reasons (F1b, F2a, F2b, F2d, F5a, F4a, AVDD 3.3 V); the others were rejected in the 2026-11-25 run. Evidence is that run (before F1c, F1d, F3a and F4e). The 2026-11-25 label F1d (an EN divider on U18) is not the chosen F1d (the U51 supervisor).

{{fact:md_declined}}

# 13. The waveforms lay-03 should match at bring-up

Probe 12 V removal with a trigger on 12 V and 3V0, CLK, VIN+, PDWN, 1V8, 3V3D and 1V0 together. Times are from the simulation (12 V rise 1 ms assumed, not on file): compare the order and the differences more than the absolute times.

{{fact:md_lay03}}

# 14. Result and what you decide

1. **Supervisor spots, one per supervisor (section 6b).** U50 (F1c): A bottom side, {{fact:SUP1_bottom_dist}} mm from U23 pin 6, {{fact:SUP1_bottom_len}} mm route, no change of the board; B top side, far spot ({{fact:sw_U50_0_dist}} mm, route {{fact:sw_U50_0_len}} mm) with no change; C top side, near spot ({{fact:sw_U50_1_dist}} mm, route {{fact:sw_U50_1_len}} mm) with the top edge moved up
   {{fact:sw_U50_min_ext_best}} mm. U51 (F1d): A bottom side, {{fact:U51_bottom_dist}} mm from U25 pin 5, {{fact:U51_bottom_len}} mm route, no change; B top side, far spot ({{fact:sw_U51_0_dist}} mm, route {{fact:sw_U51_0_len}} mm, the same place as the far spot of U50) with no change; C top side, near spot ({{fact:sw_U51_1_dist}} mm, route {{fact:sw_U51_1_len}} mm) with the top edge moved up {{fact:sw_U51_min_ext_best}} mm. {{fact:pair_short}} You pick the spots and route them.
2. **FPGA power-up order in the A6 case.** Covered by F1d: 3V3D starts at {{fact:f1d_a6_vcco_start}} ms, after 1V0 and 1V8, in every A6 run; VCCO - VCCAUX {{fact:f1d_a6_vm}} V. Measure the PG level and the U25 EN node at bring-up (lay-03) to confirm it; nothing is left to decide.
3. **PDWN low level with D9B** on R992 10k: {{fact:pdwn_low_85}} V at 85 C, {{fact:pdwn_low_125}} V at 125 C against 0.8 V: keep D9B, lower R992, or take 85 C as the limit.
4. **Weak BAT54C with a strong AD9237 clamp** lets {{fact:wcs_clk_ua}} uA into CLK at removal; both ends are assumptions (A1, A9). Accept, or measure at lay-03.
5. **1V8 and 3V3D ramps** under DS181's 0.2 ms at the fast corner, and the power-off order as is (accepted): read the ramps at bring-up.

Records: `parts/rx1_changes.csv` rows rx1-098 to rx1-103 (what rx1-03 applies), `parts/final_parts.csv` and `docs/board-changes.md`. No fix beyond F1c, F1d, F3a and F4e is proposed.

Limitation of the saved data: `powerup_sim.py` saves 400 points per trace; the time axes of the figures are rebuilt from those points and the window (0 to t_off - 1 ms, t_off - 0.5 ms to the stop).
