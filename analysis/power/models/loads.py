"""PWR-02: typical and maximum current of every load, the sums per rail and at the 12 V input.

Every load of a rail is one row: a datasheet current with its page, a value computed from the netlist (a
divider, a pull-up, an LED resistor), or a named assumption on a flagged row. A regulator's input current is
its output current plus its own supply current (LDO) or the output power over the efficiency of the datasheet's
curve (buck). The rails are summed from the leaves (10 V, 5 V, 1.8 V, 3.3 V, 3.0 V) to the two intermediate
bucks (3.8 V, 5.6 V) and then to the 12 V input, where the buck currents are taken at the lowest input voltage
(a constant-power load draws most current there).

Page numbers are 1-indexed PDF pages of `datasheets/files/`. `TABLE` registers every datasheet constant so the
test can compare it with the page text; values read from a plot are `curve`, values built from table entries
are `derived`.
"""
from __future__ import annotations

import math
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import passives as PAS  # noqa: E402

FW_REPORT = ROOT / "spec" / "firmware" / "power_routed_excerpt.rpt"

TABLE = AK.Constants()
c = TABLE.const

# ---------------------------------------------------------------------------------------------- datasheet currents (A)
# AMD DS181, XC7A100T, -1 speed grade, 1.0 V: typical quiescent current at 85 C junction, blank device (Table 5 notes 1-2)
DS181 = "amd-ds181-artix7-datasheet"
ICCINTQ_A = c("ds181_iccintq_a", 0.155, DS181, 5, "Table 5 ICCINTQ XC7A100T -1 (typ at 85 C Tj)")
ICCOQ_A = c("ds181_iccoq_a", 0.004, DS181, 5, "Table 5 ICCOQ XC7A100T (typ at 85 C Tj, per device)")
ICCAUXQ_A = c("ds181_iccauxq_a", 0.036, DS181, 6, "Table 5 ICCAUXQ XC7A100T -1 (typ at 85 C Tj)")
ICCBRAMQ_A = c("ds181_iccbramq_a", 0.004, DS181, 7, "Table 5 ICCBRAMQ XC7A100T -1 (typ at 85 C Tj)")
TJ_REF_QUIESCENT_C = c("ds181_tj_ref_c", 85.0, DS181, 7, "Table 5 note 1: typical values at nominal voltage, 85 C junction", source_kind="derived")
TJ_RATED_C = c("ds181_tj_i_max_c", 100.0, DS181, 3, "Table 2 TJ max industrial grade (MPN XC7A100T-1FTG256I)")

# ADF4158 U1 (3V3A): IDD for AVDD + DVDD + SDVDD; no VP current is specified, only the pump current ICP
ADF = "adi-adf4158-datasheet"
ADF_IDD_TYP_A = c("adf4158_idd_typ_a", 0.023, ADF, 4, "Table 1 IDD typ (AVDD, DVDD, SDVDD)")
ADF_IDD_MAX_A = c("adf4158_idd_max_a", 0.032, ADF, 4, "Table 1 IDD max (AVDD, DVDD, SDVDD)")
ADF_ICP_A = c("adf4158_icp_a", 0.005, ADF, 4, "Table 1 ICP 5 mA at RSET 5.1 kohm (no VP supply current is given)")

# LT6232 U45 (3V3A): quad, supply current per amplifier
LT6232 = "adi-lt6232-datasheet"
LT_IS_TYP_A = c("lt6232_is_typ_a", 0.00315, LT6232, 4, "IS per amplifier typ at 25 C, VS = 3.3 V and 5 V", symbol="Supply Current per Amplifier")
LT_IS_MAX_A = c("lt6232_is_max_a", 0.0044, LT6232, 6, "IS per amplifier max, -40 to 85 C", symbol="Supply Current per Amplifier")
LT_AMPLIFIERS = 4

# LTC2292 U8: VDD (ADC_3V0) at fS(MAX) 40 Msps, both ADCs; OVDD current from the plot at 40 Msps with OVDD 1.8 V
LTC = "adi-ltc2293-2292-2291-datasheet"
LTC_IVDD_TYP_A = c("ltc2292_ivdd_typ_a", 0.078, LTC, 5, "IVDD both ADCs at fS(MAX), LTC2292 column typ")
LTC_IVDD_MAX_A = c("ltc2292_ivdd_max_a", 0.095, LTC, 5, "IVDD both ADCs at fS(MAX), LTC2292 column max")
LTC_IOVDD_1V8_A = c("ltc2292_iovdd_1v8_a", 0.0049, LTC, 9, "Fig. LTC2292 IOVDD vs sample rate at 40 Msps, OVDD = 1.8 V (read from the plot)", source_kind="curve")
LTC_OVDD_PLOT_V = 1.8
LTC_OUTPUT_PINS = 24

# ADL5802 U29 (5V): quiescent current at VSET = 4 V
ADL = "adi-adl5802-datasheet"
ADL_IQ_TYP_A = c("adl5802_iq_typ_a", 0.220, ADL, 3, "Table 1 Quiescent Current typ (both channels)")
ADL_IQ_MAX_A = c("adl5802_iq_max_a", 0.300, ADL, 3, "Table 1 Quiescent Current max (both channels)")

