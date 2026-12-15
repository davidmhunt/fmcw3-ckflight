# Pre-reset status snapshot (2026-12-14)

Archived from `STATUS.md` on 2026-12-15 when Step 4 (`analysis-breadth`) began. Preserved as the historical record of the pre-reset `analysis` goal (`ana-01`..`ana-05`, `ana-10`, `ana-12`, `ana-13`) and early 2026-12-01..2026-12-08 decisions. Superseded by `PLAN.md` Steps 4–6; live status is in `STATUS.md`.

## Superseded `analysis` goal summary (as of 2026-12-13)

The pre-reset goal `analysis` is **blocked: superseded** (8/13 done: `spec-01`, `ana-01`, `ana-10`, `ana-02`, `ana-03`, `ana-13`, `ana-04`, `ana-05`; `ana-06`..`ana-09`, `ana-11`, and `par-19` marked superseded and moved to `docs/history/directives/`).

**`ana-01` to `ana-05` headlines** (audited 2026-12-12/13; record in `docs/history/analysis-audit-2026-12-12.md`; old outputs preserved at tag `pre-reset-2026-12-14`):
- **`ana-01` power (`31_power`, 89 rows, 32 Gap):** in still air at 70 °C 3 of 13 hot parts (`U14`, `U20`, `U30`) were over junction limit typical and all 13 worst case (`P9`, `T1`); 12 V hot-plug rang to 39.2 V at `C64` against the 24 V jack, 13.6–47.2 V over assumed cables (`P4`, `P22`); bucks' behavioural phase margin 22–25° typical vs. 45° with worst-case load-step oscillation (`P18`); `LD39200` stability unshown (`P36`); `U21` had 1.48 of 2.2 µF (`P11`); four rails outside a load's range (`P14`–`P17`); `U22`, `U24`, `U25` lacked worst-case headroom (`P10`).
- **`ana-02` sequencing (`32_sequencing`, 53 rows, 18 Gap):** `1V8` ramp up to 59.2 ms vs. 50 ms (`P3`); `3V3D` ramp 0.143 ms vs. 0.2 ms (`P23`); FPGA rails fell in wrong order on 12 V removal (`P25`); PLL pins +1.06 V above `AVDD` (`P37`) and ADJ pins −0.65 V (`P27`); `U21` output 6.57 V above input (`P39`); `MUXOUT` up to 3.51 V above `VCCO` (`P40`); `U51` release margin +5.8 mV (`P26`).
- **`ana-03` RF chain (`33_rf_chain`, 36 rows, 10 Gap):** TX power 23.6 dBm typical / 7.0 dBm worst case vs. 24.4 dBm (`R16`); LO at mixer −3.3 dBm typical / −23.3 dBm worst case vs. −10 dBm min (`R6`); TX-to-RX isolation tolerance 41 dB typical / 52 dB worst vs. 40 dB placeholder (`R4`); splitter PLL arm unterminated and impedance unpublished (`R5`, `R10`); mixer outputs at 3.45 V vs. 4.75 V (`R8`); PA `U14` pin 9 had no DC feed (`R1`); no antenna ESD (`R14`).
- **`ana-04` IF chain and ADC (`34_if_adc`, 30 rows, 12 Gap):** decimator had no low-pass (−3.2 dB vs. 17.6 dB; noise floor 17.0–21.6 dB high at 2.0 MSPS vs. 5.0 MSPS asked); TX leakage ramp-start step +32.0 dBFS at 40 dB placeholder isolation (`I9`); `U45` drove ADC inputs to 3.47 V vs. 3.24 V (`I12`); `U45`, `U8`, `U39` above rated temp (`T2`, `T7`); `OVDD` margin 0.23 V (`I13`); FIR output step 2 LSBs (`I14`); range 940 m typ / 310 m worst for 1 ms chirp (`I10`).
- **`ana-05` supply noise (`35_supply_noise`, 31 rows, 2 Gap):** tune-line spur −38.0 dBm worst case at 40 dB placeholder isolation vs. −129.3 dBm floor (`P33`); PA keying tone −54.3 dBm in IF band and peaks of 6.14 V at `U22` input / 5.81 V on PA supply (`P35`); `VCCAUX` 1.949 V vs. 1.89 V (`P16`); gain-block AM and ADC/IF ripple at floor within uncertainty (`P42`, `P34`).

## Early decision log (2026-12-01 to 2026-12-08)

Full parts record: `docs/par-03-choices.md`; schematic change record: `docs/board-changes.md`.

- **Parts baseline:** `XC7A100T-1FTG256I`, `QPA9501` PA, `ADL5802` mixer, `APS0650M330A` for `L5`–`L7`, `TPS7A4901` for `U21` (divider 150k/20k), `YAT-3A+` for `U12`, Epson TCXO with `C308`, `LMR51420` at 1.1 MHz; KiCad 10; JLC assembly with SMAs hand-soldered; `SW1`/`SW2` on `B3U-1000P` footprint.
- **2026-12-01, power sequencing:** Supervisors `U50` (`1V0`) and `U51` (`1V8`) added on both boards; `1-RX` also got the CLK divider and two `BAT54C` clamps to `3V0` (carried to the 2-RX review in `brd-03` and Step 6 `changes`).
- **2026-12-03, sourcing:** JLC global sourcing enabled; replace a part only when neither JLC nor DigiKey has it or the design requires it. Reverted 2-RX ADC from `AD9238` back to `LTC2292IUP#PBF` + `LP5907` at `U39` (`par-20`, keeping `AD9238` as historical fallback).
- **2026-12-03, ADF4158 ("for now"):** PFD 20 MHz (`R = 1` with `RDIV2`) tentatively noted; superseded on 2026-12-15 by the Step 4 Breadth rule (judge as-built 40 MHz primary + 20 MHz special case; decide final rate in Step 5).
- **2026-12-08, requirements & 1-RX:** Requirements `REQ-01`..`REQ-11` set (`docs/requirements.md`); 1-RX shelved (`kicad-1rx/` frozen, goal `rx1-shelved` archived); PSpice for TI unavailable, so TI encrypted models are covered by datasheet equations and LTspice.
