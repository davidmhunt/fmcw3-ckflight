"""TI LP5907MFX-3.0/NOPB (U20, U39) 250 mA low-noise SOT-23-5 LDO datasheet constants.

Verified directly against `datasheets/files/ti/lp5907.pdf` (SNVS798Q Rev. Q, July 2025; 1-indexed PDF pages).
Note: For SOT-23 package at 250 mA, Sec. 5.5 (p5) gives 250 mV max and NO typ value (120 mV typ / 200 mV max
is DSBGA only); Fig. 5-18 (p9) is 25 C only — no dropout-vs-temperature curve is published.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

SHEET = "ti-lp5907-datasheet"
TABLE = AK.Constants()
c = TABLE.const

VIN_REC_MIN_V = c("lp5907_vin_rec_min_v", 2.2, SHEET, 4, "Sec. 5.3 Rec Op VIN min")
VIN_REC_MAX_V = c("lp5907_vin_rec_max_v", 5.5, SHEET, 4, "Sec. 5.3 Rec Op VIN max")
VIN_ABS_MAX_V = c("lp5907_vin_abs_max_v", 6.0, SHEET, 4, "Sec. 5.1 Abs Max VIN")

VOUT_3V0_NOM_V = c("lp5907_vout_3v0_nom_v", 3.000, SHEET, 5, "LP5907MFX-3.0 fixed 3.0 V nominal")
VOUT_TOL_TEMP = c("lp5907_vout_tol_temp", 0.02, SHEET, 5, "Sec. 5.5 EC dVOUT +-2% for VOUT>=1.8 V over -40..125 C (fn.2 p6; VIN=VOUT+1 V..5.5 V)")

VDO_100MA_TYP_V = c("lp5907_vdo_100ma_typ_v", 0.050, SHEET, 5, "Sec. 5.5 EC VDO typ at 100 mA (no max)")
VDO_SOT23_250MA_MAX_V = c("lp5907_vdo_sot23_250ma_max_v", 0.250, SHEET, 5, "Sec. 5.5 EC VDO max at 250 mA for SOT-23/X2SON (no typ listed)")
VDO_FIG518_250MA_25C_V = c("lp5907_vdo_fig518_250ma_25c_v", 0.128, SHEET, 9, "Fig. 5-18 Dropout vs Load Current at VOUT=2.8 V, TA=25 C (no temp curve)", source_kind="curve")

ACCURACY_MIN_HEADROOM_V = c("lp5907_accuracy_min_headroom_v", 1.0, SHEET, 5, "Sec. 5.5 EC accuracy test condition VIN=(VOUT+1 V)..5.5 V")
TA_REC_MAX_C = c("lp5907_ta_rec_max_c", 85.0, SHEET, 4, "Sec. 5.3 Rec Op TA max")
TJ_OP_MAX_C = c("lp5907_tj_op_max_c", 125.0, SHEET, 4, "Sec. 5.3 Rec Op TJ max")
TJ_ABS_MAX_C = c("lp5907_tj_abs_max_c", 150.0, SHEET, 4, "Sec. 5.1 Abs Max TJMAX")