# QPA9501 U14 (5V): operating current at 22 dBm; TQP5525 sheet (the symbol's name for U14) at 21, 24 and 27.5 dBm
QPA = "qorvo-qpa9501-datasheet"
QPA_ICC22_TYP_A = c("qpa9501_icc22_typ_a", 0.520, QPA, 2, "Icc operating current at Pout = 22 dBm typ")
QPA_ICC22_MAX_A = c("qpa9501_icc22_max_a", 0.650, QPA, 2, "Icc operating current at Pout = 22 dBm max")
QPA_EN_A = c("qpa9501_en_a", 0.0001, QPA, 2, "PA Enable Current max (from the PA_EN pin)")
TQP = "qorvo-tqp5525-datasheet"
TQP_21_TYP_A = c("tqp5525_icc21_typ_a", 0.475, TQP, 3, "Operating Current at POUT = +21 dBm typ")
TQP_21_MAX_A = c("tqp5525_icc21_max_a", 0.550, TQP, 3, "Operating Current at POUT = +21 dBm max")
TQP_24_TYP_A = c("tqp5525_icc24_typ_a", 0.600, TQP, 3, "Operating Current at POUT = +24 dBm typ")
TQP_24_MAX_A = c("tqp5525_icc24_max_a", 0.675, TQP, 3, "Operating Current at POUT = +24 dBm max")
TQP_275_TYP_A = c("tqp5525_icc275_typ_a", 0.750, TQP, 3, "Operating Current at POUT = +27.5 dBm typ")
TQP_275_MAX_A = c("tqp5525_icc275_max_a", 0.850, TQP, 3, "Operating Current at POUT = +27.5 dBm max")

# RF parts on 3V0
TRF = "ti-trf37a73-datasheet"
TRF_ICC_TYP_A = c("trf37a73_icc_typ_a", 0.055, TRF, 5, "Total supply current typ")
TRF_ICC_MAX_A = c("trf37a73_icc_max_a", 0.065, TRF, 5, "Total supply current max")
HMC = "adi-hmc431lp4-datasheet"
HMC_ICC_TYP_A = c("hmc431_icc_3v0_typ_a", 0.027, HMC, 1, "Supply Current (Icc) at Vcc = 3.0 V typ")
HMC_ICC_HI_A = c("hmc431_icc_3v25_a", 0.034, HMC, 3, "Typical Supply Current vs. Vcc at 3.25 V (the highest row; no maximum is published)")
SKY = "skyworks-sky65404-datasheet"
SKY_ID_TYP_A = c("sky65404_id_typ_a", 0.011, SKY, 3, "Drain current typ at V_ENABLE = 3 V")
SKY_ID_MAX_A = c("sky65404_id_max_a", 0.015, SKY, 3, "Drain current max at V_ENABLE = 3 V")
SKY_IEN_TYP_A = c("sky65404_ien_typ_a", 0.0023, SKY, 3, "V_ENABLE current IEN_HIGH typ at V_ENABLE = 3 V")
SKY_IEN_MAX_A = c("sky65404_ien_max_a", 0.0030, SKY, 3, "V_ENABLE current IEN_HIGH max at V_ENABLE = 3 V")

# 3V3D parts
PL133 = "microchip-pl133-37-datasheet"
PL_IDD_A = c("pl133_idd_a", 0.0012, PL133, 3, "Supply Current, Dynamic at VDD = 3.3 V, 25 MHz, no load")
PL_FREF_HZ = 25e6
PL_CTEST_F = 15e-12
TG = "epson-tg2520smn-datasheet"
TG_ICC_MAX_A = c("tg2520_icc_max_a", 0.0018, TG, 1, "Current consumption Icc max (10 kohm // 10 pF)")
E93 = "microchip-93lc46b-datasheet"
E93_WRITE_A = c("e93lc46b_icc_write_a", 0.002, E93, 3, "D8 ICC write current max, FCLK = 3 MHz")
E93_STBY_A = c("e93lc46b_iccs_a", 1e-6, E93, 3, "D10 ICCS standby current max, I-temp")
W25 = "winbond-w25q128jv-datasheet"
W25_STBY_TYP_A = c("w25q128_icc1_typ_a", 10e-6, W25, 63, "ICC1 standby current typ")
W25_READ_MAX_A = c("w25q128_icc3_104_max_a", 0.020, W25, 63, "ICC3 current read data, dual/quad 104 MHz, max")
FT = "ftdi-ft2232h-datasheet"
FT_ICC1_A = c("ft2232h_icc1_a", 0.070, FT, 47, "Icc1 core operating supply current, normal operation, typ")
FT_IREG_A = c("ft2232h_ireg_a", 0.150, FT, 47, "Ireg regulator current max (VREGIN = 3.3 V)")
FT_ICCPHY_TYP_A = c("ft2232h_iccphy_typ_a", 0.030, FT, 49, "Iccphy PHY operating current typ at 480 Mbit/s")
FT_ICCPHY_MAX_A = c("ft2232h_iccphy_max_a", 0.060, FT, 49, "Iccphy PHY operating current max at 480 Mbit/s")

