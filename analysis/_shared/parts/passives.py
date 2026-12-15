"""Passive component datasheet constants: divider resistors and power-rail ferrite beads.

Verified directly against `datasheets/files/` (1-indexed PDF pages):
  - UniOhm `0402WGF*` (`datasheets/files/digikey/0402wgf6802tce.pdf`)
  - TDK `MPZ2012S101AT000` (`datasheets/files/tdk/mpz2012s101at000.pdf`)
  - Murata `BLM18PG181SN1D` (`datasheets/files/murata/blm18pg181sn1d.pdf`)
    Note: Murata publishes NO typical DCR — 0.09 ohm is max initial, 0.18 ohm is max after testing!
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

RES_SHEET = "dk-0402wgf6802tce"
FB11_SHEET = "tdk-mpz2012s101a-datasheet"
BLM18PG_SHEET = "murata-blm18pg181sn1d-datasheet"

TABLE = AK.Constants()
c = TABLE.const

# UniOhm 0402WGF* thick-film chip resistors (F = +-1%, R > 10 ohm: +-100 ppm/C, -55..155 C)
R0402_TOL = c("r0402wgf_tol", 0.01, RES_SHEET, 2, "Sec. 2.3 & Sec. 3: code F = +-1% tolerance")
R0402_TCR_PPM_C = c("r0402wgf_tcr_ppm_c", 100.0, RES_SHEET, 6, "Sec. 11: 0402 R > 10 ohm TCR +-100 ppm/C (ref t1 = +25 C)")
R0402_TREF_C = c("r0402wgf_tref_c", 25.0, RES_SHEET, 6, "Sec. 11: TCR reference temperature t1 = +25 C")
R0402_T_MIN_C = c("r0402wgf_t_min_c", -55.0, RES_SHEET, 5, "Sec. 7 Ratings: Operating Temperature -55..155 C")
R0402_T_MAX_C = c("r0402wgf_t_max_c", 155.0, RES_SHEET, 5, "Sec. 7 Ratings: Max Operating Temperature 155 C")

# TDK MPZ2012S101AT000 (FB11 on 12 V input)
FB11_DCR_MAX_OHM = c("fb11_dcr_max_ohm", 0.020, FB11_SHEET, 1, "Characteristics table: DC resistance 0.020 ohm max (no typ)")
FB11_I_RATED_85C_A = c("fb11_i_rated_85c_a", 4.0, FB11_SHEET, 1, "Rated current 4 A max up to 85 C (derates linearly to 2 A at 125 C)")
FB11_T_MAX_C = c("fb11_t_max_c", 125.0, FB11_SHEET, 1, "Operating temperature range -55..+125 C")

# Murata BLM18PG181SN1D (FB1-FB3, FB5-FB8, FB12-FB14)
BLM18PG_DCR_INIT_MAX_OHM = c("blm18pg_dcr_init_max_ohm", 0.090, BLM18PG_SHEET, 1, "Sec. 3: DC resistance 0.09 ohm max (initial values; no typ published)")
BLM18PG_DCR_POST_MAX_OHM = c("blm18pg_dcr_post_max_ohm", 0.180, BLM18PG_SHEET, 1, "Sec. 3: DC resistance 0.18 ohm max (values after testing)")
BLM18PG_I_RATED_85C_A = c("blm18pg_i_rated_85c_a", 1.5, BLM18PG_SHEET, 1, "Sec. 3: Rated current 1500 mA at 85 C (1000 mA at 125 C)")
BLM18PG_T_MAX_C = c("blm18pg_t_max_c", 125.0, BLM18PG_SHEET, 1, "Sec. 3: Operating temperature range -55..+125 C")
