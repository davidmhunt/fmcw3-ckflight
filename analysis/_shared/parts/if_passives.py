"""Passive parts of the IF path (`analysis/if_adc/`, brd-05): tolerance, series inductance loss and self-resonance of what sits between the mixer U29 and the converter U8.

Verified against the local sheets under `datasheets/files/digikey/` (1-indexed PDF pages):
  - CMI201209U2R2KT (L12 to L15, multilayer ferrite chip inductor 2.2 uH): approval sheet p5 electrical table
  - 0402WGF499JTCE (R51 to R54 pull-ups, R97 to R100): 7th code F = +-1 % (Sec. 2.3, p2); the J is the 11th code, the power of ten (J = 10^-1, Sec. 2.4.3), so 499J = 49.9 ohm.
    The 0402WGF1001/1002/4701 parts (also F) are in `passives.py`
  - GRM1555C1H222GA01D (C13, C36, 2.2 nF C0G, +-2 %), GRM1555C1H103JE01D (C9, C16, C37, C38, 10 nF C0G, +-5 %)
  - 0402CG5R0C500NT (C33, C34, C39, C40, 5 pF C0G, +-0.25 pF), 0402CG101J500NT (C163 to C168, 100 pF C0G, +-5 %)
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

TABLE = AK.Constants()
c = TABLE.const

R499 = "dk-0402wgf499jtce"
L_SHEET = "dk-cmi201209u2r2kt"
C222 = "dk-grm1555c1h222ga01d"
C103 = "dk-grm1555c1h103je01d"
C5R0 = "dk-0402cg5r0c500nt"
C101 = "dk-0402cg101j500nt"

R0402_499_TOL = c("r0402wgf499_tol", 0.01, R499, 2, "Sec. 2.3 7th code F = +-1 % (0402WGF499JTCE: 0402 WG F 499 J T C E; the J is the 11th code 10^-1, Sec. 2.4.3, giving 49.9 ohm)")
L2R2_VALUE_UH = c("cmi201209u2r2kt_value_uh", 2.2, L_SHEET, 5, "Electrical Characteristics List: CMI201209U2R2KT inductance 2.2 uH")
L2R2_TOL = c("cmi201209u2r2kt_tol", 0.10, L_SHEET, 5, "Electrical Characteristics List: CMI201209U2R2KT tolerance +-10 % (code K)")
L2R2_Q_MIN = c("cmi201209u2r2kt_q_min", 35.0, L_SHEET, 5, "Electrical Characteristics List: CMI201209U2R2KT Q min 35 (test frequency 10 MHz)")
L2R2_RDC_MAX_OHM = c("cmi201209u2r2kt_rdc_max_ohm", 0.60, L_SHEET, 5, "Electrical Characteristics List: CMI201209U2R2KT RDC max 0.60 ohm (no typical)")
L2R2_SRF_MIN_MHZ = c("cmi201209u2r2kt_srf_min_mhz", 50.0, L_SHEET, 5, "Electrical Characteristics List: CMI201209U2R2KT self-resonant frequency min 50 MHz")
L2R2_I_RATED_MA = c("cmi201209u2r2kt_i_rated_ma", 50.0, L_SHEET, 5, "Electrical Characteristics List: CMI201209U2R2KT rated current max 50 mA")
C2N2_TOL = c("grm1555c1h222ga01d_tol", 0.02, C222, 2, "Rated value table: GRM1555C1H222GA01D C0G, 2200 pF, +/-2 %")
C10N_TOL = c("grm1555c1h103je01d_tol", 0.05, C103, 9, "Capacitance tolerance code J = +-5 % (GRM1555C1H103JE01D, 10 nF C0G)")
C0G_TEMPCO_PPM = c("grm1555c1h103je01d_tempco_ppm_c", 30.0, C103, 8, "C0G (EIA) temperature coefficient 0 +-30 ppm/C, 25 to 125 C")
C5P_TOL_PF = c("c0402cg5r0c_tol_pf", 0.25, C5R0, 4, "Capacitance tolerance code C = +-0.25 pF (0402CG5R0C500NT, 5 pF C0G)")
C100P_TOL = c("c0402cg101j_tol", 0.05, C101, 4, "Capacitance tolerance code J = +-5 % (0402CG101J500NT, 100 pF C0G)")
