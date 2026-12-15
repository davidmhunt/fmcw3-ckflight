"""PDF-verified supply-pin voltage limits & bead-drop currents for every 2-RX consumer IC.

Every limit and current below was independently verified against the PDFs in `datasheets/files/`
(1-indexed PDF pages; PLAN.md Rule 7).
"""
from __future__ import annotations

import pathlib
import sys
from dataclasses import dataclass

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from . import ld39200, lmr51420, lp5907, tps7a49  # noqa: E402

TABLE = AK.Constants()
c = TABLE.const


@dataclass(frozen=True)
class PinLimitSpec:
    """Verified supply-pin voltage limit specification for one `(rail, part, pin_group)` row."""
    row_key: str               # unique suffix within rail/part (e.g. "vccint", "vccaux", "vdd")
    pin_group: str             # human-readable pin function label
    rec_min_v: float
    rec_max_v: float
    abs_max_v: float | None
    limit_type: str            # "recommended" | "spec_table" | "operating_note"
    sheet: str                 # datasheets/manifest.yaml id
    rec_page: int              # 1-indexed PDF page for rec_min/rec_max
    abs_page: int | None       # 1-indexed PDF page for abs_max
    note: str = ""
    i_bead_typ_a: float = 0.0  # typical current through upstream series bead (if any)
    i_bead_max_a: float = 0.0  # worst-case current through upstream series bead (if any)
    bead_note: str = ""


# Register key consumer-IC datasheet constants into TABLE so tests can validate every manifest id + page
# U30 XC7A100T-1FTG256I (DS181 v1.27.1)
DS181 = "amd-ds181-artix7-datasheet"
c("u30_vccint_min_v", 0.95, DS181, 2, "Table 2 Rec Op VCCINT/VCCBRAM (-1 grade) min")
c("u30_vccint_max_v", 1.05, DS181, 2, "Table 2 Rec Op VCCINT/VCCBRAM (-1 grade) max")
c("u30_vccint_abs_max_v", 1.10, DS181, 1, "Table 1 Abs Max VCCINT/VCCBRAM")
c("u30_vccaux_min_v", 1.71, DS181, 2, "Table 2 Rec Op VCCAUX/VCCADC min (p2-3)")
c("u30_vccaux_max_v", 1.89, DS181, 2, "Table 2 Rec Op VCCAUX/VCCADC max (p2-3)")
c("u30_vccaux_abs_max_v", 2.00, DS181, 1, "Table 1 Abs Max VCCAUX/VCCADC (p1-2)")
c("u30_vcco33_min_v", 3.135, DS181, 3, "Table 2 Note 5: 3.3 V HR bank VCCO = 3.3 V +-5% -> 3.135 V min", source_kind="derived")
c("u30_vcco33_max_v", 3.465, DS181, 2, "Table 2 Rec Op HR bank VCCO max (3.3 V +5%)")
c("u30_vcco_abs_max_v", 3.60, DS181, 1, "Table 1 Abs Max HR bank VCCO")
c("u30_tj_i_max_c", 100.0, DS181, 3, "Table 2 Rec Op TJ max for Industrial (I) grade (-40..100 C)")

# U50 / U51 TPS3808G09DBVR / G18DBVR
TPS3808 = "ti-tps3808-datasheet"
c("tps3808_vdd_min_v", 1.70, TPS3808, 5, "Sec. 6.3 Rec Op VDD min (-40..125 C)")
c("tps3808_vdd_max_v", 6.50, TPS3808, 5, "Sec. 6.3 Rec Op VDD max")
c("tps3808_sense_min_v", 0.0, TPS3808, 5, "Sec. 6.3 Rec Op VSENSE min")
c("tps3808_sense_max_v", 6.50, TPS3808, 5, "Sec. 6.3 Rec Op VSENSE max (independent of VDD)")
c("tps3808_abs_max_v", 7.00, TPS3808, 5, "Sec. 6.1 Abs Max VDD and SENSE")

# U7 TLV172IDCKT
TLV172 = "ti-tlv172-datasheet"
c("tlv172_vs_min_v", 4.50, TLV172, 7, "Sec. 7.3 Rec Op single supply V+ min")
c("tlv172_vs_max_v", 36.0, TLV172, 7, "Sec. 7.3 Rec Op single supply V+ max")
c("tlv172_vs_abs_max_v", 40.0, TLV172, 7, "Sec. 7.1 Abs Max V+")

