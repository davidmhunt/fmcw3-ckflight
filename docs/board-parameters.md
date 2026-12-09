# Board parameter sheet (2-RX): what the board gives the link budget

spec-01 (REQ-11), seeded 2026-12-08. The user runs a separate link budget and does not specify
range, target size or antennas; this sheet is what the board delivers to it. Each row has a value
(or `open` with what settles it), a unit, the condition it holds at, a status and the directive
that verifies it.

**Status.** `provisional`: seeded by spec-01 from the capability brief
(`analysis/30_requirements/brief.md`) and the rf-01 level model (`analysis/33_rf_chain`), at the
typical case, without a temperature (the models carry none) and with the schematic of today plus
par-20. A value marked ESTIMATE comes from the 2026-12-03 review (no model backs it). `verified`:
the named analysis has reproduced it at the worst case, at 0 and 70 C (and the -40 and 85 C goal
ends where the models reach), and replaced the value. ana-09 closes the sheet. One row is verified
so far: BP-28 (ana-01, 2026-12-08; corrected by ana-12, 2026-12-09, after the audit of its thermal model); BP-27 carries ana-01's worst case but stays provisional because
it is a lower bound until the PA current at the required power is known (finding P12).

**Board.** 2-RX, LTC2292 ADC (par-20), the schematic baseline of the analyses. Where the AD9238 of
today's `kicad/` differs, the value is given in the Source column. The 1-RX is shelved and is not on
the sheet.

Condition "25 C typical" means the models give a typical value and no temperature dependence.

