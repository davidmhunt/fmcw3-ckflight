"""brd-02 step 2: junction-to-ambient, junction-to-case and junction-to-board thermal resistance of every heat-making
part, each with its PDF page, the board it was measured on and its `source_kind`.

Every number is read from the sheet of the part's own MPN (`datasheets/manifest.yaml` id, 1-indexed PDF page) and
registered in a `tools/analysis_kit.Constants` table, so `verify_pdf_tables` checks each `table` entry against the page.
`source_kind` is the kit's: `table` (read from a table or the absolute-maximum list) or `derived` (computed from sheet
numbers; the row's note says how). A part whose sheet gives no thermal resistance has `source_kind` None on the missing
term and is a flagged row (`flag`): nothing is invented for it.

What a number means (the split between a package term and a board term is Step 3's, not this step's):

  theta_ja   junction to ambient on the vendor's test board. The board is the vendor's, not ours: it carries the
             copper spreading of that board inside it, so Step 3 must not add this board's copper a second time.
  theta_jc   junction to case. `jc_to` says where: `pad` (soldered exposed paddle: a package term, heat goes into the
             board), `top` (case top: heat that leaves through the air, not a board path) or `case`.
  theta_jb   junction to board (TI, AMD): to the board under the package, measured on the vendor's board.
  package_term  the one number Step 4 adds to the local temperature, `Tj = T_local + P * package_term`. Rule: the
             junction-to-pad `theta_jc` where the sheet gives one for a soldered paddle, otherwise `theta_jb`, otherwise
             None (a flag: only `theta_ja` is known and the split is Step 3's). `package_term_basis` names which.

U30 is taken at its MPN, XC7A100T-1FTG256I (the netlist MPN, and parts/inventory.csv line 8, 4 bought); the value field
reads -1FTG256C. The industrial grade holds the 100 C junction limit (DS181 p3); a commercial part would be 85 C.
`U30_GRADE` carries both; the limit applied is the "I" one and the row says so.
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

# manifest ids
ADF = "adi-adf4158-datasheet"
HMC = "adi-hmc431lp4-datasheet"
QPA = "qorvo-qpa9501-datasheet"
SKY = "skyworks-sky65404-datasheet"
TRF = "ti-trf37a73-datasheet"
LMR = "ti-lmr51420-datasheet"
LP59 = "ti-lp5907-datasheet"
LD39 = "st-ld39200-datasheet"
ADL = "adi-adl5802-datasheet"
UG475 = "amd-ug475-pkg-pinout"
DS181 = "amd-ds181-artix7-datasheet"
MCH93 = "microchip-93lc46b-datasheet"
FTDI = "ftdi-ft2232h-datasheet"
WIN = "winbond-w25q128jv-datasheet"
LT62 = "adi-lt6232-datasheet"
TLV = "ti-tlv172-datasheet"
LTC = "adi-ltc2293-2292-2291-datasheet"
PL13 = "microchip-pl133-37-datasheet"
EPS = "epson-tg2520smn-datasheet"
TPS49 = "ti-tps7a49-datasheet"
TPS38 = "ti-tps3808-datasheet"

SPRA = ("not stated in the sheet beyond its reference to TI's IC Package Thermal Metrics report (SPRA953); a JEDEC-style "
        "board, layers not given")

# ---- adf4158 U1 ---------------------------------------------------------------------------------------------------
c("adf4158_theta_ja_c_per_w", 30.4, ADF, 7, "Absolute Maximum Ratings: LFCSP theta JA thermal impedance 30.4 C/W (paddle soldered)", symbol="thermal")
c("adf4158_tj_max_c", 150.0, ADF, 7, "Absolute Maximum Ratings: maximum junction temperature 150 C", symbol="junction")
# ---- hmc431lp4 U10 ------------------------------------------------------------------------------------------------
c("hmc431_tch_max_c", 135.0, HMC, 3, "Absolute Maximum Ratings: channel temperature 135 C", symbol="channel")
c("hmc431_derate_mw_per_c", 6.28, HMC, 3, "Absolute Maximum Ratings: continuous Pdiss derates 6.28 mW/C above 85 C", symbol="derate")
HMC_THETA = c("hmc431_theta_c_per_w", round(1000.0 / TABLE.lookup("hmc431_derate_mw_per_c"), 1), HMC, 3,
              "channel to the 85 C reference of the derating line = 1 / 6.28 mW/C = 159.2 C/W; the sheet's own pair (135 C, 85 C, "
              "'565' W) does not match this slope (50 C / 565 mW would be 88.5 C/W), so it is a bound, not a measurement",
              source_kind="derived")
# ---- qpa9501 U14 (netlist MPN QPA9501TR13; value field reads TQP5525, whose sheet gives the same 17 C/W) ----------------
c("qpa9501_theta_jc_c_per_w", 17.0, QPA, 2, "Specifications: thermal resistance theta jc, junction to backside paddle, 17 C/W", symbol="Thermal Resistance")
c("qpa9501_tj_max_c", 170.0, QPA, 2, "Recommended Operating Conditions: Tj 170 C for more than 10^6 hours MTTF", symbol="Tj")
c("qpa9501_tamb_max_c", 105.0, QPA, 2, "Recommended Operating Conditions: TAMB maximum 105 C", symbol="TAMB")
c("tqp5525_tcase_max_c", 100.0, "qorvo-tqp5525-datasheet", 2, "Absolute maximum ratings: case temperature survival -40 to 100 C (the TQP5525 sheet of U14's value field; the QPA9501 sheet has no such line)", symbol="Case Temperature")
# ---- sky65404-31 U11 U16: no thermal resistance, no junction limit ---------------------------------------------------
c("sky65404_ta_max_c", 85.0, SKY, 2, "Table 2 Absolute Maximum Ratings: operating temperature TA maximum +85 C", symbol="Operating temperature")
# ---- trf37a73 U9 U13 ----------------------------------------------------------------------------------------------
c("trf37a73_theta_ja_c_per_w", 79.3, TRF, 4, "Thermal Information DSG 8 pins: RthetaJA 79.3 C/W", symbol="RθJA")
c("trf37a73_theta_jc_bot_c_per_w", 19.2, TRF, 4, "Thermal Information DSG: RthetaJC(bot) 19.2 C/W", symbol="RθJCbot")
c("trf37a73_theta_jb_c_per_w", 49.0, TRF, 4, "Thermal Information DSG: RthetaJB 49 C/W", symbol="RθJB")
c("trf37a73_tj_max_c", 125.0, TRF, 4, "Recommended Operating Conditions: operating junction temperature TJ 125 C (virtual junction abs 150 C)", symbol="TJ")
# ---- lmr51420 U17 U18 U19 (DDC SOT-23-6) ---------------------------------------------------------------------------
c("lmr51420_theta_ja_c_per_w", 107.8, LMR, 5, "Thermal Information DDC 6 pins: RthetaJA 107.8 C/W (JESD 51-7, 4-layer JEDEC board, simulated; sheet says 80 C/W on a 2-layer PCB)", symbol="RθJA")
c("lmr51420_theta_jc_top_c_per_w", 52.4, LMR, 5, "Thermal Information DDC: RthetaJC(top) 52.4 C/W", symbol="RθJC")
c("lmr51420_theta_jb_c_per_w", 23.3, LMR, 5, "Thermal Information DDC: RthetaJB 23.3 C/W", symbol="RθJB")
c("lmr51420_tj_max_c", 150.0, LMR, 4, "Recommended Operating Conditions: operating junction temperature TJ 150 C", symbol="TJ")
# ---- lp5907 U20 U39 (DBV SOT-23-5) --------------------------------------------------------------------------------
c("lp5907_theta_ja_c_per_w", 193.4, LP59, 5, "Thermal Information DBV (SOT-23) 5 pins: RthetaJA 193.4 C/W", symbol="RθJA")
c("lp5907_theta_jc_top_c_per_w", 102.1, LP59, 5, "Thermal Information DBV: RthetaJC(top) 102.1 C/W", symbol="RθJC")
c("lp5907_theta_jb_c_per_w", 45.8, LP59, 5, "Thermal Information DBV: RthetaJB 45.8 C/W", symbol="RθJB")
c("lp5907_tj_max_c", 125.0, LP59, 4, "Recommended Operating Conditions: junction temperature TJ 125 C (abs max 150 C)", symbol="TJ")
# ---- tps7a49 U21 (netlist MPN TPS7A4901DGNR = DGN HVSSOP PowerPAD; the board footprint is SOT-23-5, see note) ---------------
c("tps7a49_dgn_theta_ja_c_per_w", 63.4, TPS49, 6, "Thermal Information DGN (HVSSOP PowerPAD) 8 pins: RthetaJA 63.4 C/W", symbol="RθJA")
c("tps7a49_dgn_theta_jc_bot_c_per_w", 13.5, TPS49, 6, "Thermal Information DGN: RthetaJC(bottom) 13.5 C/W", symbol="RθJC")
c("tps7a49_dgn_theta_jb_c_per_w", 37.4, TPS49, 6, "Thermal Information DGN: RthetaJB 37.4 C/W", symbol="RθJB")
c("tps7a49_tj_max_c", 125.0, TPS49, 5, "Recommended Operating Conditions: operating virtual junction TJ 125 C", symbol="TJ")
# ---- ld39200 U22 U23 U24 (DFN8 4x4) and U25 (DFN6 3x3) ------------------------------------------------------------
c("ld39200_dfn8_theta_ja_c_per_w", 40.0, LD39, 5, "Table 4 Thermal data, DFN8 (4x4 mm): RTHJA 40 C/W", symbol="RTHJA")
c("ld39200_dfn8_theta_jc_c_per_w", 4.0, LD39, 5, "Table 4 Thermal data, DFN8 (4x4 mm): RTHJC 4 C/W", symbol="RTHJC")
c("ld39200_dfn6_theta_ja_c_per_w", 55.0, LD39, 5, "Table 4 Thermal data, DFN6 (3x3 mm): RTHJA 55 C/W", symbol="RTHJA")
c("ld39200_dfn6_theta_jc_c_per_w", 10.0, LD39, 5, "Table 4 Thermal data, DFN6 (3x3 mm): RTHJC 10 C/W", symbol="RTHJC")
c("ld39200_tj_max_c", 125.0, LD39, 5, "Table 3: operating junction temperature TJ-OP -40 to 125 C (TJ-MAX 150 C)", symbol="TJ-OP")
# ---- adl5802 U29 --------------------------------------------------------------------------------------------------
c("adl5802_theta_ja_c_per_w", 26.5, ADL, 5, "Absolute Maximum Ratings: theta JA (exposed paddle soldered down) 26.5 C/W, as measured on the evaluation board", symbol="θJA")
c("adl5802_theta_jc_c_per_w", 8.7, ADL, 5, "Absolute Maximum Ratings: theta JC (at exposed paddle) 8.7 C/W", symbol="θJC")
c("adl5802_tj_max_c", 150.0, ADL, 5, "Absolute Maximum Ratings: maximum junction temperature 150 C", symbol="Junction")
# ---- XC7A100T-1FTG256I U30 ----------------------------------------------------------------------------------------
c("xc7a100t_ftg256_theta_ja_c_per_w", 18.2, UG475, 310, "Table 5-1 FT/FTG256 17x17 XC7A100T: theta JA 18.2 C/W (still air, JEDEC 4-layer; 'for comparison only')", symbol="FTG256")
c("xc7a100t_ftg256_theta_jc_c_per_w", 3.34, UG475, 310, "Table 5-1 FT/FTG256 XC7A100T: theta JC 3.34 C/W (to case top)", symbol="FTG256")
c("xc7a100t_ftg256_theta_jb_c_per_w", 6.9, UG475, 310, "Table 5-1 FT/FTG256 XC7A100T: theta JB 6.9 C/W", symbol="FTG256")
c("xc7a100t_ftg256_theta_ja_eff250_c_per_w", 14.1, UG475, 310, "Table 5-1 FT/FTG256 XC7A100T: theta JA-effective at 250 LFM 14.1 C/W", symbol="FTG256")
c("xc7a100t_tj_max_i_c", 100.0, DS181, 3, "Junction temperature operating range for industrial (I) temperature devices -40 to 100 C", symbol="industrial")
c("xc7a100t_tj_max_c_grade_c", 85.0, DS181, 3, "Junction temperature operating range for commercial (C) temperature devices 0 to 85 C", symbol="commercial")
# ---- 93lc46b U32 ---------------------------------------------------------------------------------------------------
c("93lc46b_ta_max_c", 85.0, MCH93, 3, "DC characteristics: industrial (I) TA -40 to +85 C, the operating range of the 93LC46BT-I/OT as bought (the absolute-maximum ambient with power applied is 125 C, same page)", symbol="Industrial")
# ---- ft2232h U33 (FT2232HL LQFP-64) -------------------------------------------------------------------------------
c("ft2232hl_theta_ja_c_per_w", 37.66, FTDI, 49, "5.4 Thermal Characteristics: theta JA (FT2232HL) 37.66 C/W", symbol="FT2232HL")
c("ft2232hl_theta_jc_c_per_w", 8.39, FTDI, 49, "5.4 Thermal Characteristics: theta JC (FT2232HL) 8.39 C/W", symbol="FT2232HL")
c("ft2232h_tj_max_c", 125.0, FTDI, 49, "5.4 Thermal Characteristics: TJ (FT2232HL/FT2232HQ) maximum 125 C", symbol="TJ")
# ---- w25q128jv U40 -------------------------------------------------------------------------------------------------
c("w25q128jv_ta_max_c", 85.0, WIN, 61, "Absolute Maximum Ratings: ambient temperature, industrial, -40 to +85 C", symbol="Ambient Temperature")
# ---- lt6232 U45 (GN16) --------------------------------------------------------------------------------------------
c("lt6232_gn_theta_ja_c_per_w", 135.0, LT62, 2, "Pin Configuration: GN package (16-lead narrow SSOP) TJMAX = 150 C, theta JA = 135 C/W", symbol="GN")
c("lt6232_tj_max_c", 150.0, LT62, 2, "Absolute Maximum Ratings: junction temperature 150 C (GN package)", symbol="Junction")
# ---- tlv172 U7 (DCK SC70-5) ---------------------------------------------------------------------------------------
c("tlv172_dck_theta_ja_c_per_w", 285.2, TLV, 8, "Thermal Information TLV172, DCK (SC70) 5 pins: RthetaJA 285.2 C/W", symbol="RθJA")
c("tlv172_dck_theta_jc_top_c_per_w", 60.5, TLV, 8, "Thermal Information TLV172 DCK: RthetaJC(top) 60.5 C/W", symbol="RθJC")
c("tlv172_dck_theta_jb_c_per_w", 78.9, TLV, 8, "Thermal Information TLV172 DCK: RthetaJB 78.9 C/W", symbol="RθJB")
c("tlv172_tj_max_c", 150.0, TLV, 7, "Absolute Maximum Ratings: junction temperature TJ 150 C", symbol="Junction")
# ---- ltc2292 U8 ----------------------------------------------------------------------------------------------------
c("ltc2292_theta_ja_c_per_w", 20.0, LTC, 2, "Package/Order Information: 64-lead 9x9 QFN, TJMAX = 125 C, theta JA = 20 C/W", symbol="QFN")
c("ltc2292_tj_max_c", 125.0, LTC, 2, "Package/Order Information: TJMAX = 125 C", symbol="TJMAX")
# ---- tps3808 U50 U51 -----------------------------------------------------------------------------------------------
c("tps3808_tj_max_c", 150.0, TPS38, 5, "Absolute Maximum Ratings: operating junction TJ -40 to 150 C; note 2: 'low dissipated power, TJ = TA'", symbol="junction")
# ---- pl133-37 U6, tg2520 Y2 -----------------------------------------------------------------------------------------
c("pl133_ta_max_c", 85.0, PL13, 3, "Absolute Maximum Ratings: ambient operating temperature -40 to 85 C", symbol="Ambient")
c("tg2520_t_use_max_c", 85.0, EPS, 1, "Specifications (X1G0054210307): operating temperature range T_use -40 to +85 C", symbol="T_use")

# Which grade's junction limit applies to U30.
U30_GRADE = {
    "ref": "U30",
    "mpn": "XC7A100T-1FTG256I",
    "value_field": "XC7A100T-1FTG256C",
    "grade_applied": "I",
    "tj_limit_c": TABLE.lookup("xc7a100t_tj_max_i_c"),
    "tj_limit_c_if_commercial": TABLE.lookup("xc7a100t_tj_max_c_grade_c"),
    "why": ("the netlist MPN and parts/inventory.csv line 8 (4 x XC7A100T-1FTG256I bought) both say I; the value field -1FTG256C "
            "is a label. An industrial part is held to 100 C (DS181 p3, and the corners.yaml FPGA bound). If a C part were fitted, "
            "the limit would be 85 C: the row carries it so a swap shows up as a margin change, not a silent pass."),
    "source": (DS181, 3),
}

# ---- families: one entry per MPN ----------------------------------------------------------------------------------
# keys of a family: pkg, pad (soldered exposed paddle), ja/jc/jb (constant names or None), jc_to, board (the test board),
# tj (const name), tj_kind (operating | absolute | channel | ambient_only | none), pt (package-term basis or None), note.
TI_BOARD = SPRA
FAMILIES: dict[str, dict] = {
    "ADF4158CCPZ-RL7": dict(pkg="LFCSP-24 (VFQFN-24)", pad=True, sheet=ADF, ja="adf4158_theta_ja_c_per_w", jc=None, jb=None, jc_to=None,
        board="not stated in the sheet; 'paddle soldered' is the only condition (p7)", tj="adf4158_tj_max_c", tj_kind="absolute", pt=None,
        note="only theta JA is given; the package/board split is Step 3's"),
    "HMC431LP4E": dict(pkg="QFN-24 (4x4 LP4)", pad=True, sheet=HMC, ja=None, jc="hmc431_theta_c_per_w", jb=None, jc_to="pad", pt="jc",
        board="none: derived from the derating line (p3), not measured", tj="hmc431_tch_max_c", tj_kind="channel",
        note="channel-to-base term from the absolute-maximum derating, 159.2 C/W; the sheet's own numbers disagree, so treat as a bound. Sheet gives no theta JA"),
    "QPA9501TR13": dict(pkg="QFN-20 4x4 with thermal vias", pad=True, sheet=QPA, ja=None, jc="qpa9501_theta_jc_c_per_w", jb=None, jc_to="pad", pt="jc",
        board="not stated; the 17 C/W is junction to the backside paddle", tj="qpa9501_tj_max_c", tj_kind="operating",
        note=("the netlist MPN is QPA9501; the value field and the symbol read TQP5525, whose sheet (manifest qorvo-tqp5525-datasheet p3) gives "
              "the same 17 C/W and a 100 C case limit; no theta JA in either sheet. Tj limit is the 170 C MTTF figure, recommended TAMB up to "
              "105 C (QPA9501 p2) against 85 C at the package ground for the TQP5525 sheet. The PA's operating point at TX power is not fed back")),
    "SKY65404-31": dict(pkg="XFDFN-6 (2x2)", pad=False, sheet=SKY, ja=None, jc=None, jb=None, jc_to=None, pt=None,
        board="none: the sheet gives no thermal resistance and no junction limit (only TA -40..+85 C, p2)", tj=None, tj_kind="ambient_only",
        note="no thermal resistance in the sheet: flagged"),
    "TRF37A73IDSGR": dict(pkg="WSON-8 (DSG) 2x2 with pad", pad=True, sheet=TRF, ja="trf37a73_theta_ja_c_per_w", jc="trf37a73_theta_jc_bot_c_per_w",
        jb="trf37a73_theta_jb_c_per_w", jc_to="pad", pt="jc", board=TI_BOARD, tj="trf37a73_tj_max_c", tj_kind="operating", note=""),
    "LMR51420YFDDCR": dict(pkg="SOT-23-6 (DDC)", pad=False, sheet=LMR, ja="lmr51420_theta_ja_c_per_w", jc="lmr51420_theta_jc_top_c_per_w",
        jb="lmr51420_theta_jb_c_per_w", jc_to="top", pt="jb",
        board="JESD 51-7 4-layer JEDEC board, simulated (p5); the sheet says this theta JA 'cannot be used for design' and that a 2-layer PCB reaches 80 C/W",
        tj="lmr51420_tj_max_c", tj_kind="operating", note="theta JA is a comparison figure by the sheet's own statement"),
    "LP5907MFX-3.0/NOPB": dict(pkg="SOT-23-5 (DBV)", pad=False, sheet=LP59, ja="lp5907_theta_ja_c_per_w", jc="lp5907_theta_jc_top_c_per_w",
        jb="lp5907_theta_jb_c_per_w", jc_to="top", pt="jb", board=TI_BOARD, tj="lp5907_tj_max_c", tj_kind="operating", note=""),
    "TPS7A4901DGNR": dict(pkg="HVSSOP-8 PowerPAD (DGN)", pad=True, sheet=TPS49, ja="tps7a49_dgn_theta_ja_c_per_w", jc="tps7a49_dgn_theta_jc_bot_c_per_w",
        jb="tps7a49_dgn_theta_jb_c_per_w", jc_to="pad", pt="jc", board=TI_BOARD, tj="tps7a49_tj_max_c", tj_kind="operating",
        note="taken at the MPN (DGN, 8-pin PowerPAD); the board footprint of U21 is fmcw3:SOT-23-5, a 5-pin package: the footprint and the MPN disagree"),
    "LD39200DPUR": dict(pkg="DFN-8 4x4 EP (DPU)", pad=True, sheet=LD39, ja="ld39200_dfn8_theta_ja_c_per_w", jc="ld39200_dfn8_theta_jc_c_per_w",
        jb=None, jc_to="pad", pt="jc", board="not stated in the sheet (Table 4 gives the two numbers with no board)", tj="ld39200_tj_max_c",
        tj_kind="operating", note="the sheet does not say that theta JC is to the paddle; the exposed pad is the only case surface of a DFN, taken so"),
    "LD39200PU33R": dict(pkg="DFN-6 3x3 EP", pad=True, sheet=LD39, ja="ld39200_dfn6_theta_ja_c_per_w", jc="ld39200_dfn6_theta_jc_c_per_w",
        jb=None, jc_to="pad", pt="jc", board="not stated in the sheet (Table 4 gives the two numbers with no board)", tj="ld39200_tj_max_c",
        tj_kind="operating", note="as LD39200DPUR"),
    "ADL5802ACPZ-R7": dict(pkg="LFCSP-24 4x4 EP", pad=True, sheet=ADL, ja="adl5802_theta_ja_c_per_w", jc="adl5802_theta_jc_c_per_w", jb=None,
        jc_to="pad", pt="jc", board="ADI's evaluation board, exposed paddle soldered down (p5 footnote 1)", tj="adl5802_tj_max_c",
        tj_kind="absolute", note="junction limit is the absolute maximum; the sheet lists no lower recommended Tj"),
    "XC7A100T-1FTG256I": dict(pkg="FTG256 wire-bond BGA 17x17", pad=False, sheet=UG475, ja="xc7a100t_ftg256_theta_ja_c_per_w",
        jc="xc7a100t_ftg256_theta_jc_c_per_w", jb="xc7a100t_ftg256_theta_jb_c_per_w", jc_to="top", pt="jb",
        board="JEDEC four-layer board, still air (UG475 p308-313); the sheet says 'for comparison only, do not apply directly to your system design'",
        tj="xc7a100t_tj_max_i_c", tj_kind="operating", note="grade: I at 100 C, see U30_GRADE; theta JA-effective 14.1 C/W at 250 LFM is also on p310"),
    "93LC46BT-I/OT": dict(pkg="SOT-23-6", pad=False, sheet=MCH93, ja=None, jc=None, jb=None, jc_to=None, pt=None,
        board="none: the sheet gives no thermal resistance", tj=None, tj_kind="ambient_only", note="no thermal resistance in the sheet: flagged"),
    "FT2232HL-REEL": dict(pkg="LQFP-64 10x10", pad=False, sheet=FTDI, ja="ft2232hl_theta_ja_c_per_w", jc="ft2232hl_theta_jc_c_per_w", jb=None, jc_to="case",
        pt=None, board="not stated in the sheet (Table 5.7)", tj="ft2232h_tj_max_c", tj_kind="operating",
        note="no exposed pad on the LQFP: theta JC is to the case, not a board path; the package/board split is Step 3's"),
    "W25Q128JVPIQ": dict(pkg="WSON-8 6x5 EP", pad=True, sheet=WIN, ja=None, jc=None, jb=None, jc_to=None, pt=None,
        board="none: the sheet gives no thermal resistance", tj=None, tj_kind="ambient_only", note="no thermal resistance in the sheet: flagged"),
    "LT6232CGN#PBF": dict(pkg="SSOP-16 narrow (GN)", pad=False, sheet=LT62, ja="lt6232_gn_theta_ja_c_per_w", jc=None, jb=None, jc_to=None, pt=None,
        board="not stated in the sheet", tj="lt6232_tj_max_c", tj_kind="absolute", note="only theta JA is given; split is Step 3's"),
    "TLV172IDCKT": dict(pkg="SC70-5 (DCK)", pad=False, sheet=TLV, ja="tlv172_dck_theta_ja_c_per_w", jc="tlv172_dck_theta_jc_top_c_per_w",
        jb="tlv172_dck_theta_jb_c_per_w", jc_to="top", pt="jb", board=TI_BOARD, tj="tlv172_tj_max_c", tj_kind="absolute", note=""),
    "LTC2292IUP#PBF": dict(pkg="QFN-64 9x9 EP", pad=True, sheet=LTC, ja="ltc2292_theta_ja_c_per_w", jc=None, jb=None, jc_to=None, pt=None,
        board="not stated in the sheet", tj="ltc2292_tj_max_c", tj_kind="operating", note="only theta JA is given; split is Step 3's"),
    "TPS3808G09DBVR": dict(pkg="SOT-23-6 (DBV)", pad=False, sheet=TPS38, ja=None, jc=None, jb=None, jc_to=None, pt=None,
        board="none: the sheet assumes TJ = TA for this part (p5 note 2)", tj="tps3808_tj_max_c", tj_kind="operating",
        tj_equals_ta=True, note="sheet: 'as a result of the low dissipated power in this device, it is assumed that TJ = TA'"),
    "TPS3808G18DBVR": dict(pkg="SOT-23-6 (DBV)", pad=False, sheet=TPS38, ja=None, jc=None, jb=None, jc_to=None, pt=None,
        board="none: the sheet assumes TJ = TA for this part (p5 note 2)", tj="tps3808_tj_max_c", tj_kind="operating",
        tj_equals_ta=True, note="sheet: 'as a result of the low dissipated power in this device, it is assumed that TJ = TA'"),
    "PL133-37TI-R": dict(pkg="SOT-23-6", pad=False, sheet=PL13, ja=None, jc=None, jb=None, jc_to=None, pt=None,
        board="none: the sheet gives no thermal resistance", tj=None, tj_kind="ambient_only", note="no thermal resistance in the sheet: flagged"),
    "X1G0054210307": dict(pkg="2.5x2.0 mm TCXO", pad=False, sheet=EPS, ja=None, jc=None, jb=None, jc_to=None, pt=None,
        board="none: the sheet gives no thermal resistance", tj=None, tj_kind="ambient_only", note="no thermal resistance in the sheet: flagged"),
}

# Chip passives and RF parts with a power.yaml row (or none): their sheets give a rating, not a thermal resistance. The
# rating audit is Step 5; here the row says only that theta is not given, so the part is a flagged row.
NO_THETA_PREFIXES = {"R": "chip resistor", "FB": "ferrite bead", "L": "inductor", "D": "LED", "Y": "crystal or oscillator",
                     "Z": "RF coupler", "U": "RF attenuator or filter"}
NO_THETA_NOTE = "the sheet gives a power or current rating and a temperature range, not a thermal resistance"


def _val(name):
    return None if name is None else TABLE.lookup(name)


def _src(name):
    if name is None:
        return None
    sheet, page, what = TABLE.source(name)
    return {"sheet": sheet, "page": page, "what": what, "source_kind": TABLE.source_kind(name)}


def _theta(name):
    return None if name is None else {"c_per_w": _val(name), **_src(name)}


def family_row(mpn: str) -> dict | None:
    """The thermal-resistance row of one MPN (None when the MPN is not a modelled IC family)."""
    f = FAMILIES.get(mpn)
    if f is None:
        return None
    pt_basis = f.get("pt")
    pt_name = {"jc": f["jc"], "jb": f["jb"]}.get(pt_basis) if pt_basis else None
    row = {
        "mpn": mpn, "package": f["pkg"], "exposed_pad": f["pad"], "sheet": f["sheet"], "test_board": f["board"],
        "theta_ja": _theta(f["ja"]), "theta_jc": _theta(f["jc"]), "theta_jb": _theta(f["jb"]), "jc_to": f["jc_to"],
        "tj_limit": None if f["tj"] is None else {"c": _val(f["tj"]), "kind": f["tj_kind"], **_src(f["tj"])},
        "tj_equals_local_by_sheet": bool(f.get("tj_equals_ta", False)),
        "package_term": None if pt_name is None else {"c_per_w": _val(pt_name), "basis": "theta_jc_pad" if pt_basis == "jc" else "theta_jb",
                                                       **_src(pt_name)},
        "note": f["note"],
    }
    flags = []
    if pt_name is None and not row["tj_equals_local_by_sheet"]:
        if f["ja"] is None:
            flags.append("no thermal resistance in the sheet: junction temperature cannot be computed (Step 4 flags it)")
        else:
            flags.append("only theta JA (and a case term that is not a board path) is given: no package term; the split is Step 3's")
    if f["tj"] is None:
        flags.append("no junction limit in the sheet: the ambient or operating range is the limit (Step 5)")
    row["flags"] = flags
    return row


def no_theta_row(ref: str, mpn: str, prefix: str) -> dict:
    kind = NO_THETA_PREFIXES.get(prefix, "part")
    return {
        "mpn": mpn, "package": kind, "exposed_pad": False, "sheet": None, "test_board": "none: no thermal resistance in the sheet",
        "theta_ja": None, "theta_jc": None, "theta_jb": None, "jc_to": None, "tj_limit": None, "tj_equals_local_by_sheet": False,
        "package_term": None, "note": NO_THETA_NOTE,
        "flags": [f"{kind}: no thermal resistance in the sheet; it rides at the local temperature and is rated in Step 5"],
    }


def u30_grade() -> dict:
    return dict(U30_GRADE)


def build(inp: dict) -> dict[str, dict]:
    """One row per heat-making part of `inputs.load()`: every part whose heat class is published or flagged.

    Row = family row + `ref`, the part's heat class, and `flag` (True when the row has a flag). A part whose MPN is
    neither a modelled IC family nor a passive/RF class raises, so a new part cannot pass unnoticed.
    """
    from . import inputs as I  # noqa: PLC0415

    out: dict[str, dict] = {}
    for ref, p in sorted(inp["parts"].items()):
        if p["heat"] not in ("published", "flagged_no_row", "flagged_unknown"):
            continue
        pre = I.prefix(ref)
        row = family_row(p["mpn"])
        if row is None:
            if pre in NO_THETA_PREFIXES:
                row = no_theta_row(ref, p["mpn"], pre)
            else:
                raise KeyError(f"{ref}: MPN {p['mpn']!r} has no thermal-resistance row and is not a passive class")
        row = {**row, "ref": ref, "heat": p["heat"], "flag": bool(row["flags"])}
        if ref == "U30":
            row["grade"] = u30_grade()
        out[ref] = row
    return out


def summary(rows: dict[str, dict]) -> dict:
    n_pt = sum(1 for r in rows.values() if r["package_term"])
    return {"n_rows": len(rows), "n_with_package_term": n_pt, "n_flagged": sum(1 for r in rows.values() if r["flag"]),
            "n_theta_ja": sum(1 for r in rows.values() if r["theta_ja"])}
