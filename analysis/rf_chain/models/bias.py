"""RFC-02 and RFC-06: the PA's drive, pin 9, supply, enable and detector; the mixer's VSET and IF pull-ups; the resistor power (`brd-04` step 5).

Inputs are read, not recomputed: the rail at each pin from `power.yaml`, the local temperature from `thermal.yaml`, the PA drive from
`models/cascade.py`, the netlist values of the resistors (`analysis/_shared/netlist.py`).

Named assumptions (each on its flagged row, never silent):
  A-STAGE1  the QPA9501 sheet gives the total current only (Icq 250 to 450 mA, Icc 450 to 650 mA), not the first-stage current in R302.
            The first stage of a three-stage PA module is taken as 10 mA (low), 25 mA (typical) and 40 mA (high): a placeholder.
  A-IF      the mixer's IF open-collector current per leg is taken as 45 mA: the ADL5802 sheet (p26) says the pull-up chokes' "current handling capability ...
            must be at least 45 mA", a DC current RATING of the choke, i.e. a ceiling on the leg current and not a published value. The sheet gives no per-leg
            output bias current: Table 1 has only the total quiescent current (220 typ, 300 mA max, p3), and Figure 55 (p18) the total IPOS against VSET (about
            0.25 A at 4.8 V), which cover the LO amplifier and bias as well and so cannot tighten the per-leg figure. 45 mA is an UPPER BOUND (review round 1 A8).
Resistor power: the 0402 thick-film part is rated 62.5 mW (1/16 W) at an ambient up to 70 C and derated beyond (dk-0402wgf270jtce p5, figure 1)
to zero at its 155 C operating limit: the figure is read as a straight line (`rated_mw`). It is applied at the part's LOCAL temperature
(`thermal.yaml`), in the typical vented case and in the hot corner, never at a nominal 70 C.
"""
from __future__ import annotations

from typing import Any

from analysis._shared import netlist as NL
from analysis.rf_chain import inputs as IN
from analysis.rf_chain.models import cascade as K
from analysis.rf_chain.models import common as C

QPA, ADL, XIL, RES = "qorvo-qpa9501-datasheet", "adi-adl5802-datasheet", "amd-ds181-artix7-datasheet", "dk-0402wgf270jtce"
VCC_MIN = C.Ds(3.15, QPA, 2, "Recommended Operating Conditions: VCC1, VCC2, VCC3 min +3.15 V")
VCC_MAX = C.Ds(5.5, QPA, 2, "Recommended Operating Conditions: VCC1, VCC2, VCC3 max +5.5 V")
RFIN_MAX = C.Ds(5.0, QPA, 2, "Absolute Maximum Ratings: RF Input Power, CW, 50 ohm, 25 C +5 dBm")
EN_VIH, EN_VIL = C.Ds(1.8, QPA, 2, "PA Enable Voltage, high state min +1.8 V"), C.Ds(0.45, QPA, 2, "PA Enable Voltage, low state max +0.45 V")
DET_NO_RF = (0.25, 0.35, 0.40)
DET_22 = C.Ds(0.68, QPA, 2, "Detector Voltage at Pout = +22 dBm typ 0.68 V (the only RF point the sheet gives; no minimum, no maximum)")
# source_kind: curve. QPA9501 PDF p5 'Vdet vs. Output Power' (PA_EN 3.0 V, 25 C, 5855 MHz trace, the highest of the three frequencies), page rendered at 300 dpi and read,
# +-0.02 V: Pout dBm -> Vdet V. The plot ends at 28 dBm; the sheet's table (p2) gives 0.68 V at 22 dBm, 0.03 V above the curve reading. No temperature or supply dependence is published.
DET_CURVE_DS = C.Ds(0.98, QPA, 5, "Vdet vs. Output Power, 5855 MHz trace at 28 dBm (the end of the plot), +-0.02 V", "curve")
DET_CURVE = ((0.0, 0.363), (4.0, 0.372), (8.0, 0.393), (12.0, 0.428), (16.0, 0.488), (20.0, 0.583), (22.0, 0.65), (24.0, 0.74), (26.0, 0.85), (28.0, 0.98))
DET_PMAX_DBM = 28.0                                                           # last point of the published curve
XADC_IN = C.Ds(1.0, XIL, 57, "XADC ADC Input Ranges, unipolar operation 0 to 1 V")
# DS181 gives the XADC auxiliary inputs no absolute maximum of their own; the I/O pin rating is looser: Table 1 (p2) VIN -0.4 V to VCCO + 0.55 V for a HR bank at 3.3 V (3.85 V);
# Table 65 (p57) 'Maximum External Channel Input Range' -0.1 V to VCCADC (1.8 V) is the tighter limit and the one the no-damage argument uses; above 1 V the reading clips.
# The curve ends at 28 dBm (0.98 V). At the 33 dBm P1dB (the PA's highest output estimate) the detector is EXTRAPOLATED beyond the curve at its last slope, about 0.06 V/dB (0.85 to 0.98 V over 26 to 28 dBm: 0.065 V/dB): 0.98 + 5 x 0.06 = about 1.3 V, below 1.8 V by about 0.5 V (an extrapolation, not a reading).
XADC_EXT = C.Ds(1.8, XIL, 57, "Table 65 Maximum External Channel Input Range: -0.1 V to VCCADC (1.8 V), the tighter limit")
DET_SLOPE_V_PER_DB = 0.06       # last slope of the curve (0.85 to 0.98 V over 26 to 28 dBm is 0.065 V/dB), used only for the labelled extrapolation
XADC_ABSMAX = C.Ds(3.85, XIL, 2, "Table 1 Absolute Maximum Ratings: I/O input voltage -0.4 V to VCCO + 0.55 V, VCCO 3.3 V (the XADC auxiliary pins are I/O pins)")
LVCMOS_VOL, LVCMOS_VOH_DROP = C.Ds(0.4, XIL, 9, "LVCMOS33 VOL max 0.4 V"), C.Ds(0.4, XIL, 9, "LVCMOS33 VOH min VCCO - 0.4 V")
IF_VS = C.Ds(4.75, ADL, 3, "Table 1 OUTPUT INTERFACE, DC Bias Voltage (externally generated) 4.75 min / VS typ / 5.25 max V (the open-collector outputs are biased from outside, p26 Figure 72)")
IF_LEG_A = C.Ds(0.045, ADL, 26, "applications, Figure 72 text: the pull-up chokes' current handling capability 'must be at least 45 mA', a choke rating and so a ceiling on the leg current, not a published bias current (A-IF, upper bound)")
STAGE1_MA = {"low": 10.0, "typ": 25.0, "high": 40.0}                          # A-STAGE1
R_RATED_MW, R_RATED_T, R_ZERO_T = 62.5, 70.0, 155.0


