# Firmware as built: the configuration the boards run today

spec-01 step 1. Read-only: nothing here changes the firmware. The firmware repository is
`davidmhunt/fmcw3-ckflight-fw` (a fork of `ckflight/FMCW3`); it is not in this repo. Every value below was read
from a checkout at

- **firmware commit `cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5`** (2026-08-11, "readme update", the tip of `main`
  on 2026-12-08; the same commit `analysis/11_board_1rx/data_path.py` cites),
- **host script commit `9cb3c7e8cc75de9ceffed1ef78a6ac3c04d1018e`** (2026-08-04) of `ckflight/FMCW_RADAR_2v2`, the
  Python tool that sends the chirp to the board (the firmware repo's README names it).

The "Last changed" column is `git blame` at that commit: the commit that last touched those lines, not the commit of
the checkout. Line numbers are those of the checked-out file. The numbers in the register words come from
`analysis/30_requirements/capability.py` (`adf4158_words`, a Python copy of the firmware arithmetic, tested by hand in
`tests/test_capability.py`); `analysis/30_requirements/capability/firmware_chirp_registers.csv` lists them for three chirps.

## 1. The chirp is not in the firmware

The Microblaze application (`FMCW3_Microblaze/FMCW3_App/src/helloworld.c`) has no chirp constant. It waits for a
24-byte configuration packet from the host over USB (`CONFIG_PACKET_SIZE 24`, line 23; the framing is `config.vhd`
line 7, "python script sends 24 byte"), unpacks the sweep time, delay, start frequency and bandwidth (lines 244-252),
and programs the ADF4158 from them (lines 370-635). So "the firmware's chirp" is whatever the host script sends. The
script's defaults at the commit above are in section 2; the 250 us figure quoted in the 2026-12-03 review is the
value the script uses only in `TEST_MUX = 1` (a test mode in which the FPGA makes its own ramp-status signal and the
ADF4158 is not programmed, `helloworld.c` line 301).

Units the packet carries (`helloworld.c` lines 376-383): sweep time and delay in whole microseconds (16 bit, kept in
32-bit floats), start frequency in units of 10 MHz (16 bit, times 1e7), bandwidth in whole megahertz (16 bit, times
1e6). A start of 5.6 GHz is sent as 560, a bandwidth of 300 MHz as 300.

## 2. Chirp as configured by the host script

| Item | As-built value | Where | Last changed |
|---|---|---|---|
| Ramp (sweep) time, `TEST_MUX = 0` (ADF4158 programmed) | **100 us** | `FMCW3_record.py` line 20 | 9cb3c7e (2026-08-04) |
| Ramp time, `TEST_MUX = 1` (test mode, ADF4158 not programmed) | 250 us | `FMCW3_record.py` line 23 | d87c592 |
| Ramp delay ("sweep gap") | 10 us | `FMCW3_record.py` lines 21, 24 | 5a1f7f6 |
| Start frequency | **5.20 GHz** | `FMCW3_record.py` line 35 | 2ec0ccf |
| Bandwidth | **800 MHz**, so the stop is 6.00 GHz | `FMCW3_record.py` line 36 | 9cb3c7e (2026-08-04) |
| Slope | 8.0e12 Hz/s (800 MHz / 100 us) | derived | |
| Waveform | sawtooth (`SWEEP_TYPE = 0`; the firmware also has triangular, `sweep_type != 0`, `helloworld.c` lines 385-389) | `FMCW3_record.py` line 39 | |
| PA mode | 1: PA on during the ramp, off in the gap | `FMCW3_record.py` line 41; `control.vhd` lines 313-317 | 9cb3c7e |
| Record time | 5 s per run | `FMCW3_record.py` line 30; `helloworld.c` lines 246-247, 341-345 | 5c74c75 / f75855e |
| Sampling frequency sent | 2 MHz (field "FS_KHZ", 2000) | `FMCW3_record.py` line 32; parsed `helloworld.c` line 249 | 5a1f7f6 |
| Samples per chirp sent | 200 (2 MHz x 100 us) | `FMCW3_record.py` line 33; parsed `helloworld.c` line 250 | 5a1f7f6 |

Two things to know about these:

- The sampling frequency and the sample count are parsed (`helloworld.c` lines 249-250) and stored but used by nothing in
  the application; the output rate is fixed by the FPGA (section 3). The host script uses them to cut the stream into chirps.
- The ADF4158 start of 5.20 GHz is below the HMC431LP4 VCO's band as recorded in `analysis/33_rf_chain/stages.csv`
  (5.5 to 6.1 GHz; `chain.yaml` calls the part "5.6-6.1 GHz class"). The script's 800 MHz sweep from 5.2 GHz therefore asks
  the loop for frequencies the VCO does not cover; the real swept bandwidth on the bench is not known from the code.
  Nothing in this repo measures it.

## 3. Sampling and decimation (FPGA)

| Item | As-built value | Where | Last changed |
|---|---|---|---|
| FPGA clocks | 40 MHz in, 40 MHz (logic, ADC) and 100 MHz (Microblaze) out of the MMCM | `FMCW3.srcs/sources_1/ip/clk_wiz_0/clk_wiz_0.xci` lines 35, 87, 90 | c035612 (2025-10-24) |
| ADC sample rate per channel | 40 MSPS (the 40 MHz clock; the two channels share one 12-bit bus, A on the rising edge, B on the falling edge) | `adc.vhd` lines 52-66; `analysis/11_board_1rx/data_path.py` | abbc5c0 / 9c67a04 |
| ADC word | 12 bit two's complement, sign-extended to 16 bit | `adc.vhd` lines 99-100 | 97003a1 (2026-05-21) |
| Decimation | **20**, so the output rate is **2 MSPS** per channel (Nyquist 1 MHz) | `fir_compiler_0.xci` lines 18, 21, 31, 32 (`Filter_Type` Decimation, `Decimation_Rate` 20, `Sample_Frequency` 40.0, `Clock_Frequency` 40) | eb52e55 (2025-09-30), b0d6c16 |
| Filter file | **`fir_hpf_400khz_gain16.coe`**, 121 taps, symmetric, 16-bit coefficients, 16-bit data in and out, convergent rounding | `fir_compiler_0.xci` lines 15, 35-43; the coefficient file `fir_hpf_400khz_gain16.coe` (copy in `analysis/33_rf_chain/data/`, identical) | 5e7131a (2026-05-21) |
| Filter design | Hamming-window high-pass, cut-off 400 kHz, gain 16, designed at 40 MHz | `fir_generator.py` lines 9-22, 53 | 5e7131a |
| Filter response (rf-01 model of that file) | -3 dB corner 534 kHz (relative to its 10 MHz gain), about 22 dB down at DC, flat from 1 MHz to 20 MHz: **no low-pass**, so 1 to 20 MHz folds into 0 to 1 MHz | `analysis/33_rf_chain/level_plan.py` | |
| Filter enable | on by default (`GPIO_SetPin(FIR_ENABLE)`); host sends `FIR_ENABLE = 1` | `helloworld.c` lines 193, 274-281; `FMCW3_record.py` line 42 | 656759a (line 193) |
| Output with the filter off | a valid pulse every 20 clocks still: still 2 MSPS, the raw sample, no anti-alias filter | `adc.vhd` lines 123-138 | d08f63f |
| Low-pass in the repo, not loaded | `fir20.coe`, 120 taps (copy in `analysis/30_requirements/data/`) | `fir20.coe` | 899d044 (2025-10-05) |

The FIR is instantiated twice, one per channel (`adc.vhd` lines 103-121). What `control.vhd` stores per output
sample is the 32-bit word `adc_data_a & adc_data_b` (line 295), only while the ramp runs (lines 273-306), behind a
`0xC8C8C8C8` header word per chirp (lines 261-270). The first ramp after configuration is discarded (state
`CTRL_IGNORE_FIRST_RAMP`, lines 248-259).

## 4. ADF4158 as programmed

| Item | As-built value | Where | Last changed |
|---|---|---|---|
| Reference | 40 MHz (`FREQ_REF`) | `helloworld.c` line 107 | 1b354b5 (2026-08-04) |
| PFD | **40 MHz** (`FREQ_PFD = FREQ_REF / 1`); R counter field 1 | `helloworld.c` lines 108, 603 | 1b354b5 (2026-08-04) |
| Datasheet limit | 32 MHz (adi-adf4158-datasheet p4 Table 1, p25, as cited in `analysis/33_rf_chain/README.md`), so 8 MHz over; the code's own comment says "max pfd is 32mhz" (line 603) | | |
| History | commit fa60e8b (2026-08-02, "pfd is corrected") had `FREQ_PFD = FREQ_REF / 2` and R counter 2 (20 MHz); `1b354b5` (2026-08-04, "xc7a100t commit") put it back to /1 and 1 | `helloworld.c` lines 107-108, 603 | 1b354b5 |
| Prescaler | 8/9 (R2 bit 22) | `helloworld.c` line 602 | bc40b99 (2026-05-10) |
| Charge-pump current code | **14** (R2 bits 27:24). 4.69 mA with RSET 5.1 k (0.3125 mA x 15, as rf-01 reads the datasheet); 4.36 mA with the RSET 5.49 k the review found fitted (4.69 x 5.1 / 5.49, review R2) | `helloworld.c` line 601 | bc40b99 |
| CSR (cycle-slip reduction) | enabled (R2 bit 28) | `helloworld.c` line 600 | bc40b99 |
| Phase-detector polarity | positive (R3 bit 6 set) | `helloworld.c` line 586 | bc40b99 |
| Ramp mode | continuous sawtooth (R3 bits 11:10 = 00; 01 triangular) | `helloworld.c` lines 578-588 | bc40b99 |
| CLK1 divider (R2 [14:3]) | 1 while the delay count fits 12 bits (delay up to 4095 PFD periods = 102 us at 40 MHz), else computed | `helloworld.c` lines 424-455, 604 | bc40b99 |
| CLK2 divider (R4 [18:7]) | 1; clock-divider mode field 3 (ramp divider) | `helloworld.c` lines 399, 561-568 | bc40b99 |
| Step time | CLK1 / PFD = 25 ns | `helloworld.c` line 457 | bc40b99 |
| Steps | ramp time / step time (4000 for 100 us); limit 1048575 | `helloworld.c` lines 459-466 | bc40b99 |
| Deviation | step deviation = bandwidth / steps (200 kHz); DEV offset and DEV word chosen so that DEV x 2^offset x (PFD / 2^25) matches | `helloworld.c` lines 468-496 | bc40b99 |
| Ramp delay (R7) | delay and delay-enable bits set (bits 18:15), 12-bit delay word (400 for 10 us) | `helloworld.c` lines 520-527 | bc40b99 |
| MUXOUT | R0 field 15 and R4 read-back field 3 ("readback to mux"; the FPGA reads the ramp status on the MUXOUT pin to time sampling) | `helloworld.c` lines 564, 628; `top_module.vhd` lines 23, 76 | bc40b99 |
| Write order | R7, R6, R5, R4, R3, R2, R1, R0, each with LE low during the 32-bit SPI transfer and a 1 ms wait after | `helloworld.c` lines 520-632, 642-662 | bc40b99 |

Register words written for the host-default chirp (5.20 GHz, 800 MHz, 100 us ramp, 10 us delay; N = 130, FRAC = 0,
4000 steps, DEV offset 3, DEV 20972), computed by `adf4158_words`:

| R7 | R6 | R5 | R4 | R3 | R2 | R1 | R0 |
|---|---|---|---|---|---|---|---|
| 0x00078C87 | 0x00007D06 | 0x001A8F65 | 0x00780084 | 0x00000043 | 0x1E40800A | 0x00000001 | 0xF8410000 |

DEV is rounded, so the step is 200 004.6 Hz and the sweep 800.018 MHz (23 ppm over). The 250 us and the 300 MHz / 1 ms
chirps are in `firmware_chirp_registers.csv`. These words are what the code computes; no board was read back.

## 5. Frame and repetition timing

- The chirp repetition interval is taken as the ramp time plus the programmed ramp delay: 110 us for the defaults,
  9.09 kHz. This is arithmetic from the programmed registers (and the host script calling the delay "sweep gap", with the
  FPGA sending data in it); how the ADF4158 places the delay relative to the ramp is not checked here against its datasheet,
  and nothing measures the real repetition rate.
- The FPGA samples only while the ramp runs (`control.vhd` lines 273-306) and sends the stream during the gap. There is no
  frame or CPI notion in the firmware: the host script cuts chirps out of the stream by the header word, and the analysis
  scripts group them (`INTEGRATION_CHIRPS = 128` in `FMCW3_chirp_integration_waterfall.py` line 12,
  `CHIRPS_PER_CPI = 128` in `FMCW3_phase_analysis.py` line 13).
- Data path: the stream is 4 bytes per output sample per channel pair, 8 MB/s at 100 % duty, 7.27 MB/s at 100 us + 10 us. The
  firmware's byte-serial control state machine moves at most 8.89 MB/s (18 clocks per word at 40 MHz) and the USB state machine 12 MB/s
  (`analysis/11_board_1rx/data_path.py`, counted from `control.vhd` lines 410-468 and `usb_sync.vhd` lines 306-353; an estimate,
  not simulated). The margin over the stream is 11 %. The ADC FIFO is 2048 words (`fifo_generator_2.xci`).

## 6. Known differences from what other documents say

- `analysis/33_rf_chain` and the 2026-12-03 review quote "the firmware runs 250 us"; at this commit the host script's
  default for a real ramp is 100 us at 800 MHz (250 us only in `TEST_MUX = 1`). The default target set (`analysis/targets/default.yaml`)
  assumes 300 MHz in 1 ms. Which is the intended chirp is the user's requirement (spec-01 step 2), not something the code settles.
- The 20 MHz PFD that the plan treats as decided (rf-01, par-20 follow-up) is not what this commit programs; the 20 MHz
  version was committed and reverted within two days.
- The FIR is a high-pass only (review I1). The repo's `fir20.coe` is a low-pass (-3 dB near 1 MHz, about 46 dB down beyond 2 MHz),
  which is not loaded. A band-pass for the 0.4 to 1 MHz band does not exist in the repo.
- No firmware file was edited and none is proposed here.