# supervisors, op-amp, regulators' own current
TPS3808 = "ti-tps3808-datasheet"
SUP_IDD_TYP_A = c("tps3808_idd_typ_a", 2.4e-6, TPS3808, 6, "IDD supply current typ, VDD = 3.3 V")
SUP_IDD_MAX_A = c("tps3808_idd_max_a", 6e-6, TPS3808, 6, "IDD supply current max, VDD = 6.5 V")
TLV = "ti-tlv172-datasheet"
TLV_IQ_TYP_A = c("tlv172_iq_typ_a", 0.0016, TLV, 9, "IQ quiescent current per amplifier typ")
TLV_IQ_MAX_A = c("tlv172_iq_max_a", 0.0023, TLV, 9, "IQ quiescent current per amplifier max")
LD = "st-ld39200-datasheet"
LD_IQ_TYP_A = c("ld39200_iq_typ_a", 0.001, LD, 7, "IQ quiescent current typ at IOUT = 2 A (the largest row)")
LD_IQ_MAX_A = c("ld39200_iq_max_a", 0.003, LD, 7, "IQ quiescent current max at IOUT = 2 A, -40 to 125 C")
LD_IOUT_A = c("ld39200_iout_a", 2.0, LD, 1, "2 A guaranteed output current", symbol="guaranteed output current")
LP = "ti-lp5907-datasheet"
LP_IQ_TYP_A = c("lp5907_iq_typ_a", 250e-6, LP, 5, "IQ quiescent current typ at IOUT = 250 mA (input minus load)")
LP_IQ_MAX_A = c("lp5907_iq_max_a", 425e-6, LP, 5, "IQ quiescent current max at IOUT = 250 mA (input minus load)")
LP_IOUT_A = c("lp5907_iout_a", 0.250, LP, 5, "Maximum output current")
TPS = "ti-tps7a49-datasheet"
TPS_IGND_TYP_A = c("tps7a49_ignd_typ_a", 49e-6, TPS, 6, "IGND ground current typ at IOUT = 0 mA")
TPS_IGND_100MA_A = c("tps7a49_ignd_100ma_a", 800e-6, TPS, 6, "IGND ground current typ at IOUT = 100 mA (no maximum at load is given)")
TPS_IOUT_A = c("tps7a49_iout_a", 0.150, TPS, 5, "Output current 0 to 150 mA")
LMR = "ti-lmr51420-datasheet"
LMR_IOUT_A = c("lmr51420_iout_a", 2.0, LMR, 4, "Output current IOUT 2 A")

# efficiency of the 1.1 MHz FPWM LMR51420 at VIN = 12 V (red curve), read from the plots; +-2 points
EFF_33V = [(0.001, 0.04), (0.008, 0.29), (0.1, 0.78), (0.2, 0.865), (0.5, 0.91), (1.0, 0.905), (2.0, 0.87)]
EFF_5V = [(0.001, 0.06), (0.008, 0.37), (0.1, 0.84), (0.2, 0.90), (0.5, 0.935), (1.0, 0.93), (2.0, 0.90)]
for _i, (_a, _e) in enumerate(EFF_33V):
    c(f"lmr51420_eff33_{_i}", _e, LMR, 7, f"Fig. 7-3 1.1 MHz, VOUT 3.3 V, FPWM, VIN 12 V: efficiency at {_a} A (read from the plot)", source_kind="curve")
for _i, (_a, _e) in enumerate(EFF_5V):
    c(f"lmr51420_eff5_{_i}", _e, LMR, 7, f"Fig. 7-2 1.1 MHz, VOUT 5 V, FPWM, VIN 12 V: efficiency at {_a} A (read from the plot)", source_kind="curve")
EFF_READ_UNCERTAINTY = 0.03   # efficiency points taken off for the worst case: the plots are read to +-2 points, plus margin

# LED KT-0603R (D1, D2, D3, D5, D6, D7): forward voltage at 20 mA
KENTO = "kento-kt-0603-led-datasheet"
LED_VF_MIN_V = c("kt0603r_vf_min_v", 1.8, KENTO, 3, "VF forward voltage min at IF = 20 mA")
LED_VF_MAX_V = c("kt0603r_vf_max_v", 2.4, KENTO, 3, "VF forward voltage max at IF = 20 mA")
LED_VF_TYP_V = c("kt0603r_vf_typ_v", 2.1, KENTO, 3, "VF typical taken as the middle of the 1.8 to 2.4 V band (the sheet has no typ)", source_kind="derived")

# chokes and inductors in a supply path: DC resistance max and rated current
LQW = "dk-lqw15an9n9j80d"
L13_DCR_OHM = c("lqw15an9n9j80d_dcr_ohm", 0.081, LQW, 6, "DC resistance max, LQW15AN9N9J80D")
L13_IRATED_A = c("lqw15an9n9j80d_irated_a", 1.4, LQW, 6, "Rated current 1400 mA, LQW15AN9N9J80D")
MLG = "dk-mlg1005s0n6bt000"
L24_DCR_OHM = c("mlg1005s0n6bt000_dcr_ohm", 0.10, MLG, 2, "DC resistance max, MLG1005S0N6BT000")
L24_IRATED_A = c("mlg1005s0n6bt000_irated_a", 1.0, MLG, 2, "Rated current 1000 mA, MLG1005S0N6BT000")
APS = "coilank-aps-series-datasheet"
L57_DCR_OHM = c("aps0650m330a_dcr_ohm", 0.178, APS, 6, "DCR 178 mohm max, APS0650M330A")

# ---------------------------------------------------------------------------------------------- named assumptions
FPGA_LEAK_100C = 2.0          # leakage at 100 C junction over the 85 C value of DS181 Table 5: assumed, not in DS181
FPGA_TOGGLE = 4.0             # worst dynamic current over the report's: assumed (report has no activity file)
IO_PIN_C_F = 10e-12           # load per FPGA/ADC output pin: assumed
IO_BUS_HZ = 30e6              # 8-bit FT2232H FIFO at 60 MHz clock: every pin toggling at 30 MHz, assumed
J2_ALLOWANCE_A = 0.100        # J2: no datasheet gives it; P13
SD_MAX_A = 0.200              # SD socket CON1: no card sheet on file; assumed card current
ADC_FS_HZ = 40e6              # LTC2292 sampled at its 40 MHz maximum (Y2, 40 MHz)

A_PA = ("A-PA: the QPA9501 sheet stops at 22 dBm; the current at the required 24.4 dBm is the QPA9501 22 dBm value scaled by the "
        "ratio of the TQP5525 current at 24.4 dBm to its current at 22 dBm (TQP5525 is U14's symbol name; its sheet is not the "
        "QPA9501's), with 24.4 dBm taken at the PA output")
