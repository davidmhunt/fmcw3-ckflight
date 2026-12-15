"""PWR-10: the dissipation of every part on the rails, published for `thermal`.

Built from the load currents of `models/loads.py` and the rail voltages of the set-point model, so one owner holds each
number. Typical = typical currents at the nominal rail voltages; maximum = maximum currents at the highest rail voltage
(rated_bound) and, for a linear regulator, the lowest output voltage. An IC's dissipation is its supply power with no
credit for RF power leaving the part, except the power amplifier's typical figure (24.4 dBm out). Junction and local
temperatures are `thermal`'s (brd-02), not here.
"""
from __future__ import annotations

from typing import Any

from analysis._shared import netlist as NL
from analysis._shared.parts import passives as PAS
from . import loads as LD

RF_OUT_TYP_W = 10 ** (24.4 / 10.0) / 1000.0     # 24.4 dBm required at the SMA, taken at the PA output (assumption A-PA)

# which load rows flow through which series part
BEAD_LOADS = {
    "FB1": ("u6_vdd", "y2_icc"), "FB2": ("u1_vp",), "FB3": ("u10_icc",), "FB4": ("u14_vcc",), "FB5": ("u9_icc",),
    "FB6": ("u11_icc",), "FB7": ("u13_icc",), "FB8": ("u16_icc",), "FB12": ("u33_phy",), "FB13": ("u29_vpos",), "FB14": ("u33_phy",),
}
CHOKE_LOADS = {"L1": ("u9_icc", LD.L13_DCR_OHM, LD.L13_IRATED_A, "dk-lqw15an9n9j80d", 6),
               "L2": ("u11_icc", LD.L24_DCR_OHM, LD.L24_IRATED_A, "dk-mlg1005s0n6bt000", 2),
               "L3": ("u13_icc", LD.L13_DCR_OHM, LD.L13_IRATED_A, "dk-lqw15an9n9j80d", 6),
               "L4": ("u16_icc", LD.L24_DCR_OHM, LD.L24_IRATED_A, "dk-mlg1005s0n6bt000", 2)}
LED_BRANCHES = {"D1": ("led_d1", "R24"), "D2": ("led_d2", "R111"), "D3": ("led_d3", "R25"), "D5": ("led_d5", "R301"),
                "D6": ("led_d6", "R109"), "D7": ("led_d7", "R27")}
BUCK_L = {"U17": "L5", "U18": "L6", "U19": "L7"}


def _part(ref, kind, rail, typ_w, max_w, basis, *, assumed=False, note="", finding=None, rating_w=None, src=()):
    return {"ref": ref, "kind": kind, "rail": rail, "typ_w": float(typ_w), "max_w": float(max_w), "basis": basis,
            "assumed": assumed, "note": note, "finding": finding, "src": list(src)}