# U29 ADL5802ACPZ-R7
ADL5802 = "adi-adl5802-datasheet"
c("adl5802_vpos_min_v", 4.75, ADL5802, 3, "Table 1 Specifications VPOS min")
c("adl5802_vpos_max_v", 5.25, ADL5802, 3, "Table 1 Specifications VPOS max")
c("adl5802_vpos_abs_max_v", 5.50, ADL5802, 5, "Table 2 Abs Max VPOS")
c("adl5802_ipos_typ_a", 0.220, ADL5802, 3, "Table 1 Quiescent current typ (VSET=4 V, 25 C)")
c("adl5802_ipos_max_a", 0.300, ADL5802, 3, "Table 1 Quiescent current max (VSET=4 V)")

# U14 QPA9501TR13
QPA9501 = "qorvo-qpa9501-datasheet"
c("qpa9501_vcc_min_v", 3.15, QPA9501, 2, "Rec Op Conditions VCC1-3 min")
c("qpa9501_vcc_max_v", 5.50, QPA9501, 2, "Rec Op Conditions VCC1-3 max")
c("qpa9501_vcc_abs_max_v", 6.00, QPA9501, 2, "Abs Max VCC1-3")
c("qpa9501_icc_22dbm_typ_a", 0.520, QPA9501, 2, "Supply current typ at Pout=22 dBm LTE (floor only; P12)")
c("qpa9501_icc_22dbm_max_a", 0.650, QPA9501, 2, "Supply current max at Pout=22 dBm LTE (floor only; P12)")

# U1 ADF4158CCPZ-RL7
ADF4158 = "adi-adf4158-datasheet"
c("adf4158_avdd_min_v", 2.70, ADF4158, 4, "Table 1 Specifications AVDD/DVDD/SDVDD min")
c("adf4158_avdd_max_v", 3.30, ADF4158, 4, "Table 1 Specifications AVDD/DVDD/SDVDD max")
c("adf4158_avdd_abs_max_v", 4.00, ADF4158, 7, "Table 4 Abs Max VDD to GND")
c("adf4158_vp_max_v", 5.50, ADF4158, 4, "Table 1 Specifications VP max (min = AVDD)")
c("adf4158_vp_abs_max_v", 5.80, ADF4158, 7, "Table 4 Abs Max VP to GND")
c("adf4158_icp_typ_a", 0.005, ADF4158, 4, "Table 1 ICP = 5 mA typ @ RSET=5.1 kOhm (no separate I_VP spec)")

# U9 / U13 TRF37A73IDSGR
TRF37A73 = "ti-trf37a73-datasheet"
c("trf37a73_vcc_min_v", 3.00, TRF37A73, 4, "Sec. 6.3 Rec Op VCC min")
c("trf37a73_vcc_max_v", 3.45, TRF37A73, 4, "Sec. 6.3 Rec Op VCC max")
c("trf37a73_vcc_abs_max_v", 3.60, TRF37A73, 4, "Sec. 6.1 Abs Max VCC")
c("trf37a73_icc_typ_a", 0.055, TRF37A73, 5, "Sec. 6.5 EC ICC typ")
c("trf37a73_icc_max_a", 0.065, TRF37A73, 5, "Sec. 6.5 EC ICC max")

# U10 HMC431LP4E
HMC431 = "adi-hmc431lp4-datasheet"
c("hmc431_vcc_min_v", 2.75, HMC431, 3, "Typical Supply Current vs. Vcc operating note min")
c("hmc431_vcc_max_v", 3.25, HMC431, 3, "Typical Supply Current vs. Vcc operating note max")
c("hmc431_vcc_abs_max_v", 3.50, HMC431, 3, "Abs Max Vcc")
c("hmc431_icc_3v0_typ_a", 0.027, HMC431, 1, "Supply current typ at 3.0 V (no max published)")
c("hmc431_icc_3v25_typ_a", 0.034, HMC431, 3, "Typical Supply Current table at 3.25 V (highest published; no max)")

