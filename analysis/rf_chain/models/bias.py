"""RFC-02 and RFC-06: the PA's drive, pin 9, supply, enable and detector; the mixer's VSET and IF pull-ups; the resistor power (`brd-04` step 5).

Inputs are read, not recomputed: the rail at each pin from `power.yaml`, the local temperature from `thermal.yaml`, the PA drive from
`models/cascade.py`, the netlist values of the resistors (`analysis/_shared/netlist.py`).

Named assumptions (each on its flagged row, never silent):
  A-STAGE1  the QPA9501 sheet gives the total current only (Icq 250 to 450 mA, Icc 450 to 650 mA), not the first-stage current in R302.
            The first stage of a three-stage PA module is taken as 10 mA (low), 25 mA (typical) and 40 mA (high): a placeholder.
  A-IF      the mixer's IF open-collector current per leg is the 45 mA minimum the ADL5802 sheet asks of its pull-up chokes (p26, applications);
            the sheet gives no supply-current figure for resistor pull-ups.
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
XADC_IN = C.Ds(1.0, XIL, 57, "XADC ADC Input Ranges, unipolar operation 0 to 1 V")
LVCMOS_VOL, LVCMOS_VOH_DROP = C.Ds(0.4, XIL, 9, "LVCMOS33 VOL max 0.4 V"), C.Ds(0.4, XIL, 9, "LVCMOS33 VOH min VCCO - 0.4 V")
IF_VS = C.Ds(4.75, ADL, 4, "Table 1 Supply Voltage 4.75 V min (the open-collector outputs must sit at the supply, p26 chokes)")
IF_LEG_A = C.Ds(0.045, ADL, 26, "applications, IF output chokes: at least 45 mA per leg (A-IF)")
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
    out["vcc1"]["worst"] = rail["min_v"] - STAGE1_MA["high"] * 1e-3 * r["R302"]
    # ---- enable
    u30 = [x for x in IN.rail_at_pin("U30") if x["rail"] == "3V3D"]
    out["enable"] = {"vcco_min_v": min((x["min_v"] for x in u30), default=None), "vcco_typ_v": u30[0]["typ_v"] if u30 else None}
    # ---- detector
    out["detector"] = {"typ_v": DET_22.value, "xadc_limit_v": XADC_IN.value, "no_rf_v": DET_NO_RF, "load_ohm": r["R304"], "series_ohm": r["R18"],
                       "pa_power_dbm": a["quantities"]["pa_out"]["nominal_vented_5p8"], "pa_power_max_dbm": a["quantities"]["pa_out"]["corner_max"]["value"]}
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
