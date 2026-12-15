"""TI LMR51420YFDDCR (U17, U18, U19) 1.1 MHz FPWM synchronous buck datasheet constants.

Verified directly against `datasheets/files/ti/lmr51420.pdf` (SLUSEF6C Rev. C, Nov 2022; 1-indexed PDF pages).
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

SHEET = "ti-lmr51420-datasheet"
TABLE = AK.Constants()
c = TABLE.const

VIN_REC_MIN_V = c("lmr51420_vin_rec_min_v", 4.5, SHEET, 4, "Sec. 7.3 Rec Op VIN min (-40..150 C)")
VIN_REC_MAX_V = c("lmr51420_vin_rec_max_v", 36.0, SHEET, 4, "Sec. 7.3 Rec Op VIN max (-40..150 C)")
VIN_ABS_MAX_V = c("lmr51420_vin_abs_max_v", 38.0, SHEET, 4, "Sec. 7.1 Abs Max VIN")

VFB_TYP_V = c("lmr51420_vfb_typ_v", 0.600, SHEET, 5, "Sec. 7.5 EC Vfb reference voltage typ")
VFB_MIN_V = c("lmr51420_vfb_min_v", 0.591, SHEET, 5, "Sec. 7.5 EC Vfb min (-40..150 C, -1.5%)")
VFB_MAX_V = c("lmr51420_vfb_max_v", 0.609, SHEET, 5, "Sec. 7.5 EC Vfb max (-40..150 C, +1.5%)")
IFB_LKG_TYP_A = c("lmr51420_ifb_lkg_typ_a", 0.8e-9, SHEET, 5, "Sec. 7.5 EC IFB(LKG) typ (VFB=1.2 V)")
IFB_LKG_MAX_A = c("lmr51420_ifb_lkg_max_a", 50.0e-9, SHEET, 5, "Sec. 7.5 EC IFB(LKG) max (-40..150 C)")

FSW_TYP_HZ = c("lmr51420_fsw_typ_hz", 1.10e6, SHEET, 5, "Sec. 7.5 EC fSW2(CCM) 1.1-MHz trim typ (LMR51420YFDDCR p3)")
FSW_MIN_HZ = c("lmr51420_fsw_min_hz", 0.95e6, SHEET, 5, "Sec. 7.5 EC fSW2(CCM) min")
FSW_MAX_HZ = c("lmr51420_fsw_max_hz", 1.25e6, SHEET, 5, "Sec. 7.5 EC fSW2(CCM) max")

TJ_OP_MAX_C = c("lmr51420_tj_op_max_c", 150.0, SHEET, 4, "Sec. 7.3 Rec Op TJ max")
TJ_ABS_MAX_C = c("lmr51420_tj_abs_max_c", 150.0, SHEET, 4, "Sec. 7.1 Abs Max TJ")
