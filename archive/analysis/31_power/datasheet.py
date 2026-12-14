"""Every datasheet constant of the power analysis, once (ana-12 step 6).

A constant is defined here with the manifest id of its sheet and the PDF page it is read from (the page index of the
file in datasheets/manifest.yaml, not the printed number). The models (bucks, loads, currents, regulators, thermal, vccint,
input12v) import their values from here, and the tests import the same names, so a test of the physics that needs the sheet's
figure reads the figure the model reads and a changed figure changes both; what the tests then check is the equation, or a
second method, not a re-typed number. `SRC[name]` is `(manifest id, page, what the sheet says)`; tests/test_power.py checks
that every entry names a manifest id and an integer page.

Not here: figures read from a graph (the efficiency curves of loads.py, the DC-bias curve of dcbias_cl21a106.csv,
Figure 9 and 10 readings of regulators.py: each carries its reading error where it is used), the part-by-part rating table of
temperature_audit.py (its own table of one sheet per part class, ~100 rows, with its page in every row), and assumptions
(PROCESS_MAX, the cable of input12v.py), which are not datasheet figures.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
import analysis_kit  # noqa: E402

TABLE = analysis_kit.Constants()     # the table, value + sheet + page (tools/analysis_kit.py; lookup(name) for the tests)
SRC = TABLE.src
const = TABLE.const


# ---- sheets ------------------------------------------------------------------------------------------------------------
LMR = "ti-lmr51420-datasheet"
IND = "coilank-aps-series-datasheet"           # the APS series sheet; the APS0650 rows are on p6, the land pattern on p1
LP = "ti-lp5907-datasheet"
LD = "st-ld39200-datasheet"
TPS = "ti-tps7a49-datasheet"
TDK = "tdk-mpz2012s101a-datasheet"
QPA = "qorvo-qpa9501-datasheet"
LTC = "adi-ltc2293-2292-2291-datasheet"
LTC_THERMAL = "adi-ltc2292-datasheet"
DS181 = "amd-ds181-artix7-datasheet"
UG475 = "amd-ug475-pkg-pinout"
RES = "dk-0402wgf6802tce"
CAP = "samsung-cl21a106kaynnne-sheet"
KT = "kento-kt-0603-led-datasheet"
CUI = "cui-pj-102ah-datasheet"

# ---- LMR51420 (SLUSEF6C) -----------------------------------------------------------------------------------------------
LMR_VFB = const("LMR_VFB", dict(min=0.591, typ=0.6, max=0.609), LMR, 5, "Vfb 0.591 / 0.600 / 0.609 V")
LMR_FSW = {
    "Y": dict(label="1.1 MHz", min=0.95e6, typ=1.10e6, max=1.25e6,
              src=const("LMR_FSW_Y", "p5 fSW2(CCM) 0.95 / 1.1 / 1.25 MHz", LMR, 5, "fSW2(CCM), the 1.1 MHz variant (YF)")),
    "X": dict(label="500 kHz", min=0.45e6, typ=0.50e6, max=0.56e6,
              src=const("LMR_FSW_X", "p5 fSW1(CCM) 450 / 500 / 560 kHz", LMR, 5, "fSW1(CCM), the 500 kHz variant (XF)")),
}
LMR_TON_MIN = const("LMR_TON_MIN", 70e-9, LMR, 5, "tON(min) 70 ns typical at VIN 12 V, IOUT 2 A; no minimum or maximum")
LMR_TOFF_MIN = const("LMR_TOFF_MIN", 150e-9, LMR, 5, "tOFF(min) 150 ns typical at VIN 4.5 V")
LMR_RDS_HS = const("LMR_RDS_HS", 0.12, LMR, 5, "high-side RDS(on) 120 mohm at TJ 25 C")
LMR_RDS_LS = const("LMR_RDS_LS", 0.07, LMR, 5, "low-side RDS(on) 70 mohm at TJ 25 C")
LMR_I_RATING = const("LMR_I_RATING", 2.0, LMR, 1, "2 A converter")
LMR_K_RANGE = const("LMR_K_RANGE", (0.2, 0.6), LMR, 18, "K_IND 20 to 60 % of maximum IOUT (section 9.2.2.3)")
LMR_ILIM = const("LMR_ILIM", dict(min=2.7, typ=3.5, max=5.1), LMR, 5, "IHS_PK(OC) high-side peak current limit 2.7 / 3.5 / 5.1 A")
LMR_ILS = const("LMR_ILS", dict(min=1.7, typ=2.5, max=3.4), LMR, 5, "ILS_V(OC) low-side valley current limit 1.7 / 2.5 / 3.4 A")
LMR_VIN_OP_MAX = const("LMR_VIN_OP_MAX", 36.0, LMR, 4, "recommended VIN 4.5 to 36 V")
LMR_VIN_ABS_MAX = const("LMR_VIN_ABS_MAX", 38.0, LMR, 4, "absolute maximum VIN 38 V")
LMR_VIN_ABS_MIN = const("LMR_VIN_ABS_MIN", -0.3, LMR, 4, "absolute minimum VIN -0.3 V")
LMR_THETA_JB = const("LMR_THETA_JB", 23.3, LMR, 5, "RthJB 23.3 C/W (psiJB 23.0; RthJA 107.8 is not used)")
LMR_TJ_MAX = const("LMR_TJ_MAX", 150.0, LMR, 4, "TJ -40 to 150 C")
LMR_CIN_REC_UF = const("LMR_CIN_REC_UF", 4.7, LMR, 19, "9.2.2.6 high-frequency decoupling capacitor 4.7 uF or higher")
# Tables 9-1 and 9-2: the validated L and COUT pairs, ceramic COUT, rated 16 V (3.3 and 5 V rows)
LMR_TABLE_9 = const("LMR_TABLE_9", {"X": {3.3: (8.2, 2 * 22.0), 5.0: (10.0, 2 * 22.0)},
                                    "Y": {3.3: (3.3, 2 * 10.0), 5.0: (4.7, 2 * 10.0)}},
                    LMR, 16, "Tables 9-1 (500 kHz) and 9-2 (1100 kHz): L in uH, COUT in uF")

# ---- the inductor, APS0650M330A (APS series sheet) ---------------------------------------------------------------------
IND_L_UH = const("IND_L_UH", 33.0, IND, 6, "APS0650M330A inductance 33 uH")
IND_DCR_MAX = const("IND_DCR_MAX", 0.178, IND, 6, "APS0650M330A DC resistance 178 mohm maximum")
IND_IRMS = const("IND_IRMS", 2.32, IND, 6, "APS0650M330A Irms 2.32 A (about 40 C rise; definition p1)")
IND_ISAT = const("IND_ISAT", 3.53, IND, 6, "APS0650M330A Isat 3.53 A (L about 40 % lower; definition p1), typical only")
IND_TOL = const("IND_TOL", 0.20, IND, 2, "part number code M = +-20 %")
IND_L_AT_ISAT = const("IND_L_AT_ISAT", 0.60, IND, 1, "L drops about 40 % at Isat")
# the pass marks of the loads: the fractions are the analysis's rule (peak within 60 % of Isat, DC within 2/3 of Irms), not the sheet's
PEAK_FRAC, DC_FRAC = 0.60, 2.0 / 3.0
# the APS0650 rows of p6: L uH -> (part number, DCR max ohm, Irms A typ, Isat A typ)
APS0650 = const("APS0650", {2.2: ("APS0650M2R2A", 0.0123, 10.1, 14.14), 3.3: ("APS0650M3R3A", 0.0217, 8.58, 12.12),
                            4.7: ("APS0650M4R7A", 0.0247, 7.07, 10.1), 6.8: ("APS0650M6R8A", 0.041, 5.5, 7.07),
                            8.2: ("APS0650M8R2A", 0.048, 5.05, 6.7), 10.0: ("APS0650M100A", 0.0543, 4.55, 6.55),
                            15.0: ("APS0650M150A", 0.085, 3.1, 4.5), 22.0: ("APS0650M220A", 0.138, 2.52, 4.04),
                            33.0: ("APS0650M330A", 0.178, 2.32, 3.53)}, IND, 6, "the APS0650 rows")
assert APS0650[IND_L_UH][1:] == (IND_DCR_MAX, IND_IRMS, IND_ISAT)

# ---- passives ----------------------------------------------------------------------------------------------------------
R_TCR = const("R_TCR", 100e-6, RES, 6, "0402, R > 10 ohm, 100 ppm/C")
R_T_MAX_C = const("R_T_MAX_C", 155.0, RES, 5, "operating temperature to 155 C")
X5R_TCC = const("X5R_TCC", 0.15, CAP, 1, "X5R, -55 to 85 C, within +-15 %")
X5R_MAX_C = const("X5R_MAX_C", 85.0, CAP, 1, "X5R upper category temperature 85 C")
CAP_TOL_LETTER = const("CAP_TOL_LETTER", {"K": 0.10, "M": 0.20, "J": 0.05}, CAP, 1, "part number field 5: K +-10 %, M +-20 %")
CAP_RATED_V = const("CAP_RATED_V", 25.0, "dk-cl21a106kaynnne", 1, "CL21A106KAYNNNE rated 25 V")
FB11_I_RATED = const("FB11_I_RATED", 4.0, TDK, 1, "MPZ2012S101AT000 rated current 4 A")
FB11_DCR_MAX = const("FB11_DCR_MAX", 0.020, TDK, 1, "MPZ2012S101AT000 DC resistance 0.020 ohm maximum")
LED_VF = const("LED_VF", dict(min=1.8, max=2.4), KT, 3, "KT-0603R VF 1.8 to 2.4 V at 20 mA (no typical)")
JACK_V_RATED = const("JACK_V_RATED", 24.0, CUI, 1, "rated input voltage 24 Vdc")

# ---- the linear regulators ---------------------------------------------------------------------------------------------
LP_IOUT_MAX = const("LP_IOUT_MAX", 0.250, LP, 4, "5.3 IOUT 0 to 250 mA")
LP_VIN_OP = const("LP_VIN_OP", (2.2, 5.5), LP, 4, "5.3 VIN 2.2 to 5.5 V")
LP_VOUT_TOL = const("LP_VOUT_TOL", 0.02, LP, 5, "5.5 output voltage tolerance -2 to 2 %")
LP_VDO_MAX = const("LP_VDO_MAX", 0.250, LP, 5, "5.5 VDO at 250 mA, SOT-23: 250 mV maximum (no typical)")
LP_IQ = const("LP_IQ", [(0.0, 12e-6, 25e-6), (0.250, 250e-6, 425e-6)], LP, 5, "5.5 IQ typ / max at 0 and 250 mA")
LP_ISC_MIN = const("LP_ISC_MIN", 0.250, LP, 5, "5.5 ISC 250 mA minimum at 25 C")
LP_RTH_JA = const("LP_RTH_JA", 193.4, LP, 5, "5.4 RthJA 193.4 C/W (DBV, SOT-23)")
LP_THETA_JB = const("LP_THETA_JB", 45.8, LP, 5, "5.4 thetaJB 45.8 C/W (DBV)")
LP_TJ_MAX = const("LP_TJ_MAX", 125.0, LP, 4, "5.3 TJ -40 to 125 C")
LP_COUT = const("LP_COUT", (0.7, 10.0), LP, 6, "5.6 COUT 0.7 min, 10 max uF")

TPS_IOUT_MAX = const("TPS_IOUT_MAX", 0.150, TPS, 5, "6.3 IOUT 0 to 150 mA")
TPS_VIN_OP = const("TPS_VIN_OP", (3.0, 35.0), TPS, 5, "6.3 VIN 3 to 35 V")
TPS_VIN_ABS_MAX = const("TPS_VIN_ABS_MAX", 36.0, TPS, 5, "6.1 IN to GND -0.3 to 36 V")
TPS_VIN_ABS_MIN = const("TPS_VIN_ABS_MIN", -0.3, TPS, 5, "6.1 IN to GND -0.3 to 36 V")
TPS_CIN_MIN = const("TPS_CIN_MIN", 2.2, TPS, 5, "6.3 CIN 2.2 uF minimum, 10 uF nominal")
TPS_VFB = const("TPS_VFB", 1.185, TPS, 6,
                "6.5 VFB 1.185 V typ: the divider's reference (equation 2, p14), the one value used throughout; the 1.188 V "
                "VREF is the NR/SS-pin reference and 1.194 V on p1 is the lowest settable output")
TPS_VOUT_TOL = const("TPS_VOUT_TOL", 0.025, TPS, 6, "6.5 overall accuracy -2.5 to 2.5 % of VOUT")
TPS_VDO = const("TPS_VDO", dict(typ=0.333, max=0.600), TPS, 6, "6.5 VDO at IOUT 150 mA: 333 typ / 600 max mV")
TPS_COUT_MIN = const("TPS_COUT_MIN", 2.2, TPS, 5, "6.3 COUT 2.2 to 10 uF")
TPS_THETA_JB = const("TPS_THETA_JB", 37.4, TPS, 6, "DGN RthJB 37.4 C/W (RthJA 63.4 is not used)")
TPS_TJ_MAX = const("TPS_TJ_MAX", 125.0, TPS, 5, "TJ -40 to 125 C")

LD_IOUT_MAX = const("LD_IOUT_MAX", 2.0, LD, 1, "2 A guaranteed output current")
LD_VIN_OP = const("LD_VIN_OP", (1.25, 6.0), LD, 6, "Table 5 VIN 1.25 to 6.0 V (absolute maximum 7 V, Table 3, p5)")
LD_VADJ = const("LD_VADJ", 0.5, LD, 6, "Table 5 VADJ 0.5 V typ, +-2 % over TJ -40 to 125 C")
LD_VOUT_TOL = const("LD_VOUT_TOL", 0.02, LD, 6, "Table 5 VADJ +-2 % over TJ -40 to 125 C; Table 6 (p7) fixed 3.3 V +-2 %")
LD_VDO = const("LD_VDO", dict(typ=0.135, typ_fixed=0.130, max=0.250), LD, 6,
               "Table 5 VDROP at 2 A: 135 typ / 250 max mV; Table 6 (p7) fixed 3.3 V: 130 typ / 250 max")
LD_IQ = const("LD_IQ", [(0.0, 100e-6, 300e-6), (2.0, 1e-3, 3e-3)], LD, 7, "Table 5 IQ typ / max at 0 and 2 A")
LD_RTH_JA = const("LD_RTH_JA", {"DFN8 4x4": 40.0, "DFN6 3x3": 55.0}, LD, 5, "Table 4 RthJA 40 (DFN8 4x4), 55 (DFN6 3x3) C/W")
LD_RTH_JC = const("LD_RTH_JC", {"DFN8 4x4": 4.0, "DFN6 3x3": 10.0}, LD, 5, "Table 4 RthJC 4 (DFN8 4x4), 10 (DFN6 3x3) C/W")
LD_TJ_MAX = const("LD_TJ_MAX", 125.0, LD, 5, "Table 3 TJ-OP -40 to 125 C")
LD_COUT = const("LD_COUT", (1.0, 22.0), LD, 13, "Figure 20 stability plan: COUT 1 to 22 uF (read from the plot)")

# ---- the loads of the regulators and the hot parts ---------------------------------------------------------------------
QPA_FLOOR = const("QPA_FLOOR", dict(at_dbm=22.0, typ_mA=520.0, max_mA=650.0), QPA, 2,
                  "total supply current 520 typ / 650 max mA at the 22 dBm output level it is specified for")
QPA_THETA_JC = const("QPA_THETA_JC", 17.0, QPA, 2, "thermal resistance junction to backside paddle 17 C/W")
QPA_TJ_MAX = const("QPA_TJ_MAX", 170.0, QPA, 2, "absolute maximum Tj 170 C for more than 10^6 hours MTTF")
LTC_IVDD = const("LTC_IVDD", dict(typ=78, max=95), LTC, 5, "IVDD 78 typ / 95 max mA, both ADCs at 40 MHz")
LTC_THETA_JA = const("LTC_THETA_JA", 20.0, LTC_THERMAL, 2, "64-lead 9 x 9 mm QFN thetaJA 20 C/W")
LTC_TJ_MAX = const("LTC_TJ_MAX", 125.0, LTC_THERMAL, 2, "TJMAX 125 C")
FPGA_THETA_JB = const("FPGA_THETA_JB", 6.9, UG475, 310, "Table 5-1 FT/FTG256 17 x 17 XC7A100T thetaJB 6.9 C/W (thetaJA 18.2)")
FPGA_THETA_JA = const("FPGA_THETA_JA", 18.2, UG475, 310, "Table 5-1 thetaJA 18.2 C/W (JEDEC four-layer board)")
FPGA_TJ_MAX = const("FPGA_TJ_MAX", 100.0, DS181, 3, "Tj operating range, industrial grade -40 to 100 C (MPN -1FTG256I)")
FPGA_ICCINTQ = const("FPGA_ICCINTQ", 155.0, DS181, 5, "Table 5 ICCINTQ 155 mA, XC7A100T -1, 1.0 V, typical, 85 C Tj")
FPGA_ICCBRAMQ = const("FPGA_ICCBRAMQ", 4.0, DS181, 7, "Table 5 ICCBRAMQ 4 mA, same condition")
FPGA_STATIC_TJ_C = const("FPGA_STATIC_TJ_C", 85.0, DS181, 7, "Table 5 note 1: typical values at nominal voltage, 85 C junction temperature")
FPGA_ICCINT_ON = const("FPGA_ICCINT_ON", 170.0, DS181, 8, "Table 6 power-on ICCINTMIN = ICCINTQ + 170 mA")
FPGA_ICCBRAM_ON = const("FPGA_ICCBRAM_ON", 60.0, DS181, 8, "Table 6 power-on ICCBRAMMIN = ICCBRAMQ + 60 mA")
