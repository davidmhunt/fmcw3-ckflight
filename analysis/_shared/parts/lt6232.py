"""ADI (Linear) LT6232 (U45, quad, SSOP-16 `LT6232CGN`) low-noise op-amp datasheet constants.

Verified directly against `datasheets/files/adi/lt6232.pdf` (623012fc, the LT6230/LT6231/LT6232 family sheet; 1-indexed PDF pages,
which equal the printed page numbers). The LT6232 is the quad of the LT6231 die: one set of Electrical Characteristics
covers the three parts, and LTspice's `LTC2.lib` carries the LT6231 subcircuit only (`analysis/if_adc/sim/if_ac.cir` uses it for U45 and says so).
Most rows are given at TA = 25 C and VS = 5 V or 3.3 V; the board runs U45 from 3V3A (power.yaml: 3.14 to 3.54 V at the pin).
Where the sheet states a figure only at VS = 5 V (GBW, noise, slew rate) the entry says so: the 3.3 V value is not on the sheet.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

SHEET = "adi-lt6232-datasheet"
TABLE = AK.Constants()
c = TABLE.const

# ---- Absolute Maximum Ratings and package (p2) ------------------------------------------------------------------------
VS_ABS_MAX_V = c("lt6232_vs_abs_max_v", 12.6, SHEET, 2, "Absolute Maximum Ratings: Total Supply Voltage (V+ to V-) 12.6 V")
T_OP_MIN_C = c("lt6232_t_op_min_c", -40.0, SHEET, 2, "Absolute Maximum Ratings: Operating Temperature Range (Note 4) -40 C to 85 C (I grade); U45 is LT6232CGN, specified 0 to 70 C")
T_OP_MAX_C = c("lt6232_t_op_max_c", 85.0, SHEET, 2, "Absolute Maximum Ratings: Operating Temperature Range (Note 4) -40 C to 85 C")
TJ_MAX_C = c("lt6232_tj_max_c", 150.0, SHEET, 2, "Absolute Maximum Ratings: Junction Temperature 150 C (GN package TJMAX 150 C)")
THETA_JA_GN_C_W = c("lt6232_theta_ja_gn_c_w", 135.0, SHEET, 2, "Pin Configuration: GN package 16-lead narrow SSOP, theta JA 135 C/W")

# ---- Electrical Characteristics, TA = 25 C, VS = 5 V or 3.3 V (p3, p4) ------------------------------------------------
VOS_MAX_UV = c("lt6232_vos_max_uv", 350.0, SHEET, 3, "EC VOS Input Offset Voltage LT6232GN max 350 uV (25 C)")
IB_TYP_UA = c("lt6232_ib_typ_ua", 5.0, SHEET, 3, "EC IB Input Bias Current typ 5 uA")
IB_MAX_UA = c("lt6232_ib_max_ua", 10.0, SHEET, 3, "EC IB Input Bias Current max 10 uA")
EN_TYP_NV = c("lt6232_en_typ_nv_rthz", 1.1, SHEET, 3, "EC en Input Noise Voltage Density f = 10 kHz, VS = 5 V: typ 1.1 nV/rtHz")
EN_MAX_NV = c("lt6232_en_max_nv_rthz", 1.7, SHEET, 3, "EC en Input Noise Voltage Density f = 10 kHz, VS = 5 V: max 1.7 nV/rtHz")
IN_BAL_PA = c("lt6232_in_balanced_pa_rthz", 1.0, SHEET, 3, "EC in Input Noise Current Density, Balanced Source, f = 10 kHz, VS = 5 V, RS = 10k: typ 1 pA/rtHz (no max)")
IN_UNBAL_PA = c("lt6232_in_unbalanced_pa_rthz", 2.4, SHEET, 3, "EC in Input Noise Current Density, Unbalanced Source, f = 10 kHz, VS = 5 V, RS = 10k: typ 2.4 pA/rtHz (no max)")
RIN_DIFF_KOHM = c("lt6232_rin_diff_kohm", 7.5, SHEET, 3, "EC Input Resistance, Differential Mode 7.5 kohm typ")
RIN_CM_MOHM = c("lt6232_rin_cm_mohm", 6.5, SHEET, 3, "EC Input Resistance, Common Mode 6.5 Mohm typ")
CIN_CM_PF = c("lt6232_cin_cm_pf", 2.9, SHEET, 3, "EC CIN Input Capacitance, Common Mode 2.9 pF typ")
CIN_DIFF_PF = c("lt6232_cin_diff_pf", 7.7, SHEET, 3, "EC CIN Input Capacitance, Differential Mode 7.7 pF typ")
AVOL_3V3_10K_TYP = c("lt6232_avol_3v3_10k_typ_v_mv", 175.0, SHEET, 3, "EC AVOL Large-Signal Gain VS = 3.3 V, VO = 0.65 to 2.65 V, RL = 10k to VS/2: typ 175 V/mV")
AVOL_3V3_10K_MIN = c("lt6232_avol_3v3_10k_min_v_mv", 90.0, SHEET, 3, "EC AVOL Large-Signal Gain VS = 3.3 V, RL = 10k to VS/2: min 90 V/mV")
AVOL_3V3_1K_TYP = c("lt6232_avol_3v3_1k_typ_v_mv", 32.0, SHEET, 3, "EC AVOL Large-Signal Gain VS = 3.3 V, RL = 1k to VS/2: typ 32 V/mV")
AVOL_3V3_1K_MIN = c("lt6232_avol_3v3_1k_min_v_mv", 16.5, SHEET, 3, "EC AVOL Large-Signal Gain VS = 3.3 V, RL = 1k to VS/2: min 16.5 V/mV")
VCM_3V3_MIN_V = c("lt6232_vcm_3v3_min_v", 1.15, SHEET, 3, "EC VCM Input Voltage Range, guaranteed by CMRR, VS = 3.3 V, 0 V: min 1.15 V")
VCM_3V3_MAX_V = c("lt6232_vcm_3v3_max_v", 2.65, SHEET, 3, "EC VCM Input Voltage Range, guaranteed by CMRR, VS = 3.3 V, 0 V: max 2.65 V")
CMRR_3V3_MIN_DB = c("lt6232_cmrr_3v3_min_db", 90.0, SHEET, 3, "EC CMRR VS = 3.3 V, VCM = 1.15 V to 2.65 V: min 90 dB (typ 115 dB)")
PSRR_MIN_DB = c("lt6232_psrr_min_db", 90.0, SHEET, 4, "EC PSRR Power Supply Rejection Ratio, VS = 3 V to 10 V: min 90 dB (typ 115 dB)")
VS_MIN_V = c("lt6232_vs_min_v", 3.0, SHEET, 4, "EC Minimum Supply Voltage (Note 7) 3 V")
VOH_3V3_15MA_TYP_MV = c("lt6232_voh_3v3_15ma_typ_mv", 250.0, SHEET, 4, "EC VOH Output Voltage Swing High (Note 8), VS = 3.3 V, ISOURCE = 15 mA: typ 250 mV below V+")
VOH_3V3_15MA_MAX_MV = c("lt6232_voh_3v3_15ma_max_mv", 400.0, SHEET, 4, "EC VOH Output Voltage Swing High (Note 8), VS = 3.3 V, ISOURCE = 15 mA: max 400 mV below V+")
VOL_3V3_15MA_MAX_MV = c("lt6232_vol_3v3_15ma_max_mv", 350.0, SHEET, 4, "EC VOL Output Voltage Swing Low (Note 8), VS = 3.3 V, ISINK = 15 mA: max 350 mV above V-")
ISC_3V3_MIN_MA = c("lt6232_isc_3v3_min_ma", 25.0, SHEET, 4, "EC ISC Short-Circuit Current VS = 3.3 V: min +-25 mA")
IS_TYP_MA = c("lt6232_is_typ_ma", 3.15, SHEET, 4, "EC IS Supply Current per Amplifier typ 3.15 mA")
IS_MAX_MA = c("lt6232_is_max_ma", 3.5, SHEET, 4, "EC IS Supply Current per Amplifier max 3.5 mA")
GBW_TYP_MHZ = c("lt6232_gbw_typ_mhz", 200.0, SHEET, 4, "EC GBW Gain-Bandwidth Product, f = 1 MHz, VS = 5 V: typ 200 MHz (no min; no 3.3 V figure)")
GBW_3V_25C_MHZ = c("lt6232_gbw_3v_25c_mhz", 195.0, SHEET, 12, "Typical Performance: Gain Bandwidth and Phase Margin vs Temperature, VS = 3 V, 0 V, RL = 1k, CL = 5 pF: the lower GBW curve reads about 195 MHz at 25 C (5 V: about 208 MHz); read from a graph, no minimum on the sheet", source_kind="curve")
SR_MIN_V_US = c("lt6232_sr_min_v_us", 42.0, SHEET, 4, "EC SR Slew Rate VS = 5 V, AV = -1, RL = 1k, VO = 1.5 V to 3.5 V: min 42 V/us")
SR_TYP_V_US = c("lt6232_sr_typ_v_us", 60.0, SHEET, 4, "EC SR Slew Rate VS = 5 V, AV = -1, RL = 1k, VO = 1.5 V to 3.5 V: typ 60 V/us")
FPBW_MIN_MHZ = c("lt6232_fpbw_min_mhz", 4.8, SHEET, 4, "EC FPBW Full-Power Bandwidth VS = 5 V, VOUT = 3 Vp-p (Note 9): min 4.8 MHz")
TS_TYP_NS = c("lt6232_ts_typ_ns", 55.0, SHEET, 4, "EC tS Settling Time 0.1 %, VS = 5 V, VSTEP = 2 V, AV = -1, RL = 1k: typ 55 ns")
VOS_MATCH_MAX_UV = c("lt6232_vos_match_max_uv", 600.0, SHEET, 3, "EC Input Offset Voltage Match (Channel-to-Channel, Note 6) max 600 uV (typ 100)")
IB_MATCH_MAX_UA = c("lt6232_ib_match_max_ua", 0.9, SHEET, 3, "EC IB Match (Channel-to-Channel, Note 6) max 0.9 uA (typ 0.1)")
IOS_MAX_UA = c("lt6232_ios_max_ua", 0.6, SHEET, 3, "EC IOS Input Offset Current max 0.6 uA (typ 0.1)")
VOH_NOLOAD_TYP_MV = c("lt6232_voh_noload_typ_mv", 5.0, SHEET, 4, "EC VOH Output Voltage Swing High, No Load: typ 5 mV below V+ (VS = 5 V and 3.3 V)")
VOH_NOLOAD_MAX_MV = c("lt6232_voh_noload_max_mv", 50.0, SHEET, 4, "EC VOH Output Voltage Swing High, No Load: max 50 mV below V+ (VS = 5 V and 3.3 V)")
VOL_NOLOAD_MAX_MV = c("lt6232_vol_noload_max_mv", 40.0, SHEET, 4, "EC VOL Output Voltage Swing Low, No Load: max 40 mV above V- (VS = 5 V and 3.3 V)")
VOS_MATCH_TYP_UV = c("lt6232_vos_match_typ_uv", 100.0, SHEET, 3, "EC Input Offset Voltage Match (Channel-to-Channel, Note 6) typ 100 uV")
IB_MATCH_TYP_UA = c("lt6232_ib_match_typ_ua", 0.1, SHEET, 3, "EC IB Match (Channel-to-Channel, Note 6) typ 0.1 uA")