# U11 / U16 SKY65404-31
SKY65404 = "skyworks-sky65404-datasheet"
c("sky65404_vcc_min_v", 2.80, SKY65404, 2, "Table 3 Rec Op VCC min")
c("sky65404_vcc_max_v", 5.00, SKY65404, 2, "Table 3 Rec Op VCC max")
c("sky65404_vcc_abs_max_v", 5.50, SKY65404, 2, "Table 2 Abs Max VCC")
c("sky65404_ven_min_v", 2.50, SKY65404, 2, "Table 3 Rec Op V_ENABLE high min")
c("sky65404_ven_max_v", 3.50, SKY65404, 2, "Table 3 Rec Op V_ENABLE high max")
c("sky65404_ven_abs_max_v", 5.00, SKY65404, 2, "Table 2 Abs Max V_ENABLE")
c("sky65404_itot_typ_a", 0.0133, SKY65404, 3, "Table 4 drain 11 mA + enable 2.3 mA typ", source_kind="derived")
c("sky65404_itot_max_a", 0.0180, SKY65404, 3, "Table 4 drain 15 mA + enable 3.0 mA max (both behind FB6/FB8)", source_kind="derived")

# U8 LTC2292IUP#PBF
LTC2292 = "adi-ltc2293-2292-2291-datasheet"
c("ltc2292_vdd_min_v", 2.70, LTC2292, 5, "Power Requirements Note 9 Rec Op VDD min")
c("ltc2292_vdd_max_v", 3.40, LTC2292, 5, "Power Requirements Note 9 Rec Op VDD max")
c("ltc2292_ovdd_min_v", 0.50, LTC2292, 5, "Power Requirements Note 9 Rec Op OVDD min")
c("ltc2292_ovdd_max_v", 3.60, LTC2292, 5, "Power Requirements Note 9 Rec Op OVDD max")
c("ltc2292_vdd_abs_max_v", 4.00, LTC2292, 2, "Abs Max VDD (header sets OVDD = VDD)")

# U45 LT6232CGN#PBF
LT6232 = "adi-lt6232-datasheet"
c("lt6232_vs_min_v", 3.00, LT6232, 4, "EC PSRR / supply range min (3 V to 10 V specified; 12.6 V is abs max)")
c("lt6232_vs_max_v", 10.0, LT6232, 4, "EC specified supply max (+-5 V / 10 V total; 12.6 V p2 is abs max)")
c("lt6232_vs_abs_max_v", 12.6, LT6232, 2, "Abs Max total supply voltage V+ to V-")

# U6 PL133-37TI-R
PL133 = "microchip-pl133-37-datasheet"
c("pl133_vdd_min_v", 1.62, PL133, 3, "DC Specifications Operating Voltage min (1.62..3.63 V)")
c("pl133_vdd_max_v", 3.63, PL133, 3, "DC Specifications Operating Voltage max")
c("pl133_vdd_abs_max_v", 4.60, PL133, 3, "Abs Max VDD")
c("pl133_idd_noload_typ_a", 0.0012, PL133, 3, "DC Specs IDD no-load typ @ 3.3 V, 25 MHz (no max specified)")

# Y2 TG2520SMN (X1G0054210307)
TG2520 = "epson-tg2520smn-datasheet"
c("tg2520_vcc_min_v", 2.66, TG2520, 1, "Part-specific Operating Conditions [2] Vcc min")
c("tg2520_vcc_max_v", 3.465, TG2520, 1, "Part-specific Operating Conditions [2] Vcc max")
c("tg2520_vcc_abs_max_v", 4.00, TG2520, 4, "Abs Max [2] VCC-GND")
c("tg2520_icc_max_a", 0.0018, TG2520, 1, "Part-specific Icc max at 40 MHz")

# U32 93LC46BT-I/OT
EEPROM_93LC46B = "microchip-93lc46b-datasheet"
c("e93lc46b_vcc_min_v", 2.50, EEPROM_93LC46B, 1, "Device Selection Table 93LC46B VCC min (2.5..5.5 V)")
c("e93lc46b_vcc_max_v", 5.50, EEPROM_93LC46B, 1, "Device Selection Table 93LC46B VCC max")
c("e93lc46b_vcc_abs_max_v", 7.00, EEPROM_93LC46B, 3, "Sec. 1.0 Abs Max VCC")