A_J2 = "A-J2: header J2 pins 13 and 15 may draw 100 mA of 3V3D: an allowance, not a datasheet value; the user sets it (P13)"
A_SD = "A-SD: no SD card sheet is on file; the socket CON1 is given a card current of 0 typical and 200 mA maximum (the high-speed card limit of the SD specification, not on file)"
A_FPGA = ("A-FPGA: DS181 Table 5 gives the quiescent current at 85 C junction only; at the rated 100 C junction the leakage is taken as 2.0 times "
          "that value (assumed); the dynamic current is the Vivado report's (typical) and 4 times it (maximum), a report made without an "
          "activity file (confidence Low)")
A_U17 = ("A-U17: the LMR51420 sheet has no 1 V efficiency curve; the loss of U17 (1V0) is the 3.3 V curve's loss at the same output current, "
          "so the 12 V input current and the dissipation of U17 rest on a stand-in")
A_IO = "A-IO: output pin load 10 pF and 30 MHz toggling for the FT2232H FIFO and the ADC output bus; no sheet states the board's pin loads"


# ---------------------------------------------------------------------------------------------- helpers
def _interp(curve: list[tuple[float, float]], i_a: float) -> float:
    """Efficiency of a plotted curve at load `i_a`, linear in log10(current), clamped to its ends."""
    if i_a <= curve[0][0]:
        return curve[0][1]
    if i_a >= curve[-1][0]:
        return curve[-1][1]
    for (a0, e0), (a1, e1) in zip(curve, curve[1:]):
        if a0 <= i_a <= a1:
            t = (math.log10(i_a) - math.log10(a0)) / (math.log10(a1) - math.log10(a0))
            return e0 + t * (e1 - e0)
    raise AssertionError


def buck_input_power(vout_v: float, iout_a: float, curve_vout: float, curve: list[tuple[float, float]], *, derate: float) -> tuple[float, float]:
    """`(P_in, P_loss)` in W: the loss is the curve's loss at the same load current (VOUT_curve * I * (1/eta - 1)), lowered by `derate`."""
    eta = _interp(curve, iout_a) - derate
    loss = curve_vout * iout_a * (1.0 / eta - 1.0)
    return vout_v * iout_a + loss, loss


def fpga_report() -> dict[str, dict[str, float]]:
    """Supply currents (A) of the firmware's Vivado routed power report: `{rail: {total, dynamic, static}}`."""
    text = FW_REPORT.read_text()
    out: dict[str, dict[str, float]] = {}
    for name in ("Vccint", "Vccaux", "Vcco33", "Vccbram", "Vccadc"):
        m = re.search(rf"\|\s*{name}\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|", text)
        if not m:
            raise RuntimeError(f"{name} row not found in {FW_REPORT.name}")
        v, tot, dyn, sta = (float(x) for x in m.groups())
        out[name] = {"v": v, "total": tot, "dynamic": dyn, "static": sta}
    return out


def _src(*names: str) -> list[dict[str, Any]]:
    out = []
    for n in names:
        sheet, page, what = TABLE.source(n)
        out.append({"sheet": sheet, "page": page, "what": what})
    return out


class _V:
    """Rail voltages (V) from the set-point model: typical, and the rated_bound extremes."""

    def __init__(self, rails: dict[str, dict[str, Any]]):
        self.r = rails

    def typ(self, rail: str) -> float:
        return self.r[rail]["cases"]["typ"]["nom"]

    def hi(self, rail: str) -> float:
        return self.r[rail]["cases"]["rated_bound"]["max"]

    def lo(self, rail: str) -> float:
        return self.r[rail]["cases"]["rated_bound"]["min"]


def _res_other_net(nl: NL.Netlist, ref: str, rail_net: str) -> str:
    return next(n for p, n in nl.byref[ref].items() if n != rail_net)


