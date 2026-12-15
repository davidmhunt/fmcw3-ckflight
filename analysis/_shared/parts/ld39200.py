"""ST LD39200 (U22/U23/U24 LD39200DPUR ADJ; U25 LD39200PU33R 3.3 V) 2 A LDO datasheet constants.

Verified directly against `datasheets/files/st/ld39200.pdf` (DS10079 Rev 3, Sept 2018; 1-indexed PDF pages).
Note: Table 5 (p6) gives I_ADJ = 100 nA in the Typ. column with NO Max. specified; accuracy tables are
characterized at VIN = VOUT + 1.0 V, IOUT = 10 mA.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

SHEET = "st-ld39200-datasheet"
TABLE = AK.Constants()
c = TABLE.const

VIN_REC_MIN_V = c("ld39200_vin_rec_min_v", 1.25, SHEET, 6, "Table 5 (ADJ p6) & Table 6 (Fixed p7) VIN operating min")
VIN_REC_MAX_V = c("ld39200_vin_rec_max_v", 6.0, SHEET, 6, "Table 5 (ADJ p6) & Table 6 (Fixed p7) VIN operating max")
VIN_ABS_MAX_V = c("ld39200_vin_abs_max_v", 7.0, SHEET, 5, "Table 3 Abs Max VIN")

VADJ_TYP_V = c("ld39200_vadj_typ_v", 0.500, SHEET, 6, "Table 5 VADJ typ")
VADJ_TOL_25C = c("ld39200_vadj_tol_25c", 0.01, SHEET, 6, "Table 5 VADJ accuracy +-1.0% at TJ=25 C")
VADJ_TOL_TEMP = c("ld39200_vadj_tol_temp", 0.02, SHEET, 6, "Table 5 VADJ accuracy +-2.0% over -40..125 C (at VIN=VOUT+1 V)")
IADJ_TYP_A = c("ld39200_iadj_typ_a", 100.0e-9, SHEET, 6, "Table 5 IADJ = 100 nA TYP over -40..125 C (no max specified)")

VOUT_3V3_NOM_V = c("ld39200_vout_3v3_nom_v", 3.300, SHEET, 7, "Table 6 fixed 3.3 V (LD39200PU33R, Table 11 p24)")
VOUT_FIXED_TOL_TEMP = c("ld39200_vout_fixed_tol_temp", 0.02, SHEET, 7, "Table 6 fixed VOUT accuracy +-2.0% over -40..125 C (at VIN=VOUT+1 V)")

VDO_ADJ_2A_2V5_TYP_V = c("ld39200_vdo_adj_2a_2v5_typ_v", 0.135, SHEET, 6, "Table 5 VDROP typ at VIN=2.5 V, IOUT=2 A (-40..125 C)")
VDO_ADJ_2A_5V3_TYP_V = c("ld39200_vdo_adj_2a_5v3_typ_v", 0.110, SHEET, 6, "Table 5 VDROP typ at VIN=5.3 V, IOUT=2 A (-40..125 C)")
VDO_FIXED_2A_TYP_V = c("ld39200_vdo_fixed_2a_typ_v", 0.130, SHEET, 7, "Table 6 VDROP typ at VOUT=3.3 V, IOUT=2 A (-40..125 C)")
VDO_MAX_V = c("ld39200_vdo_max_v", 0.250, SHEET, 6, "Table 5 (p6) & Table 6 (p7) VDROP max at 2 A over -40..125 C")
VDO_FIG9_1A_125C_TYP_V = c("ld39200_vdo_fig9_1a_125c_typ_v", 0.085, SHEET, 11, "Fig. 9 Dropout vs. temperature (VIN=2.5 V, IOUT=1 A): 85 mV typ at 125 C", source_kind="curve")
VDO_FIG10_2A_125C_TYP_V = c("ld39200_vdo_fig10_2a_125c_typ_v", 0.171, SHEET, 11, "Fig. 10 Dropout vs. temperature (VIN=2.5 V, IOUT=2 A): 171 mV typ at 125 C", source_kind="curve")

ACCURACY_MIN_HEADROOM_V = c("ld39200_accuracy_min_headroom_v", 1.0, SHEET, 6, "Tables 5 & 6 test condition: VIN = VOUT + 1.0 V")
SVR_500KHZ_DB = c("ld39200_svr_500khz_db", 50.0, SHEET, 6, "Table 5 SVR typ at f=500 kHz, VIN=VOUT+0.5 V, COUT=10 uF")
SVR_1MHZ_DB = c("ld39200_svr_1mhz_db", 40.0, SHEET, 6, "Table 5 SVR typ at f=1 MHz, VIN=VOUT+0.5 V, COUT=10 uF")
RTHJA_DFN6_C_W = c("ld39200_rthja_dfn6_c_w", 55.0, SHEET, 5, "Table 4 RTHJA DFN6 (3x3 mm, U25 LD39200PU33R) junction-to-ambient")
RTHJC_DFN6_C_W = c("ld39200_rthjc_dfn6_c_w", 10.0, SHEET, 5, "Table 4 RTHJC DFN6 (3x3 mm) junction-to-case")
RTHJA_DFN8_C_W = c("ld39200_rthja_dfn8_c_w", 40.0, SHEET, 5, "Table 4 RTHJA DFN8 (4x4 mm, U22/U23/U24 LD39200DPUR) junction-to-ambient")
RTHJC_DFN8_C_W = c("ld39200_rthjc_dfn8_c_w", 4.0, SHEET, 5, "Table 4 RTHJC DFN8 (4x4 mm) junction-to-case")
TJ_OP_MAX_C = c("ld39200_tj_op_max_c", 125.0, SHEET, 5, "Table 3 TJ-OP max (-40..125 C)")
TJ_ABS_MAX_C = c("ld39200_tj_abs_max_c", 150.0, SHEET, 5, "Table 3 TJ-MAX abs max")