def evaluate(nl: NL.Netlist, rails: dict[str, dict[str, Any]], loadres: dict[str, Any]) -> list[dict[str, Any]]:
    """One record per dissipating part: `{ref, kind, rail, typ_w, max_w, basis, ...}` (W)."""
    vt = lambda r: rails[r]["cases"]["typ"]["nom"]            # noqa: E731
    vhi = lambda r: rails[r]["cases"]["rated_bound"]["max"]   # noqa: E731
    vlo = lambda r: rails[r]["cases"]["rated_bound"]["min"]   # noqa: E731
    row = {r["id"]: r for r in loadres["rows"]}
    reg = {ri["ref"]: ri for ri in loadres["reg_inputs"]}
    out: list[dict[str, Any]] = []
    i12_typ, i12_max = loadres["rails"]["12V"]["typ_a"], loadres["rails"]["12V"]["max_a"]

    # ---- input bead
    out.append(_part("FB11", "bead", "12V", i12_typ ** 2 * PAS.FB11_DCR_MAX_OHM, i12_max ** 2 * PAS.FB11_DCR_MAX_OHM,
                     "I^2 R, 20 mohm max (no typical on the sheet), the 12 V input current", src=[{"sheet": PAS.FB11_SHEET, "page": 1}]))
    # ---- bucks: module loss from the efficiency curve, split into the board inductor (I^2 R at DCR max) and the converter
    for ref, lref in BUCK_L.items():
        ri = reg[ref]
        l_typ = ri["out_typ_a"] ** 2 * LD.L57_DCR_OHM
        l_max = ri["out_max_a"] ** 2 * LD.L57_DCR_OHM
        out.append(_part(ref, "buck", ri["rail_out"], max(ri["loss_typ_w"] - l_typ, 0.0), max(ri["loss_max_w"] - l_max, 0.0),
                         "efficiency-curve loss (Fig. 7-2 or 7-3) less the board inductor's I^2 R",
                         assumed=ri["assumed"], note=ri["note"], src=ri["src"]))
        out.append(_part(lref, "inductor", ri["rail_out"], l_typ, l_max, "I^2 R at 178 mohm max (no typical DCR on the sheet), output current",
                         src=[{"sheet": LD.APS, "page": 6}]))
    # ---- linear regulators: (Vin - Vout) Iout + Vin Iq
    for ref in ("U20", "U21", "U22", "U23", "U24", "U25", "U39"):
        ri = reg[ref]
        vin_t, vin_h = (vt(ri["rail_in"]), vhi(ri["rail_in"]))
        vo_t, vo_l = vt(ri["rail_out"]), vlo(ri["rail_out"])
        iq_t = ri.get("iq_typ_a", 0.0)
        iq_m = ri.get("iq_max_a", 0.0)
        out.append(_part(ref, "ldo", ri["rail_out"], (vin_t - vo_t) * ri["out_typ_a"] + vin_t * iq_t,
                         (vin_h - vo_l) * ri["out_max_a"] + vin_h * iq_m, "(Vin - Vout) Iout + Vin Iq; maximum at the highest input and lowest output",
                         src=ri["src"]))
    # ---- series beads and chokes: I^2 R
    for fb, ids in BEAD_LOADS.items():
        i_t = sum(row[i]["typ_a"] for i in ids)
        i_m = sum(row[i]["max_a"] for i in ids)
        if fb in ("FB12", "FB14"):
            i_t, i_m = row["u33_phy"]["typ_a"], row["u33_phy"]["max_a"]   # the sheet gives one Iccphy for both pins: each bead is taken to carry it all
        missing = fb == "FB4"
        out.append(_part(fb, "bead", row[ids[0]]["rail"], i_t ** 2 * PAS.BLM18PG_DCR_INIT_MAX_OHM, i_m ** 2 * PAS.BLM18PG_DCR_POST_MAX_OHM,
                         "I^2 R: 90 mohm initial max typical, 180 mohm after-test max for the maximum (BLM18PG181SN1D)" + ("; FB4's MPN is BLM18KG221SN1D and its sheet is not on file, so the BLM18PG181 figures stand in" if missing else ""),
                         assumed=missing, finding="T3" if missing else None, src=[{"sheet": PAS.BLM18PG_SHEET, "page": 1}]))
    for lref, (rid, dcr, irated, sheet, page) in CHOKE_LOADS.items():
        out.append(_part(lref, "choke", "3V0", row[rid]["typ_a"] ** 2 * dcr, row[rid]["max_a"] ** 2 * dcr, "I^2 R at DCR max (no typical on the sheet)",
                         src=[{"sheet": sheet, "page": page}]))
    # ---- LEDs and their resistors
    for d, (rid, rref) in LED_BRANCHES.items():
        r = row[rid]
        rv = nl.r(rref)
        rail = r["rail"]
        out.append(_part(d, "led", rail, r["typ_a"] * LD.LED_VF_TYP_V, r["max_a"] * LD.LED_VF_MAX_V, "I VF with VF 2.1 V typical and 2.4 V maximum",
                         src=[{"sheet": LD.KENTO, "page": 3}]))
        out.append(_part(rref, "resistor", rail, r["typ_a"] ** 2 * rv, r["max_a"] ** 2 * rv * (1 + PAS.R0402_TOL), "I^2 R of the LED series resistor"))
    # ---- resistors that bias or pull
    r49 = nl.r("R49")
    out.append(_part("R49", "resistor", "5V", 0.0, row["u29_vset"]["max_a"] ** 2 * r49, "I^2 R at the bound current of the VSET feed"))
    for ref in ("R14", "R112", "R117", "R118", "R72", "R73", "R104", "R308"):
        r = row[f"pullup_{ref.lower()}"]
        out.append(_part(ref, "resistor", r["rail"], 0.0, r["max_a"] ** 2 * nl.r(ref), "I^2 R with the pulled node held low"))
    out.append(_part("R91", "resistor", "ADC_3V0", row["r91_mode"]["typ_a"] ** 2 * nl.r("R91"), row["r91_mode"]["max_a"] ** 2 * nl.r("R91"), "I^2 R of the MODE divider"))
    out.append(_part("R302", "resistor", "5V", 0.0, 0.0, "not computed: the QPA9501 sheet gives no per-stage current, so the VCC1 share carried by the 27 ohm R302 is unknown",
                     assumed=True, finding="T3"))
    # ---- ICs: supply power of every pin group, no RF credit
    def ic(ref, kind, rail_note, parts, *, rf_credit_w=0.0, assumed=False, finding=None, note=""):
        typ = sum(vt(rl) * row[i]["typ_a"] for rl, i in parts) - rf_credit_w
        mx = sum(vhi(rl) * row[i]["max_a"] for rl, i in parts)
        out.append(_part(ref, kind, rail_note, typ, mx, "sum of rail voltage x current over the part's supply pins" + (f", less {rf_credit_w:.2f} W of RF power out" if rf_credit_w else "; no RF credit"),
                         assumed=assumed, finding=finding, note=note))
    ic("U14", "pa", "5V", [("5V", "u14_vcc"), ("3V3D", "u14_en")], rf_credit_w=RF_OUT_TYP_W, assumed=True, finding="P12", note=LD.A_PA)
    ic("U30", "fpga", "1V0/1V8/3V3D", [("1V0", "u30_vccint"), ("1V8", "u30_vccaux"), ("3V3D", "u30_vcco")], assumed=True, note=LD.A_FPGA)
    ic("U29", "mixer", "5V", [("5V", "u29_vpos")])
    ic("U33", "usb", "3V3D", [("3V3D", "u33_core"), ("3V3D", "u33_phy"), ("3V3D", "u33_vccio")])
    ic("U8", "adc", "ADC_3V0/3V3D", [("ADC_3V0", "u8_vdd"), ("3V3D", "u8_ovdd")])
    ic("U1", "pll", "3V3A/5V", [("3V3A", "u1_avdd"), ("5V", "u1_vp")])
    ic("U45", "opamp", "3V3A", [("3V3A", "u45_is")])
    ic("U7", "opamp", "10V", [("10V", "u7_iq")])
    ic("U6", "clock", "3V3D", [("3V3D", "u6_vdd")])
    ic("Y2", "clock", "3V3D", [("3V3D", "y2_icc")])
    ic("U32", "memory", "3V3D", [("3V3D", "u32_icc")])
    ic("U40", "memory", "3V3D", [("3V3D", "u40_icc")])
    ic("U9", "rf", "3V0", [("3V0", "u9_icc")])
    ic("U13", "rf", "3V0", [("3V0", "u13_icc")])
    ic("U10", "rf", "3V0", [("3V0", "u10_icc")])
    ic("U11", "rf", "3V0", [("3V0", "u11_icc")])
    ic("U16", "rf", "3V0", [("3V0", "u16_icc")])
    for ref, rail in (("U50", "3V8"), ("U51", "3V8")):
        ic(ref, "supervisor", rail, [("3V8", f"{ref.lower()}_vdd")])
    return out


def group_extremes(parts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per kind: the part with the largest maximum, and the sums."""
    out: dict[str, dict[str, Any]] = {}
    for p in parts:
        g = out.setdefault(p["kind"], {"largest": p, "sum_typ_w": 0.0, "sum_max_w": 0.0, "n": 0})
        if p["max_w"] > g["largest"]["max_w"]:
            g["largest"] = p
        g["sum_typ_w"] += p["typ_w"]
        g["sum_max_w"] += p["max_w"]
        g["n"] += 1
    return out