def direct_loads(nl: NL.Netlist, rails: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Every load that draws from a rail, one row each: `{id, ref, rail, what, typ_a, max_a, how, assumed, src, note}`."""
    v = _V(rails)
    rows: list[dict[str, Any]] = []

    def add(rid, ref, rail, what, typ, mx, how, src=(), assumed=False, note="", finding=None, floor=None):
        rows.append({"id": rid, "ref": ref, "rail": rail, "what": what, "typ_a": float(typ), "max_a": float(mx), "how": how,
                     "src": list(src), "assumed": assumed, "note": note, "finding": finding,
                     "floor_max_a": float(mx if floor is None else floor)})

    r_lo, r_hi = (1.0 - PAS.R0402_TOL), (1.0 + PAS.R0402_TOL)

    def divider(rail, top, bot):
        rt, rb = nl.r(top), nl.r(bot)
        add(f"div_{rail.lower()}", f"{top}/{bot}", rail, f"feedback divider {top} {rt:g} ohm + {bot} {rb:g} ohm",
            v.typ(rail) / (rt + rb), v.hi(rail) / ((rt + rb) * r_lo), "computed", note="V/(Rt+Rb) from the netlist values; the maximum at the highest rail voltage and -1 % resistors")

    def led(rid, led_ref, res_ref, rail, vtyp, vhi):
        r = nl.r(res_ref)
        add(rid, f"{led_ref}/{res_ref}", rail, f"indicator LED {led_ref} with {res_ref} {r:g} ohm",
            (vtyp - LED_VF_TYP_V) / r, (vhi - LED_VF_MIN_V) / (r * r_lo), "computed",
            src=_src("kt0603r_vf_min_v", "kt0603r_vf_max_v"), note="(V - VF)/R with VF 2.1 V typical (middle of the band) and 1.8 V (lowest) for the maximum")

    def pullup(ref, rail, why="held low"):
        r = nl.r(ref)
        add(f"pullup_{ref.lower()}", ref, rail, f"pull-up {ref} {r:g} ohm ({why})", 0.0, v.hi(rail) / (r * r_lo), "computed",
            note="idle high draws nothing; the maximum is the current with the pulled node held low")

    # ------------------------------------------------------------------------------------------ 12 V
    led("led_d3", "D3", "R25", "12V", v.typ("12V"), v.hi("12V"))
    # ------------------------------------------------------------------------------------------ 1V0
    f = fpga_report()
    stat_int = (ICCINTQ_A + ICCBRAMQ_A) * FPGA_LEAK_100C
    add("u30_vccint", "U30", "1V0", "XC7A100T VCCINT and VCCBRAM at 100 C junction",
        stat_int + f["Vccint"]["dynamic"] + f["Vccbram"]["dynamic"], stat_int + FPGA_TOGGLE * (f["Vccint"]["dynamic"] + f["Vccbram"]["dynamic"]),
        "datasheet+assumed", src=_src("ds181_iccintq_a", "ds181_iccbramq_a", "ds181_tj_i_max_c"), assumed=True,
        note=A_FPGA, floor=ICCINTQ_A + ICCBRAMQ_A + f["Vccint"]["dynamic"])
    divider("1V0", "R32", "R33")
    # ------------------------------------------------------------------------------------------ 3V8
    led("led_d1", "D1", "R24", "3V8", v.typ("3V8"), v.hi("3V8"))
    divider("3V8", "R34", "R35")
    for ref, net_rail in (("U50", "3V8"), ("U51", "3V8")):
        add(f"{ref.lower()}_vdd", ref, "3V8", f"{ref} TPS3808 supervisor VDD", SUP_IDD_TYP_A, SUP_IDD_MAX_A, "datasheet",
            src=_src("tps3808_idd_typ_a", "tps3808_idd_max_a"))
    pullup("R104", "3V8", "U23 PG held low")
    pullup("R308", "3V8", "U23 EN driven low")
    # ------------------------------------------------------------------------------------------ 5V6
    led("led_d7", "D7", "R27", "5V6", v.typ("5V6"), v.hi("5V6"))
    divider("5V6", "R36", "R37")
    # ------------------------------------------------------------------------------------------ 10V
    add("u7_iq", "U7", "10V", "TLV172 op-amp supply", TLV_IQ_TYP_A, TLV_IQ_MAX_A, "datasheet", src=_src("tlv172_iq_typ_a", "tlv172_iq_max_a"))
    divider("10V", "R306", "R307")
    # ------------------------------------------------------------------------------------------ 5V
    add("u29_vpos", "U29", "5V", "ADL5802 VPOS pins 6, 13, 24 (includes the IF-output bias through R51 to R54)", ADL_IQ_TYP_A, ADL_IQ_MAX_A, "datasheet",
        src=_src("adl5802_iq_typ_a", "adl5802_iq_max_a"),
        note="Table 1 quiescent current of the VPOS pins; the IF outputs are biased from the same 5 V through the pull-ups R51 to R54, which the sheet does not list apart, so they are counted inside this figure")
    r49 = nl.r("R49")
    add("u29_vset", "R49", "5V", f"R49 {r49:g} ohm feeding VSET (pin 12)", 0.0, v.hi("5V") / r49 / r_lo, "bound",
        note="the sheet gives no VSET pin current; the bound is the current if the pin sat at ground (V/R49), typical 0")
    pa_typ, pa_max, pa_floor = _pa_current()
    add("u14_vcc", "U14", "5V", "QPA9501 VCC1-3 at the required 24.4 dBm", pa_typ, pa_max, "datasheet+assumed",
        src=_src("qpa9501_icc22_typ_a", "qpa9501_icc22_max_a", "tqp5525_icc21_typ_a", "tqp5525_icc24_typ_a", "tqp5525_icc24_max_a"),
        assumed=True, note=A_PA, finding="P12", floor=pa_floor)
    add("u14_en", "U14", "3V3D", "QPA9501 PA_EN pin from the FPGA", 0.0, QPA_EN_A, "datasheet", src=_src("qpa9501_en_a"), note="PA_EN high draws at most 100 uA")
    add("u1_vp", "U1", "5V", "ADF4158 VP charge-pump supply", 0.0, ADF_ICP_A, "bound", src=_src("adf4158_icp_a"),
        note="no VP current is specified; the pump delivers at most ICP (5 mA) and about 0 when locked")
    divider("5V", "R43", "R44")
    # ------------------------------------------------------------------------------------------ 1V8
    aux_stat = ICCAUXQ_A * FPGA_LEAK_100C
    add("u30_vccaux", "U30", "1V8", "XC7A100T VCCAUX and VCCADC at 100 C junction",
        aux_stat + f["Vccaux"]["dynamic"] + f["Vccadc"]["total"], aux_stat + FPGA_TOGGLE * f["Vccaux"]["dynamic"] + f["Vccadc"]["total"],
        "datasheet+assumed", src=_src("ds181_iccauxq_a", "ds181_tj_i_max_c"), assumed=True, note=A_FPGA + "; VCCADC from the report (20 mA, static)",
        floor=ICCAUXQ_A + f["Vccaux"]["dynamic"] + f["Vccadc"]["total"])
    add("u51_sense", "U51", "1V8", "U51 SENSE pin", 0.0, 0.0, "datasheet", note="the SENSE input draws nanoamperes (not summed)")
    divider("1V8", "R45", "R46")
    # ------------------------------------------------------------------------------------------ 3V3A
    add("u1_avdd", "U1", "3V3A", "ADF4158 AVDD, DVDD, SDVDD", ADF_IDD_TYP_A, ADF_IDD_MAX_A, "datasheet", src=_src("adf4158_idd_typ_a", "adf4158_idd_max_a"))
    add("u45_is", "U45", "3V3A", "LT6232 quad op-amp, 4 amplifiers", LT_AMPLIFIERS * LT_IS_TYP_A, LT_AMPLIFIERS * LT_IS_MAX_A, "datasheet",
        src=_src("lt6232_is_typ_a", "lt6232_is_max_a"), note="all four amplifiers draw their supply current whether used or not")
    divider("3V3A", "R47", "R48")
    # ------------------------------------------------------------------------------------------ 3V3D
    vcco_dyn = f["Vcco33"]["dynamic"]
    io_f = 12 * IO_PIN_C_F * v.typ("3V3D") * IO_BUS_HZ
    add("u30_vcco", "U30", "3V3D", "XC7A100T VCCO of the 3.3 V banks", ICCOQ_A * FPGA_LEAK_100C + vcco_dyn,
        ICCOQ_A * FPGA_LEAK_100C + io_f, "datasheet+assumed", src=_src("ds181_iccoq_a", "ds181_tj_i_max_c"), assumed=True,
        note=A_FPGA + "; " + A_IO + "; the maximum adds 12 output pins (8 FIFO data and 4 control) toggling at 30 MHz",
        floor=ICCOQ_A + vcco_dyn)
    ovdd_typ = LTC_IOVDD_1V8_A * v.typ("3V3D") / LTC_OVDD_PLOT_V
    ovdd_max = LTC_OUTPUT_PINS * IO_PIN_C_F * v.hi("3V3D") * ADC_FS_HZ
    add("u8_ovdd", "U8", "3V3D", "LTC2292 OVDD pins 32, 49 (24 output pins at 40 Msps)", ovdd_typ, ovdd_max, "datasheet+computed",
        src=_src("ltc2292_iovdd_1v8_a"), note=f"typical is the plot value at 40 Msps and OVDD 1.8 V scaled by 3.3/1.8; the maximum is 24 pins x CV f with every pin toggling every cycle; {A_IO}")
    pl_typ = PL_IDD_A * 40e6 / PL_FREF_HZ
    add("u6_vdd", "U6", "3V3D", "PL133-37 clock buffer at 40 MHz", pl_typ, pl_typ + 3 * PL_CTEST_F * v.hi("3V3D") * 40e6, "datasheet+computed",
        src=_src("pl133_idd_a"), note="the no-load figure scaled from 25 to 40 MHz; the maximum adds 3 outputs of 15 pF at 3.3 V and 40 MHz; the sheet gives no maximum")
    add("y2_icc", "Y2", "3V3D", "TG2520SMN 40 MHz oscillator", TG_ICC_MAX_A, TG_ICC_MAX_A, "datasheet", src=_src("tg2520_icc_max_a"),
        note="the sheet gives a maximum only; typical is taken equal")
    add("u32_icc", "U32", "3V3D", "93LC46B EEPROM", E93_STBY_A, E93_WRITE_A, "datasheet", src=_src("e93lc46b_iccs_a", "e93lc46b_icc_write_a"),
        note="standby between USB enumerations; the maximum is a write cycle")
    add("u33_core", "U33", "3V3D", "FT2232H core through its internal 1.8 V regulator (VREGIN pin 50)", FT_ICC1_A, FT_IREG_A, "datasheet",
        src=_src("ft2232h_icc1_a", "ft2232h_ireg_a"), note="the core current comes through the regulator from the 3.3 V pin one for one; the maximum is the regulator's rated current")
    add("u33_phy", "U33", "3V3D", "FT2232H PHY VPHY and VPLL (pins 4, 9)", FT_ICCPHY_TYP_A, FT_ICCPHY_MAX_A, "datasheet",
        src=_src("ft2232h_iccphy_typ_a", "ft2232h_iccphy_max_a"), note="through FB12 and FB14")
    add("u33_vccio", "U33", "3V3D", "FT2232H VCCIO pins (8 FIFO pins toggling at 30 MHz)", 8 * IO_PIN_C_F * v.typ("3V3D") * IO_BUS_HZ,
        12 * IO_PIN_C_F * v.hi("3V3D") * IO_BUS_HZ, "computed", assumed=True, note=A_IO + "; the sheet lists no VCCIO current", floor=0.0)
    add("u40_icc", "U40", "3V3D", "W25Q128JV flash", W25_STBY_TYP_A, W25_READ_MAX_A, "datasheet", src=_src("w25q128_icc1_typ_a", "w25q128_icc3_104_max_a"),
        note="standby after configuration; the maximum is a 104 MHz quad read")
    for ref in ("R14", "R112", "R117", "R118", "R72", "R73"):
        pullup(ref, "3V3D")
    led("led_d2", "D2", "R111", "3V3D", v.typ("3V3D"), v.hi("3V3D"))
    led("led_d5", "D5", "R301", "3V3D", v.typ("3V3D"), v.hi("3V3D"))
    led("led_d6", "D6", "R109", "3V3D", v.typ("3V3D"), v.hi("3V3D"))
    add("con1_sd", "CON1", "3V3D", "SD card in socket CON1", 0.0, SD_MAX_A, "bound", assumed=True, note=A_SD, finding="P13", floor=0.0)
    add("j2_ext", "J2", "3V3D", "header J2 pins 13 and 15 (3V3D out)", 0.0, J2_ALLOWANCE_A, "bound", assumed=True, note=A_J2, finding="P13", floor=0.0)
    add("r110_strap", "R110", "3V3D", "R110 0 ohm tying FPGA M0 to 3V3D", 0.0, 0.0, "computed", note="a pin tie, no resistive path to ground")
    # ------------------------------------------------------------------------------------------ 3V0
    for ref in ("U9", "U13"):
        add(f"{ref.lower()}_icc", ref, "3V0", f"TRF37A73 {ref} VCC (through the choke)", TRF_ICC_TYP_A, TRF_ICC_MAX_A, "datasheet",
            src=_src("trf37a73_icc_typ_a", "trf37a73_icc_max_a"), note="sheet figure at 3.3 V; the board rail is 3.0 V")
    add("u10_icc", "U10", "3V0", "HMC431LP4 VCO", HMC_ICC_TYP_A, HMC_ICC_HI_A, "datasheet", src=_src("hmc431_icc_3v0_typ_a", "hmc431_icc_3v25_a"),
        note="the maximum is the 3.25 V row of the typical-current table; the sheet gives no maximum")
    for ref in ("U11", "U16"):
        add(f"{ref.lower()}_icc", ref, "3V0", f"SKY65404-31 {ref}: drain and V_ENABLE current", SKY_ID_TYP_A + SKY_IEN_TYP_A, SKY_ID_MAX_A + SKY_IEN_MAX_A,
            "datasheet", src=_src("sky65404_id_typ_a", "sky65404_id_max_a", "sky65404_ien_typ_a", "sky65404_ien_max_a"))
    # ------------------------------------------------------------------------------------------ ADC 3V0
    add("u8_vdd", "U8", "ADC_3V0", "LTC2292 VDD pins 7, 10, 18, 63 (both ADCs at 40 Msps)", LTC_IVDD_TYP_A, LTC_IVDD_MAX_A, "datasheet", src=_src("ltc2292_ivdd_typ_a", "ltc2292_ivdd_max_a"))
    r91, r92 = nl.r("R91"), nl.r("R92")
    add("r91_mode", "R91/R92", "ADC_3V0", f"MODE divider R91 {r91:g} ohm + R92 {r92:g} ohm", v.typ("ADC_3V0") / (r91 + r92),
        v.hi("ADC_3V0") / ((r91 + r92) * r_lo), "computed", note="a standing divider that sets MODE to 2/3 VDD")
    return rows


def _pa_current() -> tuple[float, float, float]:
    """`(typ, max, floor)` A of the QPA9501 at 24.4 dBm: the 22 dBm sheet value scaled by the TQP5525 ratio (assumption A-PA)."""
    def tqp_at(dbm: float, t21: float, t24: float, t275: float) -> float:
        pts = [(21.0, t21), (24.0, t24), (27.5, t275)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= dbm <= x1:
                return y0 + (y1 - y0) * (dbm - x0) / (x1 - x0)
        raise ValueError(dbm)
    typ = QPA_ICC22_TYP_A * tqp_at(24.4, TQP_21_TYP_A, TQP_24_TYP_A, TQP_275_TYP_A) / tqp_at(22.0, TQP_21_TYP_A, TQP_24_TYP_A, TQP_275_TYP_A)
    mx = QPA_ICC22_MAX_A * tqp_at(24.4, TQP_21_MAX_A, TQP_24_MAX_A, TQP_275_MAX_A) / tqp_at(22.0, TQP_21_MAX_A, TQP_24_MAX_A, TQP_275_MAX_A)
    return typ, mx, QPA_ICC22_MAX_A


# the regulators: output rail, input rail, family
REGULATORS = (
    {"ref": "U21", "out": "10V", "in": "12V", "family": "tps7a49"},
    {"ref": "U22", "out": "5V", "in": "5V6", "family": "ld39200"},
    {"ref": "U23", "out": "1V8", "in": "3V8", "family": "ld39200"},
    {"ref": "U24", "out": "3V3A", "in": "3V8", "family": "ld39200"},
    {"ref": "U25", "out": "3V3D", "in": "3V8", "family": "ld39200"},
    {"ref": "U20", "out": "3V0", "in": "3V8", "family": "lp5907"},
    {"ref": "U39", "out": "ADC_3V0", "in": "3V8", "family": "lp5907"},
    {"ref": "U17", "out": "1V0", "in": "12V", "family": "lmr51420"},
    {"ref": "U18", "out": "3V8", "in": "12V", "family": "lmr51420"},
    {"ref": "U19", "out": "5V6", "in": "12V", "family": "lmr51420"},
)
RAIL_LIMITS = {   # rated output current of the regulator that makes the rail: (A, sheet, page, name)
    "1V0": (LMR_IOUT_A, LMR, 4), "3V8": (LMR_IOUT_A, LMR, 4), "5V6": (LMR_IOUT_A, LMR, 4),
    "5V": (LD_IOUT_A, LD, 1), "1V8": (LD_IOUT_A, LD, 1), "3V3A": (LD_IOUT_A, LD, 1), "3V3D": (LD_IOUT_A, LD, 1),
    "3V0": (LP_IOUT_A, LP, 5), "ADC_3V0": (LP_IOUT_A, LP, 5), "10V": (TPS_IOUT_A, TPS, 5),
}
RAIL_ORDER = ("10V", "5V", "1V8", "3V3A", "3V3D", "3V0", "ADC_3V0", "3V8", "5V6", "1V0")   # leaves first


def _ldo_iq(family: str) -> tuple[float, float, list[dict[str, Any]], str]:
    if family == "ld39200":
        return LD_IQ_TYP_A, LD_IQ_MAX_A, _src("ld39200_iq_typ_a", "ld39200_iq_max_a"), "IQ at 2 A, the largest row, bounds every load"
    if family == "lp5907":
        return LP_IQ_TYP_A, LP_IQ_MAX_A, _src("lp5907_iq_typ_a", "lp5907_iq_max_a"), "IQ at 250 mA is defined as input current minus load current"
    return TPS_IGND_TYP_A, TPS_IGND_100MA_A, _src("tps7a49_ignd_typ_a", "tps7a49_ignd_100ma_a"), "ground current: typical at 0 mA, the 100 mA typical figure as the maximum (no maximum at load is given)"


def evaluate(nl: NL.Netlist, rails: dict[str, dict[str, Any]], *, vin_min_v: float, vin_nom_v: float, vin_max_v: float,
             goal_a: float, report_a: float) -> dict[str, Any]:
    """Sums per rail from the leaves to the 12 V input. All currents in A."""
    v = _V(rails)
    rows = direct_loads(nl, rails)
    by_rail: dict[str, list[dict[str, Any]]] = {r: [] for r in v.r}
    for r in rows:
        by_rail[r["rail"]].append(r)
    reg_inputs: list[dict[str, Any]] = []
    totals: dict[str, dict[str, Any]] = {}
    reg_by_out = {g["out"]: g for g in REGULATORS}

    def rail_sum(rail: str) -> dict[str, float]:
        direct = by_rail[rail]
        child = [ri for ri in reg_inputs if ri["rail_in"] == rail]
        typ = sum(r["typ_a"] for r in direct) + sum(ri["typ_a"] for ri in child)
        mx = sum(r["max_a"] for r in direct) + sum(ri["max_a"] for ri in child)
        fl = sum(r["floor_max_a"] for r in direct) + sum(ri["floor_max_a"] for ri in child)
        return {"typ_a": typ, "max_a": mx, "floor_max_a": fl,
                "direct_typ_a": sum(r["typ_a"] for r in direct), "direct_max_a": sum(r["max_a"] for r in direct),
                "child_typ_a": sum(ri["typ_a"] for ri in child), "child_max_a": sum(ri["max_a"] for ri in child)}

    for rail in RAIL_ORDER:
        s = rail_sum(rail)
        reg = reg_by_out[rail]
        fam = reg["family"]
        if fam == "lmr51420":
            curve_v, curve = (5.0, EFF_5V) if rail == "5V6" else (3.3, EFF_33V)
            p_typ, l_typ = buck_input_power(v.typ(rail), s["typ_a"], curve_v, curve, derate=0.0)
            p_max, l_max = buck_input_power(v.hi(rail), s["max_a"], curve_v, curve, derate=EFF_READ_UNCERTAINTY)
            p_fl, _ = buck_input_power(v.hi(rail), s["floor_max_a"], curve_v, curve, derate=EFF_READ_UNCERTAINTY)
            note = (f"input power = output power + the loss of the {curve_v:g} V curve at the same load current "
                    f"(Fig. {'7-2' if curve_v == 5.0 else '7-3'}, 12 V, FPWM, 1.1 MHz); maximum with the efficiency {EFF_READ_UNCERTAINTY * 100:.0f} points lower")
            if rail == "1V0":
                note += "; no 1 V curve exists: the 3.3 V curve's loss at the same current is taken (assumed); " + A_U17
            if rail == "3V8":
                note += "; no 3.8 V curve exists: the 3.3 V curve is the nearest"
            ri = {"id": f"in_{reg['ref'].lower()}", "ref": reg["ref"], "rail_in": "12V", "rail_out": rail, "family": fam,
                  "typ_a": p_typ / vin_nom_v, "max_a": p_max / vin_min_v, "floor_max_a": p_fl / vin_min_v,
                  "loss_typ_w": l_typ, "loss_max_w": l_max, "out_typ_a": s["typ_a"], "out_max_a": s["max_a"],
                  "src": _src("lmr51420_eff33_3" if curve_v == 3.3 else "lmr51420_eff5_3"), "note": note, "assumed": rail == "1V0"}
        else:
            iq_t, iq_m, src, why = _ldo_iq(fam)
            ri = {"id": f"in_{reg['ref'].lower()}", "ref": reg["ref"], "rail_in": reg["in"], "rail_out": rail, "family": fam,
                  "typ_a": s["typ_a"] + iq_t, "max_a": s["max_a"] + iq_m, "floor_max_a": s["floor_max_a"] + iq_m,
                  "iq_typ_a": iq_t, "iq_max_a": iq_m, "out_typ_a": s["typ_a"], "out_max_a": s["max_a"], "src": src, "note": why, "assumed": False}
        reg_inputs.append(ri)
        lim, sheet, page = RAIL_LIMITS[rail]
        totals[rail] = {**s, "limit_a": lim, "limit_sheet": sheet, "limit_page": page,
                        "margin_a": lim - s["max_a"], "margin_rel_pct": 100.0 * (lim - s["max_a"]) / lim}

    s12 = rail_sum("12V")
    totals["12V"] = {**s12, "limit_a": goal_a, "limit_sheet": "REQ-06", "limit_page": None,
                     "margin_a": goal_a - s12["max_a"], "margin_rel_pct": 100.0 * (goal_a - s12["max_a"]) / goal_a,
                     "report_a": report_a, "vin_typ_v": vin_nom_v, "vin_min_v": vin_min_v, "vin_max_v": vin_max_v,
                     "max_without_assumptions_a": s12["floor_max_a"]}
    assumptions = [A_PA, A_J2, A_SD, A_FPGA, A_IO, A_U17]
    return {"rows": rows, "reg_inputs": reg_inputs, "rails": totals, "assumptions": assumptions}


def unaccounted(nl: NL.Netlist, rows: list[dict[str, Any]]) -> list[str]:
    """Consumers the supply-pin walk finds on a rail that no load row names (a model gap)."""
    from . import supply_pins
    from .common import RAIL_NETS
    named = {r["ref"] for r in rows} | {x for r in rows for x in r["ref"].split("/")}
    missing = []
    for rail, net in RAIL_NETS.items():
        for ref in supply_pins.walk_rail_consumers(nl, rail, net):
            if ref not in named and ref not in {g["ref"] for g in REGULATORS}:
                missing.append(f"{rail}:{ref}")
    return missing