def rated_mw(t_c: float) -> float:
    """Power an 0402 1/16 W resistor may carry at the part's local temperature (straight-line derating, `RES` p5 figure 1, see module doc)."""
    if t_c <= R_RATED_T:
        return R_RATED_MW
    return max(0.0, R_RATED_MW * (R_ZERO_T - t_c) / (R_ZERO_T - R_RATED_T))


def _ohm(nl, ref: str) -> float:
    v = nl.value(ref)
    s = str(v).lower().replace("k", "e3").replace("m", "e6").replace("r", ".")
    return float(s)


def det_v(p_dbm: float) -> dict:
    """Detector voltage from the published curve (piecewise linear between the reading points). Beyond 28 dBm the value is the 28 dBm reading, a floor ("at least"), flagged: never extrapolated."""
    beyond = p_dbm > DET_PMAX_DBM
    p = min(max(p_dbm, DET_CURVE[0][0]), DET_PMAX_DBM)
    for (p0, v0), (p1, v1) in zip(DET_CURVE, DET_CURVE[1:]):
        if p0 <= p <= p1:
            return {"v": v0 + (v1 - v0) * (p - p0) / (p1 - p0), "p_dbm": p_dbm, "beyond_curve": beyond}
    raise ValueError(p_dbm)


R302_TOL = 0.01          # UNI-ROYAL 0402WGF270JTCE: 7th code F = +-1 % (datasheets/files/digikey/0402wgf270jtce.pdf p2, section 2.3; 270J = 27.0 ohm, J = x10^-1, section 2.4.3)


