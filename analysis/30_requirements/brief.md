Capability brief for the requirements session (spec-01 step 1). Numbers only; every one is from
`analysis/30_requirements/capability.py` (figures and CSVs in `capability/`) or a cited file. Nothing here is a requirement: the
user sets those.

Basis: firmware `cb7f097` and host script `9cb3c7e` (see `docs/firmware-asbuilt.md`), rf-01 level model, TX 24.43 dBm typical at the SMA
(target set says 25), detection SNR 13 dB (rf-01 assumption), thermal-limited, 2-RX with the AD9238 as drawn today. Items marked ESTIMATE are
from the 2026-12-03 review; no model backs them.

## 0. What the firmware does today

| Item | As built | Source |
|---|---|---|
| Who sets the chirp | the **host script**, not the Microblaze firmware (24-byte packet) | `docs/firmware-asbuilt.md` s1 |
| Chirp, real ramp | **100 us ramp + 10 us delay, 800 MHz from 5.20 GHz** (to 6.00), sawtooth | `FMCW3_record.py` 20, 21, 35, 36 |
| Chirp, `TEST_MUX = 1` only | 250 us (the review's "firmware chirp") | `FMCW3_record.py` 23 |
| ADC, decimation, output | 40 MSPS, decimate 20, **2 MSPS** out (Nyquist 1 MHz), both channels | `adc.vhd`, `fir_compiler_0.xci` |
| Filter | `fir_hpf_400khz_gain16.coe`: 121-tap **high-pass, no low-pass** | `fir_compiler_0.xci` 15 |
| PLL | PFD **40 MHz** (limit 32), CP code 14, prescaler 8/9, N 130 | `helloworld.c` 107-108, 601-603 |
| Start 5.20 GHz vs VCO | the HMC431LP4 band in `stages.csv` is 5.5 to 6.1 GHz: part of the sweep is outside it | `stages.csv` |

User chooses: whether the as-built chirp is the intended one (it is the starting point, not a requirement).

## 1. Beat frequency and the usable range window

Beat = 2 R B / (c T). Window: the firmware high-pass is named 400 kHz (the model puts its -3 dB at 534 kHz) and the output Nyquist is 1 MHz
(the analog IF is -3 dB at 879 kHz and the 14.7 kHz low corner is irrelevant). The window is fixed in ratio: **R_hi / R_lo = 2.5**, and
R_lo = 5.996e13 x T / B metres (nominal edges). Both boards: the same IF network, so the same window. Beat above 1 MHz is not rejected by
any low-pass in the firmware and folds into the band (the analog response alone is 10 dB down at 2 MHz and 43 dB down at 10 MHz, re passband).

| Chirp | Beat at 10 / 50 / 100 m | Window, nominal 0.4 to 1 MHz | Window, modelled -3 dB 534 to 879 kHz |
|---|---|---|---|
| **As built** 100 us, 800 MHz | 534 / 2669 / 5337 kHz | **7.5 to 18.7 m** | 10.0 to 16.5 m |
| 250 us, 800 MHz | 214 / 1068 / 2135 kHz | 18.7 to 46.8 m | 25.0 to 41.2 m |
| 1 ms, 300 MHz (target-set placeholder) | 20 / 100 / 200 kHz | 200 to 500 m | 267 to 439 m |
| 1 ms, 150 MHz | 10 / 50 / 100 kHz | 400 to 999 m | 534 to 879 m |

The trade: a window that starts near 10 m (short T, large B) and ends at 19 m, or one that starts at 200 m. To see 5 m to 12.5 m, T / B
must be 8.3e-14 s/Hz (for example 50 us at 600 MHz). Nothing near 0 m is seen: the firmware high-pass is 22 dB down at DC. The target set's own
`max_range_m` of 1500 m with 300 MHz and 1 ms is a 3.0 MHz beat, 3x past the Nyquist.

User chooses: minimum and maximum range (this fixes T / B), or whether to change the filter or the output rate (Nyquist 1 MHz is 2 MSPS / 2; the
data path allows no more than 8.89 MB/s today, 8.0 MB/s used at 2 MSPS, 100 % duty).

## 2. Range resolution (derived from bandwidth, never set)

| Bandwidth | Resolution c / 2B | Note |
|---|---|---|
| 800 MHz (as built) | 0.187 m | mostly outside the allocation, partly outside the VCO |
| 300 MHz (target set) | 0.500 m | 150 MHz of it inside 5.725 to 5.875 GHz |
| 150 MHz | 0.999 m | the whole 5.725 to 5.875 GHz allocation, the most that fits it |
| 125 MHz | 1.199 m | FCC 15.247 band 5.725 to 5.850 |

A range-FFT window function widens these (not modelled). The trade: finer resolution needs more bandwidth, which leaves the allocation
(section 7) and moves the window (section 1).

User chooses: the bandwidth (so the resolution), and the centre frequency.

## 3. Chirp repetition, velocity

PRI = ramp + delay (the firmware's delay is 10 us). Unambiguous velocity = lambda / (4 PRI), lambda = 51.69 mm at 5.8 GHz. Velocity resolution =
lambda / (2 N PRI) for N chirps per frame (the host analysis scripts use 128).

| PRI (ramp + 10 us) | Repetition rate | Unambiguous velocity | Resolution, N = 32 / 128 / 512 |
|---|---|---|---|
| **110 us (as built)** | 9.09 kHz | +/- 117.5 m/s | 7.34 / 1.84 / 0.459 m/s |
| 260 us (250 us ramp) | 3.85 kHz | +/- 49.7 m/s | 3.11 / 0.777 / 0.194 m/s |
| 510 us | 1.96 kHz | +/- 25.3 m/s | 1.58 / 0.396 / 0.099 m/s |
| 1010 us (1 ms ramp) | 0.99 kHz | +/- 12.8 m/s | 0.800 / 0.200 / 0.050 m/s |

The trade: a longer ramp lowers the floor and moves the window out but cuts the repetition rate and unambiguous velocity; the frame length N
sets velocity resolution and the time to a velocity estimate (N x PRI: 14 ms for 128 at the as-built rate, 129 ms at 1 ms). Firmware has no frame
notion; the host sets N. The repetition rate is arithmetic from the registers, not measured.

User chooses: the target speeds (so the minimum PRI) and the velocity resolution (so N and frame time).

## 4. Maximum range, antenna gain and target size

Radar equation, TX 24.43 dBm, same gain on TX and RX, SNR 13 dB, floor from section 5. Cells: **as built / band-limited filter / ESTIMATE
leakage-phase-noise limited (as built)**, metres. 2-RX board, chirp 1 ms (a 100 us chirp has a 10 dB higher floor: ranges are 0.56x these;
`capability/max_range.csv` has 100, 250, 500 us and 1 ms for both boards).

| RCS m^2 | 6 dBi | 10 dBi | 15 dBi | 20 dBi |
|---|---|---|---|---|
| 0.01 | 71 / 114 / 45 | 113 / 180 / 71 | 201 / 321 / 126 | 357 / 570 / 224 |
| 0.1 | 127 / 202 / 79 | 201 / 321 / 126 | 357 / 570 / 224 | 636 / 1014 / 398 |
| 1 | 226 / 360 / 141 | 357 / 570 / 224 | 636 / 1014 / 398 | 1130 / 1803 / 708 |
| 10 | 401 / 640 / 251 | 636 / 1014 / 398 | 1130 / 1803 / 708 | 2010 / 3206 / 1259 |

1 m^2 at 10 dBi: 357 m as built, 570 m with a band-limited filter at 1 ms; 201 m and 321 m at 100 us. The 1-RX board is 0.8x of the as-built
figure (noise figure 18.1 vs 14.6 dB) and 0.93x of the band-limited one. Range goes as the 4th root of power: +6 dB of antenna gain at both ends (12 dB) is x2.0 in range,
+10 dB of RCS is x1.78. These ranges are not capped by the window: at 1 ms and 300 MHz the window ends at 500 m.

User chooses: the target (smallest RCS and the range at which it must be detected), the antenna gain, and the detection SNR (13 dB is rf-01's assumption).

## 5. Receive noise floor

Noise figure to the ADC output (rf-01 model; noise folding of the decimate-by-20). Floor = kT0 B F, B = 1 / T in one range bin.

| Board / filter | NF | Floor dBm/Hz | in a bin, 100 us | in a bin, 1 ms |
|---|---|---|---|---|
| 2-RX, RF to mixer output only | 1.78 dB | -172.2 | -132.2 | -142.2 |
| **2-RX as built (high-pass only, folds 1 to 20 MHz)** | **14.57 dB** | **-159.4** | **-119.4** | **-129.4** |
| 2-RX with `fir20.coe` (a low-pass in the firmware repo, not loaded) | 6.82 dB | -167.2 | -127.2 | -137.2 |
| **2-RX band-limited (ideal)** | **6.46 dB** | **-167.5** | **-127.5** | **-137.5** |
| 2-RX as built, LTC2292 (decision 2026-12-03, par-20) | 14.06 dB | -159.9 | -119.9 | -129.9 |
| 2-RX band-limited, LTC2292 | 6.33 dB | -167.6 | -127.6 | -137.6 |
| 1-RX as built (AD9237) | 18.09 dB | -155.9 | -115.9 | -125.9 |
| 1-RX band-limited | 7.73 dB | -166.2 | -126.2 | -136.2 |

A band-limited decimation filter is worth **8.1 dB** on the 2-RX and **10.4 dB** on the 1-RX (the review says 7 to 10); the ADC noise folds 24x as built.
ESTIMATE (review R3): phase noise on the TX leakage, about **-152 dBm/Hz** at the LNA (medium confidence), sets the floor instead of thermal noise: it is
7.4 dB above the as-built thermal floor and 15.5 dB above the band-limited one, so the filter gain is mostly not realised and the ranges above fall to the third
number of each cell (about 0.63x as built, 0.40x band-limited). ESTIMATE (review R3): a charge-pump code of 3 to 6 at a 20 MHz PFD gives 8 to 13 dB less noise at 700 kHz.

User chooses: whether a band-pass decimation filter in the firmware is a requirement (a firmware change, no board change); the isolation to design for
(rf-01 model: 40.8 dB gives 3 dB margin below compression at the receive chain, at 24.4 dBm TX, review ESTIMATE about 41 dB typical and 48 dB at corners).

## 6. IF band and output rate

| Item | Value |
|---|---|
| Analog IF response (both boards) | -3 dB at 14.7 kHz and 879 kHz; gain 19.4 dB at 100 kHz, 18.8 dB at 400 kHz, 15.7 dB at 1 MHz, 9.1 dB at 2 MHz |
| Firmware filter, as built | high-pass, -3 dB 534 kHz (named 400 kHz), 16x (24 dB) gain in the pass band, nothing above 1 MHz removed |
| Output | 2 MSPS per channel, 4 bytes per sample pair; the FPGA stream limit is 8.89 MB/s against 8.0 MB/s at 100 % duty |
| Window | 0.4 to 1 MHz (nominal); 0.53 to 0.88 MHz (modelled -3 dB) |

User chooses: the IF band and output sample rate (the target set's `sample_rate_hz` 2 MSPS is `assumed`, `if_max_hz` 2 MHz is `set` but is above the 1 MHz Nyquist).

## 7. Band and power against the allocation (cited, not interpreted)

Text as published is in `analysis/30_requirements/regulatory.md`. Arithmetic only:

| Item | Value | Source |
|---|---|---|
| Allocation | 5.725 to 5.875 GHz = 150 MHz | ETSI EN 300 440 V2.1.1 Table 1; FCC 15.249(a) |
| FCC 15.247 band | 5.725 to 5.850 GHz = 125 MHz | 47 CFR 15.247 title and (a)(2) |
| As-built sweep 5.2 to 6.0 GHz | 150 of 800 MHz inside (18.8 %) | host script |
| Target-set sweep 5.6 to 5.9 GHz | 150 of 300 MHz inside (50 %) | `default.yaml`, set 2026-11-21 |
| TX power at the SMA | 24.43 dBm = 277 mW (rf-01 typical); target set 25 dBm | `level_plan.json`, `default.yaml` |
| e.i.r.p. at 6 / 10 / 15 / 20 dBi | 30.4 / 34.4 / 39.4 / 44.4 dBm (no loss) | arithmetic |
| Quoted: ETSI Table 2, 5 725 to 5 875 MHz | 25 mW e.i.r.p. = 13.98 dBm | ETSI EN 300 440 clause 4.2.2.4 |
| Quoted: FCC 15.247(b)(3), (b)(4) | 1 W conducted (30 dBm), reduced by the antenna gain over 6 dBi | 47 CFR 15.247 |
| Quoted: FCC 15.249(a), (c) | 50 mV/m fundamental at 3 m = -1.25 dBm e.i.r.p. by P = (E d)^2 / 30 | 47 CFR 15.249; conversion is arithmetic |
| Widest sweep inside the allocation | 150 MHz, resolution 0.999 m (125 MHz, 1.20 m for 15.247) | arithmetic |

User chooses: the regulatory position (recorded as stated, not decided here), and from it the band, the power at the antenna port and the antenna.

## 8. Estimates and what the models do not cover

| Item | Value | Status |
|---|---|---|
| Leakage phase noise at the LNA | about -152 dBm/Hz | ESTIMATE (review R3), shown dashed in `max_range.png` and `noise_floor.png` |
| PLL loop, 40 MHz PFD | crossover about 690 kHz, phase margin about 32 deg | ESTIMATE (review R2) |
| PLL loop, 20 MHz PFD | about 410 kHz, about 44 deg | ESTIMATE (review R2) |
| Isolation at corners | about 48 dB | ESTIMATE (review R4); the model gives 40.8 dB typical |
| Real swept bandwidth and repetition rate | unknown | not measured; the VCO band is narrower than the as-built sweep |
| Clutter, window loss, detection statistics, ADC input RC in the window | not in the model | gap |

Files: `analysis/30_requirements/capability/` (`beat_vs_range`, `range_window`, `if_response`, `range_resolution`, `velocity`, `max_range`, `noise_floor`, `ism_band`,
each `.png` with its `.csv`; `capability.json`; `firmware_chirp_registers.csv`). They follow the default target set as it stood; rerun
`./run uv run python analysis/30_requirements/capability.py --targets NAME` after it changes.
