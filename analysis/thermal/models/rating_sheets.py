"""brd-02 step 5 (THM-03): the temperature rating of every BOM line, read from the line's own sheet and page.

Every number is registered in a `tools/analysis_kit.Constants` table (`RT`) with its manifest id and 1-indexed PDF page, so
`verify_pdf_tables` checks each `table` entry against its page. `source_kind` is the kit's: `table` (read from a table or a
rating line), `curve` (read off a figure, or off an image-only page, by eye; the entry's `what` says which) or `derived`.

What is rated, by family:

  range    a sheet's operating, ambient, specified or junction range: `tmin`..`tmax`, tested against the local temperature
           (basis `ambient`) or the junction temperature of THM-02 (basis `junction`). A sheet that gives both gets both.
  power    a resistor's power rating derated on its sheet's curve from the knee (70 C) to zero (155 C).
  current  a bead's or inductor's rated current held to its knee temperature, then derated linearly to its value at the
           top of the range; the dissipation power.yaml publishes (I^2 R at the sheet's DCR) is compared with the
           dissipation at the derated current, I_allowed(T)^2 R, with the same R the power row used (typical and maximum).
  self     an inductor whose sheet says its range includes self-heating: body temperature = local + dT_rated x P / P_rated,
           with P_rated = Irms^2 x DCR, the dissipation that gives the sheet's dT_rated (a linear thermal resistance).

Named gaps carry `gap` text; the row is flagged in every case and still computes what the sheet allows.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

RT = AK.Constants()
c = RT.const

# ---- manifest ids -------------------------------------------------------------------------------------------------
UNI = "dk-0402wgf1001tce"                    # the Uniroyal thick-film series sheet (one document for every 0402/0603 resistor)
MUR_BLM = "murata-blm18pg181sn1d-datasheet"  # Murata JENF243A: the whole BLM18 series, PG181 on p1, KG221 on p2
TDK_MPZ = "tdk-mpz2012s101a-datasheet"
LQW = "dk-lqw15an9n9j80d"
MLG = "dk-mlg1005s0n6bt000"
APS = "coilank-aps-series-datasheet"
CMI = "dk-cmi201209u2r2kt"


def rng(cid, sheet, page, tmin, tmax, what, *, basis="ambient", kind="operating range", symbol="Temperature",
        source_kind="table", primary=True, why=None, min_page=None) -> dict:
    """Register one range limit (its two bounds) and return its record."""
    lo = None if tmin is None else c(f"{cid}_tmin_c", float(tmin), sheet, min_page or page, what + " (lower bound)", symbol=symbol, source_kind=source_kind)
    hi = None if tmax is None else c(f"{cid}_tmax_c", float(tmax), sheet, page, what + " (upper bound)", symbol=symbol, source_kind=source_kind)
    return {"id": cid, "name": f"{kind} ({basis})", "basis": basis, "tmin_c": lo, "tmax_c": hi, "sheet": sheet, "page": page,
            "what": what, "kind": kind, "primary": primary, "why": why, "source_kind": source_kind}


# ---- resistors: Uniroyal thick film series, 0402 and 0603 ---------------------------------------------------------
c("res_derate_knee_c", 70.0, UNI, 5, "9. Derating curve: power rating at an ambient from -55 C to 70 C, derated above 70 C (figure 1)", symbol="Derating")
c("res_derate_zero_c", 155.0, UNI, 5, "9. Figure 1: the 0201-2512 line reaches 0 % of rated power at 155 C (read off the figure)", source_kind="curve", symbol="Derating")
c("res0402_p70_w", 0.0625, UNI, 4, "6. Resistance range: 0402, power rating at 70 C, 1/16 W", source_kind="derived", symbol="Power Rating")
c("res0603_p70_w", 0.1, UNI, 4, "6. Resistance range: 0603, power rating at 70 C, 1/10 W", source_kind="derived", symbol="Power Rating")
RES_RANGE = rng("res_uniroyal", UNI, 5, -55, 155, "7. Ratings: 0402 and 0603 operating temperature -55 to 155 C", basis="ambient")
RES_FAMILY_SHEET = "Uniroyal thick-film chip resistors data sheet V.3, 2019-02-12 (0402 WG = 1/16 W, 0603 WA = 1/10 W by the part-number code on p2)"

# ---- ceramic capacitors -------------------------------------------------------------------------------------------
# mpn -> (sheet, page, tmin, tmax, class, symbol, source_kind, what)
CAPS = {
    "CL05A474KP5NNNC": ("dk-cl05a474kp5nnnc", 2, -55, 85, "X5R", "X5R", "table"),
    "CL05B103KB5NNNC": ("dk-cl05b103kb5nnnc", 2, -55, 125, "X7R", "X7R", "table"),
    "CL05B104KO5NNNC": ("dk-cl05b104ko5nnnc", 2, -55, 125, "X7R", "X7R", "table"),
    "CL05C100JB5NNNC": ("dk-cl05c100jb5nnnc", 2, -55, 125, "C0G", "C0G", "table"),
    "CL10A105KB8NNNC": ("dk-cl10a105kb8nnnc", 2, -55, 85, "X5R", "X5R", "table"),
    "CL10A475KO8NNNC": ("dk-cl10a475ko8nnnc", 2, -55, 85, "X5R", "X5R", "table"),
    "CL10B105KA8NNNC": ("dk-cl10b105ka8nnnc", 2, -55, 125, "X7R", "X7R", "curve"),
    "CL10B225KP8NNNC": ("dk-cl10b225kp8nnnc", 2, -55, 125, "X7R", "X7R", "table"),
    "CL21A106KAYNNNE": ("dk-cl21a106kaynnne", 2, -55, 85, "X5R", "X5R", "table"),
    "CL31A476MPHNNNE": ("dk-cl31a476mphnnne", 2, -55, 85, "X5R", "X5R", "table"),
    "CL32A107MPVNNNE": ("dk-cl32a107mpvnnne", 2, -55, 85, "X5R", "X5R", "table"),
    "0402CG101J500NT": ("dk-0402cg101j500nt", 5, -55, 125, "C0G", "C0G", "table"),
    "0402CG150J500NT": ("dk-0402cg150j500nt", 5, -55, 125, "C0G", "C0G", "table"),
    "0402CG180J500NT": ("dk-0402cg180j500nt", 5, -55, 125, "C0G", "C0G", "table"),
    "0402CG5R0C500NT": ("dk-0402cg5r0c500nt", 5, -55, 125, "C0G", "C0G", "table"),
    "GJM1555C1HR50WB01D": ("dk-gjm1555c1hr50wb01d", 2, -55, 125, "C0G", "Operating Temp", "table"),
    "GRM1555C1H222GA01D": ("dk-grm1555c1h222ga01d", 2, -55, 125, "C0G", "Operating Temp", "table"),
    "GRM1555C1H103JE01D": ("dk-grm1555c1h103je01d", 8, -55, 125, "C0G", "C0G", "table"),
    "GRM1555C1H221JA01D": ("dk-grm1555c1h221ja01d", 8, -55, 125, "C0G", "C0G", "table"),
}
CAP_RANGES: dict[str, dict] = {}
for _mpn, (_sh, _pg, _lo, _hi, _cls, _sym, _sk) in CAPS.items():
    _what = f"{_cls} temperature characteristic: capacitance change specified from {_lo} to {_hi} C (the operating range)"
    if _sk == "curve":
        _what += "; image-only sheet page, read by eye"
    CAP_RANGES[_mpn] = rng("cap_" + _mpn.lower(), _sh, _pg, _lo, _hi, _what, symbol=_sym, source_kind=_sk,
                           kind=f"{_cls} operating range")

# ---- ferrite beads -------------------------------------------------------------------------------------------------
c("blm18pg181_range_tmin_c", -55.0, MUR_BLM, 1, "3. Part number and rating: operating temperature range -55 to 125 C", symbol="Operating temperature range")
c("blm18pg181_range_tmax_c", 125.0, MUR_BLM, 1, "3. Part number and rating: operating temperature range -55 to 125 C", symbol="Operating temperature range")
c("blm18pg181_i85_a", 1.5, MUR_BLM, 1, "BLM18PG181SN1D rated current at an ambient of 85 C, 1500 mA", symbol="BLM18PG181SN1D")
c("blm18pg181_i125_a", 1.0, MUR_BLM, 1, "BLM18PG181SN1D rated current at an ambient of 125 C, 1000 mA", symbol="BLM18PG181SN1D")
c("blm18pg181_dcr_init_ohm", 0.09, MUR_BLM, 1, "BLM18PG181SN1D DC resistance, initial value 0.09 ohm max", symbol="BLM18PG181SN1D")
c("blm18pg181_dcr_after_ohm", 0.18, MUR_BLM, 1, "BLM18PG181SN1D DC resistance, value after testing 0.18 ohm max", symbol="BLM18PG181SN1D")
c("blm18_derate_shape", 0.0, MUR_BLM, 4, "footnote *1 and its diagram: rated current flat to 85 C, then derated linearly to the 125 C value (read off the diagram; shape, not a number)", source_kind="curve", symbol="derating")
c("blm18kg221_i85_a", 2.2, MUR_BLM, 2, "BLM18KG221SN1D rated current at an ambient of 85 C, 2200 mA", symbol="BLM18KG221SN1D")
c("blm18kg221_i125_a", 1.5, MUR_BLM, 2, "BLM18KG221SN1D rated current at an ambient of 125 C, 1500 mA", symbol="BLM18KG221SN1D")
c("blm18kg221_dcr_init_ohm", 0.05, MUR_BLM, 2, "BLM18KG221SN1D DC resistance, initial value 0.05 ohm max", symbol="BLM18KG221SN1D")
c("blm18kg221_dcr_after_ohm", 0.06, MUR_BLM, 2, "BLM18KG221SN1D DC resistance, value after testing 0.06 ohm max", symbol="BLM18KG221SN1D")
c("mpz2012_range_tmin_c", -55.0, TDK_MPZ, 1, "Features: operating temperature range -55 to +125 C", symbol="Operating temperature range")
c("mpz2012_range_tmax_c", 125.0, TDK_MPZ, 1, "Features: operating temperature range -55 to +125 C", symbol="Operating temperature range")
c("mpz2012s101a_i85_a", 4.0, TDK_MPZ, 1, "Characteristics specification table: MPZ2012S101AT000 rated current 4 A (flat to 85 C on the derating graph)", symbol="MPZ2012S101AT000")
c("mpz2012s101a_i125_a", 1.0, TDK_MPZ, 1, "derating graph: the S101A line falls to about 1 A at 125 C (read off the graph, +-0.25 A)", source_kind="curve", symbol="derating")
c("mpz2012s101a_dcr_ohm", 0.02, TDK_MPZ, 1, "Characteristics specification table: MPZ2012S101AT000 DC resistance 0.020 ohm max", symbol="MPZ2012S101AT000")

# ---- inductors -----------------------------------------------------------------------------------------------------
c("lqw15_range_tmin_c", -55.0, LQW, 1, "Operating temperature range -55 to +125 C", symbol="Operating temperature range")
c("lqw15_range_tmax_c", 125.0, LQW, 1, "Operating temperature range -55 to +125 C", symbol="Operating temperature range")
c("lqw15an9n9_i_a", 1.4, LQW, 6, "LQW15AN9N9J80D rated current 1400 mA (temperature rise 40 C max)", symbol="LQW15AN9N9J80D")
c("lqw15an9n9_dcr_ohm", 0.081, LQW, 6, "LQW15AN9N9J80D DC resistance 0.081 ohm max", symbol="LQW15AN9N9J80D")
c("lqw15_derate_125_fraction", 0.5, LQW, 8, "footnote *1 and its diagram: rated current 100 % to 85 C, 50 % at 125 C (read off the diagram)", source_kind="curve", symbol="derating")
c("mlg1005_range_tmin_c", -55.0, MLG, 1, "Features: operating temperature range -55 to +125 C", symbol="Operating temperature range")
c("mlg1005_range_tmax_c", 125.0, MLG, 1, "Features: operating temperature range -55 to +125 C", symbol="Operating temperature range")
c("mlg1005s0n6_i_a", 1.0, MLG, 2, "MLG1005S0N6BT000 rated current 1000 mA max (the sheet gives no derating)", symbol="MLG1005S0N6BT000")
c("mlg1005s0n6_dcr_ohm", 0.10, MLG, 2, "MLG1005S0N6BT000 DC resistance 0.10 ohm max", symbol="MLG1005S0N6BT000")
c("aps_range_tmin_c", -40.0, APS, 1, "Operating temperature range -40 to +125 C, including self-temperature rise", symbol="Operating temperature range")
c("aps_range_tmax_c", 125.0, APS, 1, "Operating temperature range -40 to +125 C, including self-temperature rise", symbol="Operating temperature range")
c("aps_dt_rated_c", 40.0, APS, 1, "Irms is the DC current that causes an approximate temperature rise of 40 C", symbol="Irms")
c("aps0650m330_irms_a", 2.32, APS, 6, "APS0650M330A Irms 2.32 A typ", symbol="APS0650M330A")
c("aps0650m330_dcr_ohm", 0.178, APS, 6, "APS0650M330A DC resistance 178 mohm max", symbol="APS0650M330A")
CMI_RANGE = rng("cmi201209", CMI, 7, -40, 85, "Reliability testing items, 1: operating temperature range -40 to +85 C", symbol="Operating")


def _r(cid, sheet, page, lo, hi, what, **kw):
    return rng(cid, sheet, page, lo, hi, what, **kw)


# ---- ICs, oscillators, passives of RF, connectors, switch, LED ----------------------------------------------------
IC_LIMITS: dict[str, list[dict]] = {
    "ADF4158CCPZ-RL7": [_r("adf4158", "adi-adf4158-datasheet", 7, -40, 125, "Absolute maximum ratings: industrial (C version) operating temperature -40 to +125 C", symbol="Industrial")],
    "HMC431LP4E": [_r("hmc431", "adi-hmc431lp4-datasheet", 3, -40, 85, "Absolute maximum ratings: operating temperature -40 to +85 C", symbol="Operating Temperature")],
    "SKY65404-31": [_r("sky65404", "skyworks-sky65404-datasheet", 2, -40, 85, "Table 2 absolute maximum ratings: operating temperature TA -40 to +85 C", symbol="Operating temperature")],
    "TRF37A73IDSGR": [
        _r("trf37a73_tj", "ti-trf37a73-datasheet", 4, -40, 125, "Recommended operating conditions: operating junction temperature TJ -40 to 125 C", basis="junction", symbol="Operating junction temperature", kind="recommended junction range"),
        _r("trf37a73_op", "ti-trf37a73-datasheet", 13, -40, 85, "Package option addendum: TRF37A73IDSGR Op Temp -40 to 85 C (ordering temperature range)", symbol="Op Temp", primary=False, kind="ordering range",
           why="the sheet's package addendum gives a temperature range of -40 to 85 C for the orderable part; tested against the local temperature"),
    ],
    "QPA9501TR13": [
        _r("qpa9501", "qorvo-qpa9501-datasheet", 2, -40, 105, "Recommended operating conditions: TAMB -40 to +105 C", symbol="TAMB", kind="recommended ambient"),
        _r("tqp5525", "qorvo-tqp5525-datasheet", 2, -40, 85, "TOPERATING -40 to +85 C (the TQP5525 sheet of U14's value field)", symbol="TOPERATING", primary=False, kind="TQP5525 operating range",
           why="the value field and the symbol read TQP5525, whose sheet gives a narrower operating range than the QPA9501 sheet of the netlist MPN"),
    ],
    "LMR51420YFDDCR": [_r("lmr51420", "ti-lmr51420-datasheet", 4, -40, 150, "Recommended operating conditions: operating junction temperature TJ -40 to +150 C", basis="junction", symbol="TJ", kind="recommended junction range")],
    "LP5907MFX-3.0/NOPB": [
        _r("lp5907_tj", "ti-lp5907-datasheet", 4, -40, 125, "Recommended operating conditions: junction temperature TJ -40 to 125 C", basis="junction", symbol="TJ", kind="recommended junction range"),
        _r("lp5907_ta", "ti-lp5907-datasheet", 4, -40, 85, "Recommended operating conditions: ambient temperature TA -40 to 85 C (note 3: derate when power dissipation is high)", symbol="Ambient temperature", primary=False, kind="recommended ambient range"),
    ],
    "TPS7A4901DGNR": [_r("tps7a49", "ti-tps7a49-datasheet", 5, -40, 125, "Recommended operating conditions: operating virtual junction TJ -40 to 125 C", basis="junction", symbol="TJ", kind="recommended junction range")],
    "LD39200DPUR": [_r("ld39200", "st-ld39200-datasheet", 5, -40, 125, "Table 3 recommended operating conditions: operating junction temperature TJ-OP -40 to 125 C", basis="junction", symbol="TJ-OP", kind="recommended junction range")],
    "LD39200PU33R": [_r("ld39200_dfn6", "st-ld39200-datasheet", 5, -40, 125, "Table 3 recommended operating conditions: operating junction temperature TJ-OP -40 to 125 C", basis="junction", symbol="TJ-OP", kind="recommended junction range")],
    "ADL5802ACPZ-R7": [_r("adl5802", "adi-adl5802-datasheet", 5, -40, 85, "Absolute maximum ratings: operating temperature range -40 to +85 C", symbol="Operating Temperature Range")],
    "XC7A100T-1FTG256I": [
        _r("xc7a100t_i", "amd-ds181-artix7-datasheet", 3, -40, 100, "Junction temperature operating range for industrial (I) temperature devices -40 to 100 C", basis="junction", symbol="industrial", kind="industrial (I) junction range"),
        _r("xc7a100t_c", "amd-ds181-artix7-datasheet", 3, 0, 85, "Junction temperature operating range for commercial (C) temperature devices 0 to 85 C", basis="junction", symbol="commercial", primary=False, kind="commercial (C) junction range",
           why="the value field reads -1FTG256C; a C part would be held to 0..85 C"),
    ],
    "93LC46BT-I/OT": [_r("93lc46b", "microchip-93lc46b-datasheet", 3, -40, 85, "DC characteristics: industrial (I) TA -40 to +85 C", symbol="Industrial")],
    "FT2232HL-REEL": [_r("ft2232h", "ftdi-ft2232h-datasheet", 47, -40, 85, "DC characteristics: ambient temperature -40 to +85 C", symbol="Ambient Temperature")],
    "W25Q128JVPIQ": [_r("w25q128jv", "winbond-w25q128jv-datasheet", 61, -40, 85, "Recommended operating range: ambient temperature, industrial, -40 to +85 C", symbol="Ambient Temperature")],
    "LT6232CGN#PBF": [
        _r("lt6232_c", "adi-lt6232-datasheet", 3, 0, 70, "Order information: LT6232CGN specified temperature range 0 to 70 C", symbol="LT6232CGN", kind="C-grade specified range",
           why="the fitted LT6232CGN is the commercial grade; its sheet specifies it from 0 to 70 C only"),
        _r("lt6232_op", "adi-lt6232-datasheet", 2, -40, 85, "Absolute maximum ratings: operating temperature range (note 4) -40 to 85 C", symbol="Operating Temperature Range", primary=False, kind="operating range"),
    ],
    "TPS3808G09DBVR": [_r("tps3808_09", "ti-tps3808-datasheet", 1, -40, 125, "Features: temperature range -40 to 125 C (TJ; note 2: low dissipation, TJ = TA)", basis="junction", symbol="Temperature range", kind="recommended junction range")],
    "TPS3808G18DBVR": [_r("tps3808_18", "ti-tps3808-datasheet", 1, -40, 125, "Features: temperature range -40 to 125 C (TJ; note 2: low dissipation, TJ = TA)", basis="junction", symbol="Temperature range", kind="recommended junction range")],
    "PL133-37TI-R": [_r("pl133", "microchip-pl133-37-datasheet", 3, -40, 85, "Absolute maximum ratings: ambient operating temperature -40 to 85 C", symbol="Ambient Operating Temperature")],
    "TLV172IDCKT": [_r("tlv172", "ti-tlv172-datasheet", 7, -40, 125, "Absolute maximum ratings: specified temperature -40 to 125 C", symbol="Specified temperature", kind="specified range")],
    "LTC2292IUP#PBF": [_r("ltc2292", "adi-ltc2293-2292-2291-datasheet", 2, -40, 85, "Absolute maximum ratings: LTC2292I operating temperature range -40 to 85 C", symbol="Operating Temperature Range")],
    "X1G0054210307": [_r("tg2520", "epson-tg2520smn-datasheet", 1, -40, 85, "Specifications: operating temperature range T_use -40 to +85 C", symbol="Operating temperature range")],
    "PAT1220-C-6DB-T5": [_r("pat1220", "pat1220-attenuator-datasheet", 1, -55, 125, "Specifications: operating temperature -55 to +125 C (the page's font does not extract with pypdf; read with pdftotext)", symbol="Operating temperature", source_kind="curve")],
    "YAT-3A+": [_r("yat3a", "minicircuits-yat-3a-datasheet", 2, -40, 85, "Maximum ratings: operating case temperature -40 to 85 C", symbol="Operating Case Temperature")],
    "5400BL15B0050001E": [_r("balun", "johanson-5400bl15b0050001e-datasheet", 1, -40, 85, "General specifications: operating temperature -40 to +85 C", symbol="Operating Temperature")],
    "CONSMA003.062": [_r("sma", "dk-consma003.062", 2, -65, 165, "Table II environmental data: temperature range -65 to +165 C (image-only page, read by eye)", symbol="Temperature", source_kind="curve")],
    "DM3BT-DSF-PEJS": [_r("dm3bt", "dk-dm3bt-dsf-pejs", 2, -25, 85, "Operating temperature range -25 to +85 C (note 1: includes the temperature rise caused by current flow)", symbol="Operating temperature range")],
    "PJ-102AH": [_r("pj102ah", "cui-pj-102ah-datasheet", 1, -25, 85, "Specifications: operating temperature -25 to 85 C", symbol="operating temperature")],
    "USB4105-GF-A": [_r("usb4105", "gct-usb4105-datasheet", 2, -40, 85, "4.4 Operating temperature range -40 to +85 C", symbol="Operating Temperature Range")],
    "B3U-1000P": [_r("b3u", "dk-b3u-1000p", 1, -25, 70, "Ambient operating temperature -25 to +70 C (no icing or condensation)", symbol="Ambient operating")],
    "KT-0603R": [_r("kt0603r", "kento-kt-0603-led-datasheet", 3, -40, 85, "Absolute maximum ratings (Ta = 25 C): operating temperature Topr -40 to +85 C", symbol="Topr")],
}
IC_SHEET_FAMILY = {
    "ADF4158CCPZ-RL7": "synthesizer", "HMC431LP4E": "VCO", "SKY65404-31": "LNA", "TRF37A73IDSGR": "RF gain block",
    "QPA9501TR13": "power amplifier", "LMR51420YFDDCR": "buck regulator", "LP5907MFX-3.0/NOPB": "LDO", "TPS7A4901DGNR": "LDO",
    "LD39200DPUR": "LDO", "LD39200PU33R": "LDO", "ADL5802ACPZ-R7": "mixer", "XC7A100T-1FTG256I": "FPGA",
    "93LC46BT-I/OT": "EEPROM", "FT2232HL-REEL": "USB bridge", "W25Q128JVPIQ": "flash", "LT6232CGN#PBF": "op amp",
    "TPS3808G09DBVR": "supervisor", "TPS3808G18DBVR": "supervisor", "PL133-37TI-R": "clock buffer", "TLV172IDCKT": "op amp",
    "LTC2292IUP#PBF": "ADC", "X1G0054210307": "oscillator", "PAT1220-C-6DB-T5": "attenuator", "YAT-3A+": "attenuator",
    "5400BL15B0050001E": "balun", "CONSMA003.062": "connector", "DM3BT-DSF-PEJS": "connector", "PJ-102AH": "connector",
    "USB4105-GF-A": "connector", "B3U-1000P": "switch", "KT-0603R": "LED",
}

# ---- named gaps ----------------------------------------------------------------------------------------------------
ABM10_STD = rng("abm10_std", "abracon-abm10-datasheet", 1, -10, 60, "Standard specifications: operating temperature -10 to +60 C ('See options')",
                symbol="Operating Temperature", kind="standard operating range (the option -167 is not decoded)")
ABM10_WIDEST = rng("abm10_widest", "abracon-abm10-datasheet", 1, -40, 125, "Options table: the widest operating-temperature option, -40 to +125 C (K50 and K100)",
                   symbol="-40", primary=False, kind="widest listed option")
GAPS = {
    "ABM10-167-12.000MHZ-T3": ("the ABM10 sheet's option table (p1) decodes the operating temperature, frequency tolerance and load capacitance "
                               "but not the '-167' of Y1's part number, so the range this crystal is built for is unknown: the row tests the sheet's "
                               "standard range (-10 to +60 C) and, beside it, the widest option (-40 to +125 C)"),
    "2.54-2*8PPin": ("J2's sheet (BOOMELE 2.54 2x8 header, 1 page) states a soldering temperature of 230 C for 10 s and no operating "
                     "temperature: no rating exists to test against"),
    "": "no MPN: the Z1 coupler is a 15 dB directional coupler drawn in copper on the board (footprint Directional_Coupler_15dB), not a purchased part",
}
FB4_NOTE = ("FB4's MPN is BLM18KG221SN1D (value field BLM18PG181SN1D). Its own row is in the Murata BLM18 series specification "
            "already on file (manifest murata-blm18pg181sn1d-datasheet, p2): the gap is closed by that sheet, not a new file. power.yaml's "
            "dissipation for FB4 was computed at the PG181 DCR (90 / 180 mohm), so the current it implies is inverted with that DCR")
R306_NOTE = ("no sheet of its own on file: the Uniroyal series sheet (manifest dk-0402wgf1001tce, the document behind every other 0402WGF line) "
             "covers it by its part-number code (p2: 0402, WG 1/16 W, F 1 %); the part is not on the board file (T11), so the row is flagged and rated at the hottest placed part's temperature as a bound")