def analyse() -> dict[str, Any]:
    nl = NL.read()
    r = {ref: _ohm(nl, ref) for ref in ("R302", "R304", "R18", "R51", "R52", "R53", "R54", "R49")}
    out: dict[str, Any] = {"resistors_ohm": r}
    # ---- PA drive (RFC-02)
    a = K.analyse()
    q = a["quantities"]["pa_in"]
    out["drive"] = {"typ": q["nominal_vented_5p8"], "spread_max": q["spread_max"]["value"], "corner_max": q["corner_max"]["value"],
                    "corner_max_at": {k: q["corner_max"][k] for k in ("f_ghz", "phases_deg", "case")}, "limit_dbm": RFIN_MAX.value,
                    "min_note": q["corner_min"]["value"]}
    # ---- pin 9 (R1): what is on the net, from the netlist
    out["pin9"] = {"net": "Net-(C306-Pad2)", "members": sorted(f"{p[0]}.{p[1]}" for p in nl.nets["Net-(C306-Pad2)"]),
                   "fed_by_supply": any(p[0] in ("FB4", "R302") for p in nl.nets["Net-(C306-Pad2)"]),
                   "pin18_19_net": [n for n in (nl.byref["U14"]["18"], nl.byref["U14"]["19"])]}
    # ---- VCC1 behind R302 (R21) and the supply at the pins
    rail = IN.rail_at_pin("U14")[0]
    out["supply"] = {"typ_v": rail["typ_v"], "min_v": rail["min_v"], "max_v": rail["max_v"], "rail": rail["rail"], "group": rail["pin_group"]}
    out["vcc1"] = {k: {"i_ma": ma, "v": {"typ": rail["typ_v"], "min": rail["min_v"], "max": rail["max_v"]}[("typ" if k == "typ" else "min" if k == "high" else "max")]
                                - ma * 1e-3 * r["R302"]} for k, ma in STAGE1_MA.items()}
    out["vcc1"]["r302_tol"] = R302_TOL        # 0402WGF270JTCE: the 7th code F is +-1 %; the J after 270 is the x10^-1 multiplier (0402wgf270jtce.pdf p2, 2.3 and 2.4.3)
    out["vcc1"]["worst"] = rail["min_v"] - STAGE1_MA["high"] * 1e-3 * r["R302"] * (1 + R302_TOL)
    # ---- enable
    u30 = [x for x in IN.rail_at_pin("U30") if x["rail"] == "3V3D"]
    out["enable"] = {"vcco_min_v": min((x["min_v"] for x in u30), default=None), "vcco_typ_v": u30[0]["typ_v"] if u30 else None}
    # ---- detector
    p_typ, p_max = a["quantities"]["pa_out"]["nominal_vented_5p8"], a["quantities"]["pa_out"]["corner_max"]["value"]
    dt, dw = det_v(p_typ), det_v(p_max)
    out["detector"] = {"typ_v": dt["v"], "worst_v": dw["v"], "worst_beyond_curve": dw["beyond_curve"], "table_22dbm_v": DET_22.value, "curve_22dbm_v": det_v(22.0)["v"],
                       "xadc_limit_v": XADC_IN.value, "xadc_absmax_v": XADC_ABSMAX.value, "xadc_ext_v": XADC_EXT.value,
                       "p1db_dbm": K.PA_P1DB["typ"].value, "extrap_p1db_v": DET_CURVE[-1][1] + DET_SLOPE_V_PER_DB * (K.PA_P1DB["typ"].value - DET_PMAX_DBM), "curve_max_dbm": DET_PMAX_DBM, "curve_max_v": DET_CURVE[-1][1],
                       "no_rf_v": DET_NO_RF, "load_ohm": r["R304"], "series_ohm": r["R18"], "pa_power_dbm": p_typ, "pa_power_max_dbm": p_max}
    # ---- IF pull-ups and the resistor power (RFC-06)
    v5 = IN.rail_at_pin("U29")[0]
    out["if_pullup"] = {"vs_typ_v": v5["typ_v"], "vs_min_v": v5["min_v"], "i_a": IF_LEG_A.value, "ohm": r["R51"],
                        "v_pin_typ": v5["typ_v"] - IF_LEG_A.value * r["R51"], "v_pin_min": v5["min_v"] - IF_LEG_A.value * r["R51"],
                        "limit_v": IF_VS.value, "p_mw": IF_LEG_A.value ** 2 * r["R51"] * 1e3}
    power = {}
    for ref, i_a, ohm in [("R51", IF_LEG_A.value, r["R51"]), ("R52", IF_LEG_A.value, r["R52"]), ("R53", IF_LEG_A.value, r["R53"]), ("R54", IF_LEG_A.value, r["R54"])] + \
                         [("R302", STAGE1_MA[k] * 1e-3, r["R302"]) for k in ("typ",)]:
        t = C.temps(ref)
        power[ref] = {"p_mw": i_a ** 2 * ohm * 1e3, "i_ma": i_a * 1e3, "ohm": ohm,
                      "t_c": {c: t[C.CASES[c]] for c in C.CASES}, "rated_mw": {c: rated_mw(t[C.CASES[c]]) for c in C.CASES}}
    power["R302_high"] = {"p_mw": (STAGE1_MA["high"] * 1e-3) ** 2 * r["R302"] * 1e3, "i_ma": STAGE1_MA["high"], "ohm": r["R302"],
                          "t_c": power["R302"]["t_c"], "rated_mw": power["R302"]["rated_mw"]}
    out["power"] = power
    out["assumptions"] = {"A-STAGE1_ma": STAGE1_MA, "A-IF_a": IF_LEG_A.value}
    return out