# U33 FT2232HL-REEL
FT2232H = "ftdi-ft2232h-datasheet"
c("ft2232h_vccio_min_v", 2.97, FT2232H, 47, "Table 5.2 DC Characteristics VCCIO min")
c("ft2232h_vccio_max_v", 3.63, FT2232H, 47, "Table 5.2 DC Characteristics VCCIO max")
c("ft2232h_vccio_abs_max_v", 4.00, FT2232H, 47, "Table 5.1 Abs Max VCCIO")
c("ft2232h_vregin_min_v", 3.00, FT2232H, 47, "Table 5.2 Operating Voltage VREGIN min (no abs max listed)")
c("ft2232h_vregin_max_v", 3.60, FT2232H, 47, "Table 5.2 Operating Voltage VREGIN max")
c("ft2232h_vphy_min_v", 3.00, FT2232H, 49, "Table 5.4 VPHY/VPLL min (no abs max listed)")
c("ft2232h_vphy_max_v", 3.60, FT2232H, 49, "Table 5.4 VPHY/VPLL max")
c("ft2232h_iccphy_typ_a", 0.030, FT2232H, 49, "Table 5.4 Iccphy typ (480 MHz HS)")
c("ft2232h_iccphy_max_a", 0.060, FT2232H, 49, "Table 5.4 Iccphy max (shared budget across FB12/FB14)")

# U40 W25Q128JVPIQ (PDF p61 = printed p60)
W25Q128 = "winbond-w25q128jv-datasheet"
c("w25q128_vcc_min_v", 2.70, W25Q128, 61, "Sec. 9.2 Operating Ranges VCC min (3.0 V for 133 MHz; PDF p61)")
c("w25q128_vcc_max_v", 3.60, W25Q128, 61, "Sec. 9.2 Operating Ranges VCC max (PDF p61)")
c("w25q128_vcc_abs_max_v", 4.60, W25Q128, 61, "Sec. 9.1 Abs Max VCC (PDF p61)")

