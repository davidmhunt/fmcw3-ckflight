"""ADI (Linear) LTC2292 (U8, dual 12-bit 40 Msps, QFN-64 `LTC2292IUP`) datasheet constants.

Verified directly against `datasheets/files/adi/ltc2293-2292-2291.pdf` (229321fa, the LTC2293/LTC2292/LTC2291 sheet, the one saved for U8; 1-indexed
PDF pages, equal to the printed page numbers). The family sheet gives one column per part: the entries below are the LTC2292 column (40 Msps).
Dynamic figures are at AIN = -1 dBFS, 2 Vp-p input range (SENSE at VDD, which the board straps through R20 and R93), VDD = 3 V.
No SPICE model of the converter's input or its sampling switch is on file (`docs/directives/brd-05.md` Out of scope).
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

SHEET = "adi-ltc2293-2292-2291-datasheet"
TABLE = AK.Constants()
c = TABLE.const

# ---- Converter characteristics (p2) -----------------------------------------------------------------------------------
RESOLUTION_BITS = c("ltc2292_resolution_bits", 12, SHEET, 2, "Converter Characteristics: Resolution (No Missing Codes) 12 bits")
INL_MAX_LSB = c("ltc2292_inl_max_lsb", 1.4, SHEET, 2, "Converter Characteristics: Integral Linearity Error LTC2292 max 1.4 LSB (typ +-0.3)")
OFFSET_ERR_MAX_MV = c("ltc2292_offset_err_max_mv", 12.0, SHEET, 2, "Converter Characteristics: Offset Error max +-12 mV")
GAIN_ERR_MAX_PCT_FS = c("ltc2292_gain_err_max_pct_fs", 2.5, SHEET, 2, "Converter Characteristics: Gain Error, external reference, max +-2.5 %FS")
GAIN_MATCH_TYP_PCT_FS = c("ltc2292_gain_match_typ_pct_fs", 0.3, SHEET, 2, "Converter Characteristics: Gain Matching, external reference, typ +-0.3 %FS (no max)")
OFFSET_MATCH_TYP_MV = c("ltc2292_offset_match_typ_mv", 2.0, SHEET, 2, "Converter Characteristics: Offset Matching typ +-2 mV (no max)")
TRANSITION_NOISE_LSB = c("ltc2292_transition_noise_lsb_rms", 0.25, SHEET, 2, "Converter Characteristics: Transition Noise, SENSE = 1 V, typ 0.25 LSB rms")

# ---- Analog input and dynamic accuracy (p3) ---------------------------------------------------------------------------
VIN_MAX_V = c("ltc2292_vin_max_v", 1.0, SHEET, 3, "Analog Input: Analog Input Range (AIN+ - AIN-) +-0.5 V to +-1 V (the board's SENSE strap selects +-1 V)")
VIN_RANGE_MIN_V = c("ltc2292_vin_range_min_v", 0.5, SHEET, 3, "Analog Input: Analog Input Range (AIN+ - AIN-) +-0.5 V to +-1 V")
VIN_CM_MIN_V = c("ltc2292_vin_cm_min_v", 1.0, SHEET, 3, "Analog Input: Analog Input Common Mode, differential input, min 1 V")
VIN_CM_TYP_V = c("ltc2292_vin_cm_typ_v", 1.5, SHEET, 3, "Analog Input: Analog Input Common Mode, differential input, typ 1.5 V")
VIN_CM_MAX_V = c("ltc2292_vin_cm_max_v", 1.9, SHEET, 3, "Analog Input: Analog Input Common Mode, differential input, max 1.9 V")
IIN_MAX_UA = c("ltc2292_iin_max_ua", 1.0, SHEET, 3, "Analog Input: Analog Input Leakage Current 0 V < AIN < VDD max +-1 uA")
TJITTER_PS = c("ltc2292_tjitter_ps_rms", 0.2, SHEET, 3, "Analog Input: Sample-and-Hold Acquisition Delay Time Jitter 0.2 ps rms")
CMRR_DB = c("ltc2292_cmrr_db", 80.0, SHEET, 3, "Analog Input: Analog Input Common Mode Rejection Ratio 80 dB typ")
FPBW_MHZ = c("ltc2292_fpbw_mhz", 575.0, SHEET, 3, "Analog Input: Full Power Bandwidth, Figure 8 test circuit, 575 MHz typ")
SNR_5MHZ_DB = c("ltc2292_snr_5mhz_db", 71.4, SHEET, 3, "Dynamic Accuracy: SNR 5 MHz input, LTC2292 column, typ 71.4 dB (AIN = -1 dBFS; no min at 5 MHz)")
SNR_20MHZ_MIN_DB = c("ltc2292_snr_20mhz_min_db", 69.6, SHEET, 3, "Dynamic Accuracy: SNR 20 MHz input, LTC2292 column, min 69.6 dB, typ 71.3 dB (full temperature range)")
SFDR_5MHZ_DB = c("ltc2292_sfdr_5mhz_db", 90.0, SHEET, 3, "Dynamic Accuracy: SFDR 2nd or 3rd harmonic, 5 MHz input, LTC2292 column, typ 90 dB")
SFDR_20MHZ_MIN_DB = c("ltc2292_sfdr_20mhz_min_db", 74.0, SHEET, 3, "Dynamic Accuracy: SFDR 2nd or 3rd harmonic, 20 MHz input, LTC2292 column, min 74 dB (typ 90 dB)")
IMD_DB = c("ltc2292_imd_db", 90.0, SHEET, 3, "Dynamic Accuracy: IMD fIN = Nyquist, Nyquist + 1 MHz, typ 90 dB")
CROSSTALK_DB = c("ltc2292_crosstalk_db", -110.0, SHEET, 3, "Dynamic Accuracy: Crosstalk fIN = Nyquist typ -110 dB")

# ---- Internal reference and supply (p4, p5) ---------------------------------------------------------------------------
VCM_OUT_TYP_V = c("ltc2292_vcm_out_typ_v", 1.5, SHEET, 4, "Internal Reference Characteristics: VCM Output Voltage, IOUT = 0, typ 1.500 V")
VCM_OUT_MIN_V = c("ltc2292_vcm_out_min_v", 1.475, SHEET, 4, "Internal Reference Characteristics: VCM Output Voltage min 1.475 V")
VCM_OUT_MAX_V = c("ltc2292_vcm_out_max_v", 1.525, SHEET, 4, "Internal Reference Characteristics: VCM Output Voltage max 1.525 V")
VCM_OUT_R_OHM = c("ltc2292_vcm_out_r_ohm", 4.0, SHEET, 4, "Internal Reference Characteristics: VCM Output Resistance, -1 mA < IOUT < 1 mA, typ 4 ohm")
VDD_MIN_V = c("ltc2292_vdd_min_v", 2.7, SHEET, 5, "Power Requirements: VDD Analog Supply Voltage min 2.7 V (recommended operating conditions)")
VDD_MAX_V = c("ltc2292_vdd_max_v", 3.4, SHEET, 5, "Power Requirements: VDD Analog Supply Voltage max 3.4 V")
OVDD_MAX_V = c("ltc2292_ovdd_max_v", 3.6, SHEET, 5, "Power Requirements: OVDD Output Supply Voltage max 3.6 V")
IVDD_TYP_MA = c("ltc2292_ivdd_typ_ma", 78.0, SHEET, 5, "Power Requirements: IVDD Supply Current, both ADCs at fS(MAX), LTC2292 typ 78 mA")
IVDD_MAX_MA = c("ltc2292_ivdd_max_ma", 95.0, SHEET, 5, "Power Requirements: IVDD Supply Current, both ADCs at fS(MAX), LTC2292 max 95 mA")
FS_MAX_HZ = c("ltc2292_fs_max_hz", 40.0e6, SHEET, 5, "Timing Characteristics: fs Sampling Frequency LTC2292 max 40 MHz")
T_OP_MIN_C = c("ltc2292_t_op_min_c", -40.0, SHEET, 2, "Absolute Maximum Ratings: Operating Temperature Range LTC2292I -40 C to 85 C")
T_OP_MAX_C = c("ltc2292_t_op_max_c", 85.0, SHEET, 2, "Absolute Maximum Ratings: Operating Temperature Range LTC2292I -40 C to 85 C")
VDD_ABS_MAX_V = c("ltc2292_vdd_abs_max_v", 4.0, SHEET, 2, "Absolute Maximum Ratings: Supply Voltage (VDD) 4 V")
AIN_ABS_OVER_V = c("ltc2292_ain_abs_over_v", 0.3, SHEET, 2, "Absolute Maximum Ratings: Analog Input Voltage (Note 3) -0.3 V to (VDD + 0.3 V)")

# ---- Input circuit and drive (p16, p17), read from Figure 2 and the text ----------------------------------------------
CSAMPLE_PF = c("ltc2292_csample_pf", 4.0, SHEET, 16, "Figure 2 Equivalent Input Circuit: CSAMPLE 4 pF per input", source_kind="curve")
CPARASITIC_PF = c("ltc2292_cparasitic_pf", 1.0, SHEET, 16, "Figure 2 Equivalent Input Circuit: CPARASITIC 1 pF per input", source_kind="curve")
RON_OHM = c("ltc2292_ron_ohm", 15.0, SHEET, 16, "Figure 2 Equivalent Input Circuit: 15 ohm in series with each input (the sampling switch; Figure 2 gives no tolerance)", source_kind="curve")
SRC_Z_REC_MAX_OHM = c("ltc2292_src_z_rec_max_ohm", 100.0, SHEET, 17, "Input Drive Impedance: for best performance a source impedance of 100 ohm or less for each input", source_kind="derived")
AIN_LATCHUP_MA = c("ltc2292_ain_latchup_ma", 100.0, SHEET, 5, "Note 3: analog input pins taken below GND or above VDD are clamped by internal diodes; the part can handle input currents of greater than 100 mA below GND or above VDD without latchup (no rated continuous clamp current)")
TL_DCS_OFF_MIN_NS = c("ltc2292_tl_dcs_off_min_ns", 11.8, SHEET, 5, "Timing Characteristics: tL CLK Low Time, LTC2292 column, duty cycle stabilizer OFF, min 11.8 ns (typ 12.5 ns); the input is sampled while CLK is low (p16). Not the board's strap: MODE at 2/3 VDD turns the stabilizer on (p12)")
TL_DCS_ON_MIN_NS = c("ltc2292_tl_dcs_on_min_ns", 5.0, SHEET, 5, "Timing Characteristics: tL CLK Low Time, LTC2292 column, duty cycle stabilizer ON (Note 7), min 5 ns (typ 12.5 ns): the least low time the clock INPUT may have, not the track time (the stabilizer regenerates the falling edge)")
TL_TYP_NS = c("ltc2292_tl_typ_ns", 12.5, SHEET, 5, "Timing Characteristics: tL CLK Low Time, LTC2292 column, typ 12.5 ns (both rows: stabilizer off and on)")
DCS_INTERNAL_DUTY = c("ltc2292_dcs_internal_duty", 0.5, SHEET, 21, "Applications Information, Maximum and Minimum Conversion Rates: with the duty cycle stabilizer on, the rising edge samples, the falling edge of CLK is ignored and the internal falling edge is generated by a phase-locked loop; input duty cycle 40 to 60 % and the stabilizer maintains a constant 50 % internal duty cycle (no tolerance given)", source_kind="derived")