| ID | Parameter | Value | Unit | Condition | Status | Source | Verified by |
|---|---|---|---|---|---|---|---|
| BP-01 | TX power at the TX SMA, typical | 24.43 | dBm | 25 C typical | provisional | rf-01 level model (VCO +2 dBm, PA 32 dB, coupler 0.5 dB); the requirement is 24.4 (REQ-04), a 0.03 dB typical margin | ana-03 |
| BP-02 | TX power at the TX SMA, low and high corner | 18.93 and 28.43 | dBm | datasheet corners, 25 C | provisional | rf-01 corners (VCO -1 dBm, PA gain 29.5 dB; PA gain 36 dB); the QPA9501 vendor file gives 23.2 to 23.4 dBm (review, 02_pa) | ana-03 |
| BP-03 | TX band the board covers | 5.60 to 5.90 | GHz | 25 C typical | provisional | REQ-01; HMC431LP4 band on record 5.5 to 6.1 GHz (`stages.csv`) | ana-06, ana-03 |
| BP-04 | Largest chirp bandwidth and range resolution | 300 MHz; 0.4996 | MHz; m | 25 C typical | provisional | REQ-01, c / 2B; before the window function | ana-06 |
| BP-05 | Longest ramp time the ADF4158 can program | 26.2 | ms | PFD 40 MHz (52.4 ms at 20 MHz) | provisional | firmware arithmetic: at most 1048575 steps of 25 ns (`docs/firmware-asbuilt.md` section 4); not measured | ana-06 |
| BP-06 | Shortest ramp time and flyback time | open | us | 0 to 70 C | provisional | settled by the PLL loop settling and chirp linearity of ana-06 at the 20 MHz PFD; as built 100 us ramp and 10 us delay | ana-06 |
| BP-07 | Chirp repetition rate range | open (as built 9.09 kHz) | Hz | 0 to 70 C | provisional | upper limit from BP-06; the user's chirp sets it; at least 1151 Hz for any antenna beam at 15 m/s (limit `prf_min_any_beam_hz`) | ana-06 |
| BP-08 | PLL phase-frequency detector rate | 40 as built; 20 decided | MHz | n/a | provisional | `docs/firmware-asbuilt.md` section 4 (over the ADF4158's 32 MHz limit, finding N2); decision of 2026-12-03 in STATUS.md | ana-06 |
| BP-09 | Receive noise figure to the ADC output, as built (high-pass-only decimator, folds 1 to 20 MHz) | 14.06 (AD9238 as drawn: 14.57) | dB | 25 C typical | provisional | capability brief section 5, rf-01 noise folding | ana-04 |
| BP-10 | Receive noise figure to the ADC output, with a band-limited decimation filter | 6.33 (AD9238: 6.46) | dB | 25 C typical, ideal filter | provisional | capability brief section 5; REQ-10 | ana-04 |
| BP-11 | Receive noise figure, RF to the mixer output only | 1.78 | dB | 25 C typical | provisional | rf-01 stage table (LNA U11, gain block, mixer U29) | ana-03 |
| BP-12 | Noise floor at the antenna port, per hertz, as built | -159.9 | dBm/Hz | 25 C typical | provisional | kT0 (-173.98 dBm/Hz) + BP-09; floor in a range bin is this + 10 log10(1/T) | ana-04 |
| BP-13 | Noise floor at the antenna port, per hertz, band-limited | -167.6 | dBm/Hz | 25 C typical | provisional | kT0 + BP-10 | ana-04 |
| BP-14 | Noise power in the whole IF band, 20 kHz to 2 MHz, band-limited | -104.7 (-111.0 + 6.33) | dBm | 25 C typical | provisional | limit `if_band_noise_dbm_at_nf_0` plus BP-10 | ana-04 |
| BP-15 | Noise floor per range bin at 1 ms ramp, as built and band-limited | -129.9 and -137.6 | dBm | 25 C typical | provisional | bin width 1/T = 1 kHz (rf-01); the chirp is the user's, other ramps scale by 10 log10(1/T) | ana-04 |
| BP-16 | Floor set by phase noise on the TX leakage | about -152 (ESTIMATE) | dBm/Hz | 40 dB isolation, 25 C | provisional | review R3, medium confidence; 7.4 dB above the as-built thermal floor and 15.5 dB above the band-limited one | ana-06 |
| BP-17 | Noise floor against isolation (thermal and leakage phase noise) | open | dBm/Hz | per dB of isolation, 0 to 70 C | provisional | settled by the phase-noise budget and the leakage delay of ana-06; needs the user's antennas for the isolation | ana-06 |
| BP-18 | Analog IF response: -3 dB corners | 14.7 kHz and 879 kHz | Hz | 25 C typical | provisional | rf-01 IF model (L12, L13, C13, LT6232); gain 19.4 dB at 100 kHz, 15.7 dB at 1 MHz, 9.1 dB at 2 MHz, so 10 dB down at the 2 MHz requirement (finding N3) | ana-04 |
| BP-19 | Largest beat frequency passed, requirement and goal | 2 and 3 (as built analog -3 dB: 0.879) | MHz | 0 to 70 C | provisional | REQ-02; as built it is not met | ana-04 |
| BP-20 | Lowest beat frequency passed | 20 required; as built firmware high-pass -3 dB at 534 kHz | kHz | 0 to 70 C | provisional | REQ-02; the firmware filter is a firmware requirement (REQ-10) | ana-04 |
| BP-21 | Output sample rate per channel and host stream | 2 and 8.0 as built; at least 5 and 20 required; goal 8 and 32 | MSPS; MB/s | n/a | provisional | `docs/firmware-asbuilt.md` sections 3 and 5; REQ-03; the data path moves at most 8.89 MB/s as built | ana-04, ana-07 |
| BP-22 | Lowest TX-to-RX isolation the receiver tolerates | 40.8 (review ESTIMATE: 41 typical, 48 at corners) | dB | 3 dB below the 1 dB point of the limiting stage U9, 24.4 dBm TX, 25 C | provisional | rf-01 compression check; the criterion (3 dB margin) is rf-01's | ana-03 |
| BP-23 | Compression point of the receive chain, at the antenna port | -13.4 | dBm | 1 dB point of U9 (TRF37A73), 25 C typical | provisional | rf-01 level table; the LNA U11 absolute maximum input is +1 dBm (review R4) | ana-03 |
| BP-24 | Input level at which the ADC clips, at the antenna port | about -29.5 | dBm | beat near 40 kHz, 25 C typical | provisional | rf-01 strong-target scenario (-30.35 dBm leaves 0.88 dB); depends on the beat frequency through the IF response | ana-04 |
| BP-25 | ADC-limited dynamic range, clip level to the noise floor in one range bin at 1 ms | 100.4 as built; 108.1 band-limited | dB | 25 C typical | provisional | BP-24 against BP-15 | ana-04 |
| BP-26 | ADC signal-to-noise ratio and full scale | 70.3 (AD9238 as drawn) | dBc | at -0.5 dBFS, 1 V peak differential | provisional | `analysis/33_rf_chain/stages.csv`; the LTC2292 value is in `analysis/11_board_1rx/adc_numbers.py` | ana-04 |
| BP-27 | 12 V input range and current | 11.4 to 12.6 V; at least 1.12 A at 11.4 V (12.8 W at 12 V) worst case; 0.61 A (7.3 W) typical at 12 V; hot-plug peak about 42 V over an assumed cable | V; A | worst case: every load at its maximum, 11.4 V, buck efficiency read at 25 C; the PA at its 22 dBm current | provisional | ana-01 and ana-12 (the efficiency from the 1.1 MHz curves with the fitted inductor's copper added once, and the FPGA core at its maximum-process current at the model's junction: ana-12 step 4; `analysis/31_power`, `sim/loads.json`, `sim/input12v.json`): a lower bound, because the QPA9501 current at the required 24.4 dBm is not on file (finding P12; without the PA floor 0.76 A); the 3 A goal and the 5 A report limit (REQ-06) are not approached; the hot-plug peak is an estimate over assumed cable values (finding P4) | ana-01 |
| BP-28 | Ambient the board operates in | 0 to 70 required; -40 to 85 goal; not met in still air: at 70 C the cooling that holds every junction limit is a film coefficient of 22 to 53 W/m^2 K (regulators, converters, ADC), 248 (FPGA) and 670 (PA), against 10 in still air | C | worst case, still air at 10 W/m^2 K (7 to 15), the board's own heating of 127 C included | verified | ana-01, corrected by ana-12 (the package term of each part is taken at the JEDEC still-air condition and does not change with the cooling, ana-12 step 1; `analysis/31_power/sim/thermal.json`, finding P9): cooling is needed at every ambient of the requirement; a junction above the model's 175 C is reported as "above 175", not as a number; the FPGA and the PA need a heat sink or a metal heat path; the upstream board in open air at a 25 C room is predicted at 97 C average with the PA at 166 C and the FPGA at 104 C if the PA is on all the time, and 82 C, 116 C and 88 C if on half the time (unmeasured); at the ambient alone 84 of 85 rated lines are inside 0 to 70 C and 5 are outside -40 to 85 C (finding T1) | ana-01 |