# Keyed by `(rail_name, refdes)` -> list[PinLimitSpec] (some ICs have multiple distinct supply pin groups on one rail)
# Rail names match canonical names: 12V, 1V0, 3V8, 5V6, 10V, 5V, 1V8, 3V3A, 3V3D, 3V0, ADC_3V0
CONSUMER_PIN_SPECS: dict[tuple[str, str], list[PinLimitSpec]] = {
    # 12V rail (after FB11)
    ("12V", "U17"): [PinLimitSpec("vin", "VIN (pins 3, 5)", lmr51420.VIN_REC_MIN_V, lmr51420.VIN_REC_MAX_V, lmr51420.VIN_ABS_MAX_V, "recommended", lmr51420.SHEET, 4, 4)],
    ("12V", "U18"): [PinLimitSpec("vin", "VIN (pins 3, 5)", lmr51420.VIN_REC_MIN_V, lmr51420.VIN_REC_MAX_V, lmr51420.VIN_ABS_MAX_V, "recommended", lmr51420.SHEET, 4, 4)],
    ("12V", "U19"): [PinLimitSpec("vin", "VIN (pins 3, 5)", lmr51420.VIN_REC_MIN_V, lmr51420.VIN_REC_MAX_V, lmr51420.VIN_ABS_MAX_V, "recommended", lmr51420.SHEET, 4, 4)],
    ("12V", "U21"): [PinLimitSpec("in", "IN (pins 5, 8)", tps7a49.VIN_REC_MIN_V, tps7a49.VIN_REC_MAX_V, tps7a49.VIN_ABS_MAX_V, "recommended", tps7a49.SHEET, 5, 5, "35 V rec max (36 V abs max)")],
    # 10V rail
    ("10V", "U7"): [PinLimitSpec("vplus", "V+ (pin 5)", 4.50, 36.0, 40.0, "recommended", TLV172, 7, 7)],
    # 1V0 rail
    ("1V0", "U30"): [PinLimitSpec("vccint", "VCCINT / VCCBRAM", 0.95, 1.05, 1.10, "recommended", DS181, 2, 1, "-1 speed grade")],
    ("1V0", "U50"): [PinLimitSpec("sense", "SENSE (pin 5)", 0.0, 6.50, 7.00, "recommended", TPS3808, 5, 5)],
    # 3V8 rail
    ("3V8", "U20"): [PinLimitSpec("in", "IN / EN (pins 1, 3)", lp5907.VIN_REC_MIN_V, lp5907.VIN_REC_MAX_V, lp5907.VIN_ABS_MAX_V, "recommended", lp5907.SHEET, 4, 4)],
    ("3V8", "U39"): [PinLimitSpec("in", "IN / EN (pins 1, 3)", lp5907.VIN_REC_MIN_V, lp5907.VIN_REC_MAX_V, lp5907.VIN_ABS_MAX_V, "recommended", lp5907.SHEET, 4, 4)],
    ("3V8", "U23"): [PinLimitSpec("in", "IN (pins 7, 8)", ld39200.VIN_REC_MIN_V, ld39200.VIN_REC_MAX_V, ld39200.VIN_ABS_MAX_V, "recommended", ld39200.SHEET, 6, 5)],
    ("3V8", "U24"): [PinLimitSpec("in", "IN / EN (pins 6, 7, 8)", ld39200.VIN_REC_MIN_V, ld39200.VIN_REC_MAX_V, ld39200.VIN_ABS_MAX_V, "recommended", ld39200.SHEET, 6, 5)],
    ("3V8", "U25"): [PinLimitSpec("in", "IN (pin 6)", ld39200.VIN_REC_MIN_V, ld39200.VIN_REC_MAX_V, ld39200.VIN_ABS_MAX_V, "recommended", ld39200.SHEET, 7, 5)],
    ("3V8", "U50"): [PinLimitSpec("vdd", "VDD (pin 6)", 1.70, 6.50, 7.00, "recommended", TPS3808, 5, 5)],
    ("3V8", "U51"): [PinLimitSpec("vdd", "VDD (pin 6)", 1.70, 6.50, 7.00, "recommended", TPS3808, 5, 5)],
    # 5V6 rail
    ("5V6", "U22"): [PinLimitSpec("in", "IN / EN (pins 6, 7, 8)", ld39200.VIN_REC_MIN_V, ld39200.VIN_REC_MAX_V, ld39200.VIN_ABS_MAX_V, "recommended", ld39200.SHEET, 6, 5)],
    # 5V rail
    ("5V", "U29"): [PinLimitSpec("vpos", "VPOS (pins 6, 13, 24 via FB13)", 4.75, 5.25, 5.50, "spec_table", ADL5802, 3, 5, "Table 1 spec (no separate Rec Op table)", 0.220, 0.300, "FB13 BLM18PG181SN1D")],
    ("5V", "U14"): [PinLimitSpec("vcc", "VCC1-3 (pins 18, 19, 20 via FB4)", 3.15, 5.50, 6.00, "recommended", QPA9501, 2, 2, "FB4 BLM18KG221SN1D datasheet missing (T3); 22 dBm current floor (P12)", 0.520, 0.650, "FB4 missing sheet (T3): 0 mV applied")],
    ("5V", "U1"): [PinLimitSpec("vp", "VP (pin 22 via FB2)", 3.30, 5.50, 5.80, "spec_table", ADF4158, 4, 7, "Table 1 requires AVDD <= VP <= 5.5 V; using nominal 3.3 V floor (AVDD max 3.535 V on 3V3A)", 0.005, 0.005, "FB2 BLM18PG181SN1D (ICP 5 mA typ; no I_VP max)")],
    # 3V0 rail
    ("3V0", "U9"): [PinLimitSpec("vcc", "VCC (pins 1, 7 via FB5)", 3.00, 3.45, 3.60, "recommended", TRF37A73, 4, 4, "", 0.055, 0.065, "FB5 BLM18PG181SN1D")],
    ("3V0", "U13"): [PinLimitSpec("vcc", "VCC (pins 1, 7 via FB7)", 3.00, 3.45, 3.60, "recommended", TRF37A73, 4, 4, "", 0.055, 0.065, "FB7 BLM18PG181SN1D")],
    ("3V0", "U10"): [PinLimitSpec("vcc", "Vcc (pin 20 via FB3)", 2.75, 3.25, 3.50, "operating_note", HMC431, 3, 3, "Operating note under Typical Supply Current table; no max Icc published (34 mA typ @ 3.25 V used)", 0.027, 0.034, "FB3 BLM18PG181SN1D")],
    ("3V0", "U11"): [
        PinLimitSpec("vcc", "VCC (pin 6 via FB6)", 2.80, 5.00, 5.50, "recommended", SKY65404, 2, 2, "", 0.0133, 0.018, "FB6 BLM18PG181SN1D (drain+enable 18 mA max)"),
        PinLimitSpec("ven", "V_ENABLE (pin 1 via FB6 + R)", 2.50, 3.50, 5.00, "recommended", SKY65404, 2, 2, "Fed from FB6 output through 100 ohm R22 (up to 3 mA enable current)", 0.0133, 0.018, "FB6 BLM18PG181SN1D + 100 ohm series R22"),
    ],
    ("3V0", "U16"): [
        PinLimitSpec("vcc", "VCC (pin 6 via FB8)", 2.80, 5.00, 5.50, "recommended", SKY65404, 2, 2, "", 0.0133, 0.018, "FB8 BLM18PG181SN1D (drain+enable 18 mA max)"),
        PinLimitSpec("ven", "V_ENABLE (pin 1 via FB8 + R)", 2.50, 3.50, 5.00, "recommended", SKY65404, 2, 2, "Fed from FB8 output through 100 ohm R23 (up to 3 mA enable current)", 0.0133, 0.018, "FB8 BLM18PG181SN1D + 100 ohm series R23"),
    ],
    # ADC 3V0 rail
    ("ADC_3V0", "U8"): [PinLimitSpec("vdd", "VDD (pins 7, 10, 18, 63)", 2.70, 3.40, 4.00, "recommended", LTC2292, 5, 2, "Power Requirements Note 9")],
    # 1V8 rail
    ("1V8", "U30"): [PinLimitSpec("vccaux", "VCCAUX / VCCADC", 1.71, 1.89, 2.00, "recommended", DS181, 2, 1)],
    ("1V8", "U51"): [PinLimitSpec("sense", "SENSE (pin 5)", 0.0, 6.50, 7.00, "recommended", TPS3808, 5, 5)],
    # 3V3A rail
    ("3V3A", "U1"): [PinLimitSpec("avdd", "AVDD / DVDD / SDVDD", 2.70, 3.30, 4.00, "spec_table", ADF4158, 4, 7, "Table 1 spec (no separate Rec Op table)")],
    ("3V3A", "U45"): [PinLimitSpec("vplus", "V+ (pin 4)", 3.00, 10.0, 12.6, "spec_table", LT6232, 4, 2, "EC guarantees 3..10 V (+-5 V); 12.6 V p2 is abs max")],
    # 3V3D rail
    ("3V3D", "U30"): [PinLimitSpec("vcco", "VCCO (3.3 V HR banks)", 3.135, 3.465, 3.60, "recommended", DS181, 3, 1, "Table 2 Note 5: 3.3 V +-5% (aggregate HR range 1.14..3.465 V)")],
    ("3V3D", "U8"): [PinLimitSpec("ovdd", "OVDD (pins 32, 49)", 0.50, 3.60, 4.00, "recommended", LTC2292, 5, 2, "Abs max 4 V implied via OVDD=VDD header p2")],
    ("3V3D", "U6"): [PinLimitSpec("vdd", "VDD (pin 5 via FB1)", 1.62, 3.63, 4.60, "spec_table", PL133, 3, 3, "DC Specs 1.62..3.63 V; no max IDD published (9.9 mA combined FB1 budget incl. 40 MHz load)", 0.004, 0.0099, "FB1 BLM18PG181SN1D (shared with Y2)")],
    ("3V3D", "Y2"): [PinLimitSpec("vcc", "Vcc (pin 4 via FB1)", 2.66, 3.465, 4.00, "recommended", TG2520, 1, 4, "Part-specific X1G0054210307 spec p1", 0.004, 0.0099, "FB1 BLM18PG181SN1D (shared with U6)")],
    ("3V3D", "U32"): [PinLimitSpec("vcc", "VCC (pin 6)", 2.50, 5.50, 7.00, "recommended", EEPROM_93LC46B, 1, 3, "93LC46B range 2.5..5.5 V p1 (not 93AA46 1.8 V)")],
    ("3V3D", "U33"): [
        PinLimitSpec("vccio", "VCCIO (pins 20, 31, 42, 56)", 2.97, 3.63, 4.00, "spec_table", FT2232H, 47, 47),
        PinLimitSpec("vregin", "VREGIN (pin 50)", 3.00, 3.60, None, "spec_table", FT2232H, 47, None, "No abs max listed in Table 5.1 p47"),
        PinLimitSpec("vphy_vpll", "VPHY / VPLL (pins 4, 9 via FB12/FB14)", 3.00, 3.60, None, "spec_table", FT2232H, 49, None, "No abs max listed in Table 5.1 p47", 0.030, 0.060, "FB12/FB14 BLM18PG181SN1D (Iccphy 60 mA max)"),
    ],
    ("3V3D", "U40"): [PinLimitSpec("vcc", "VCC (pin 8)", 2.70, 3.60, 4.60, "recommended", W25Q128, 61, 61, "PDF p61 (printed p60); 3.0..3.6 V for 133 MHz")],
}
