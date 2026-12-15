"""TI TPS7A4901DGNR (U21) 150 mA 36 V ultra-low-noise LDO datasheet constants.

Verified directly against `datasheets/files/ti/tps7a49.pdf` (SBVS121E Rev. E, May 2015; 1-indexed PDF pages).
Note: Rec Op VIN max is 35 V (p5 Sec. 6.3; 36 V is Abs Max Sec. 6.1). Operating virtual junction TJ max is
125 C in BOTH Abs Max (Sec. 6.1) and Rec Op (Sec. 6.3).
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

SHEET = "ti-tps7a49-datasheet"
TABLE = AK.Constants()
c = TABLE.const

VIN_REC_MIN_V = c("tps7a49_vin_rec_min_v", 3.0, SHEET, 5, "Sec. 6.3 Rec Op VIN min")
VIN_REC_MAX_V = c("tps7a49_vin_rec_max_v", 35.0, SHEET, 5, "Sec. 6.3 Rec Op & Sec. 6.5 EC VIN max (36 V is Abs Max)")
VIN_ABS_MAX_V = c("tps7a49_vin_abs_max_v", 36.0, SHEET, 5, "Sec. 6.1 Abs Max IN pin to GND")

VFB_TYP_V = c("tps7a49_vfb_typ_v", 1.185, SHEET, 6, "Sec. 6.5 EC VFB typ (Eq. 2 p14, Eq. 5 p17)")
VOUT_TOL_25C = c("tps7a49_vout_tol_25c", 0.015, SHEET, 6, "Sec. 6.5 EC VOUT nominal accuracy +-1.5% at TJ=25 C")
VOUT_TOL_TEMP = c("tps7a49_vout_tol_temp", 0.025, SHEET, 6, "Sec. 6.5 EC VOUT overall accuracy +-2.5% over -40..125 C (VOUT+1 V <= VIN <= 35 V)")
IFB_TYP_A = c("tps7a49_ifb_typ_a", 3.0e-9, SHEET, 6, "Sec. 6.5 EC IFB typ (fn.3: positive flows out of device)")
IFB_MAX_A = c("tps7a49_ifb_max_a", 100.0e-9, SHEET, 6, "Sec. 6.5 EC IFB max (-40..125 C; flows out of device)")

VDO_150MA_TYP_V = c("tps7a49_vdo_150ma_typ_v", 0.333, SHEET, 6, "Sec. 6.5 EC VDO typ at 150 mA")
VDO_150MA_MAX_V = c("tps7a49_vdo_150ma_max_v", 0.600, SHEET, 6, "Sec. 6.5 EC VDO max at 150 mA (-40..125 C)")
VDO_FIG9_10MA_125C_TYP_V = c("tps7a49_vdo_fig9_10ma_125c_typ_v", 0.125, SHEET, 8, "Fig. 9 & Fig. 10 Dropout at IOUT=10 mA, TJ=125 C (~125 mV typ)", source_kind="curve")

ACCURACY_MIN_HEADROOM_V = c("tps7a49_accuracy_min_headroom_v", 1.0, SHEET, 6, "Sec. 6.5 EC overall accuracy requires VIN >= VOUT(nom) + 1 V")
TJ_OP_MAX_C = c("tps7a49_tj_op_max_c", 125.0, SHEET, 5, "Sec. 6.3 Rec Op & Sec. 6.1 Abs Max TJ max (125 C)")
TJ_ABS_MAX_C = c("tps7a49_tj_abs_max_c", 125.0, SHEET, 5, "Sec. 6.1 Abs Max operating virtual junction TJ")
