"""SEQ-05: USB plugged in with 12 V off (`brd-03` step 6): VBUS through R82 and R83 to U33 BCBUS7, and any other path into 3V3D, against the FT2232H sheet.

Paths are derived from the netlist (`paths()`): every net that VBUS (J1 A4, A9, B4, B9) reaches through series two-terminal parts, the parts on those nets, and the supply pin of U33 that each other
U33 pin group sits on. The board has exactly one connection from VBUS to a chip pin: R82 (4.7 kohm) to U33 pin 59 (BCBUS7, the PWRSAV# input of the FT2232H self-powered configuration, ftdi-ft2232h-datasheet p10 Table 3.3
and p52 Figure 6.3) with R83 (10 kohm) to GND. The data pair J1 A6/B6, A7/B7 reaches U33 DP and DM through R81 and R80 (0 ohm). The CC pins J1 A5, B5 go to R3 and R8 only. No regulator, no ESD part and no
other chip is on VBUS. The FT2232H is powered from 3V3D alone (VCCIO, VREGIN, and VPHY and VPLL through ferrite beads FB12 and FB14); VCORE comes from its own regulator VREGOUT (p10 Table 3.2).

With 12 V off, 3V3D is at 0 V (U25 off). Three questions:
  1. the voltage at BCBUS7 (an open-circuit divider, `voc`) against the pin rating: 5.8 V, but only stated for pins "powered from VCCIO" (p47 Table 5.1); the sheet gives nothing for VCCIO at 0 V;
  2. whether the pin pushes current into VCCIO and so into 3V3D: the sheet shows no clamp to VCCIO ("+5 V tolerant cells", p48) and gives no injection rating, so the current is bounded with an ASSUMED clamp diode (A-CLAMP, the
     same 0.45 to 0.65 V at 10 mA, 1 to 10 ohm as `models/removal.py` assumes for ADJ pins), and the level 3V3D could reach through it with only the known load (the LD39200's few uA, A-SINK);
  3. USBDP and USBDM against their own 3.63 V maximum (p47), with VPHY at 0 V.
The USB VBUS range is the USB 2.0 specification's 4.75 to 5.25 V at the receptacle (section 7.2.1), a named standard value, not on file and not a board measurement; the data line high level is the same standard's
3.6 V (section 7.1.1, VOH max / VTERM max), also not on file. REQ-06 names no limit for this evaluation; the limits are the sheet's.
"""
from __future__ import annotations

import math
from typing import Any

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P
from analysis.sequencing.models import removal as RM

VBUS_MIN_V, VBUS_TYP_V, VBUS_MAX_V = 4.75, 5.0, 5.25            # USB 2.0 section 7.2.1 (named standard value; typical is the nominal 5 V)
USB_DATA_HIGH_MAX_V = 3.6                                          # USB 2.0 section 7.1.1: data line high level, 3.6 V maximum (named standard value)
VT = RM.VT
A_CLAMP = ("A-CLAMP: the FT2232H sheet shows no clamp from a bidirectional pin to VCCIO and no injection-current rating (p47 Table 5.1, p48 Table 5.3: the cells are 5 V tolerant); a diode from the pin to VCCIO "
           "(0.45 to 0.65 V at 10 mA, series 1 to 10 ohm, mid 0.55 V and 5 ohm) bounds the current. Every number that rests on it is a bound from an assumed part, not a sheet value")
A_SINK = ("A-SINK: the only load on 3V3D that a sheet states with 12 V off is the LD39200's few uA with EN low (st-ld39200-datasheet p9 6.5, 3 uA taken as `a few`); the leakage of the unpowered FPGA and the other "
          "parts on 3V3D is not on file")
A_FT_DRAW = ("the FT2232H's own draw is not modelled below its minimum supplies (VCCIO 2.97 V, VPHY 3.0 V, p47 and p49): from there its regulator and core would draw milliamperes (Icc1r 5 mA in reset, p47), "
             "more than the injected current, and pull 3V3D down; the level here is the upper bound without it")
SINK_A = P.LD_SINK_OFF_UA * 1e-6
DIODE = {"lo": RM.CLAMP["lo"], "mid": (0.55, 5.0), "hi": RM.CLAMP["hi"]}      # (forward drop at 10 mA, series ohm) of the assumed clamp
CORNERS = {
    "typ": dict(vbus=VBUS_TYP_V, rs=0, diode="mid", note="VBUS 5.0 V, R82 and R83 nominal, the assumed clamp at its mid drop (0.55 V at 10 mA, 5 ohm)"),
    "hi": dict(vbus=VBUS_MAX_V, rs=+1, diode="lo", note="VBUS 5.25 V (USB 2.0), R82 -1 % and R83 +1 % (the highest divider voltage), the assumed clamp at its lowest drop (0.45 V at 10 mA, 1 ohm)"),
    "lo": dict(vbus=VBUS_MIN_V, rs=-1, diode="hi", note="VBUS 4.75 V (USB 2.0), R82 +1 % and R83 -1 % (the lowest divider voltage), the assumed clamp at its highest drop (0.65 V at 10 mA, 10 ohm)"),
}


# ----------------------------------------------------------------------------------------------------------------------- netlist
def vbus_nets() -> list[str]:
    """Every net VBUS reaches: from J1's VBUS pins through two-terminal parts (resistors, ferrites, diodes, inductors); the stopping parts are chips, connectors and capacitors."""
    nl = IN._nl()
    start = {nl.byref["J1"][p] for p in ("A4", "A9", "B4", "B9")}
    seen: set[str] = set()
    front = list(start)
    while front:
        net = front.pop()
        if net in seen or net == "GND":
            continue
        seen.add(net)
        for ref, _ in nl.nets[net]:
            if ref[0] in "RLD" or ref.startswith("FB"):
                front += [o for o in nl.byref[ref].values() if o not in seen]
    return sorted(seen)


def paths() -> dict[str, Any]:
    """What VBUS connects to, from the netlist: the nets, the part pins on each, the chips reached, and the supply rail of every U33 pin group."""
    nl = IN._nl()
    nets = vbus_nets()
    pins = {n: sorted((r, p) for r, p in nl.nets[n]) for n in nets}
    chips = sorted({r for n in nets for r, _ in nl.nets[n] if r[0] == "U"})
    series = sorted({r for n in nets for r, _ in nl.nets[n] if r[0] in "RLD" or r.startswith("FB")})
    other = {r: {p: net for p, net in nl.byref[r].items()} for r in series}
    u33 = nl.byref["U33"]
    group = {"VCCIO": ("20", "31", "42", "56"), "VREGIN": ("50",), "VPHY": ("4",), "VPLL": ("9",), "VCORE": ("12", "37", "64"), "VREGOUT": ("49",)}
    feeds = {}
    for g, ps in group.items():
        net = u33[ps[0]]
        feeds[g] = {"pins": list(ps), "net": net, "same_net": all(u33[p] == net for p in ps),
                    "from": sorted({r for r, _ in nl.nets[net] if r.startswith("FB") or r[0] == "U" and r != "U33"})}
    return {"nets": nets, "pins": {n: [f"{r}.{p}" for r, p in v] for n, v in pins.items()}, "chips": chips, "series": series, "series_nets": other,
            "u33_supply": feeds, "u33_vbus_pins": sorted(p for p, n in u33.items() if n == "Net-(U33-BCBUS7)"),
            "esd_parts": sorted(r for r in nl.comps if r[0] == "D" and any(n in nets for n in nl.byref[r].values())),
            "regulators": sorted(r for r in IN.REGS if any(n in nets for n in nl.byref[r].values())),
            "cc": {p: nl.byref["J1"][p] for p in ("A5", "B5")}, "data": {"DP": [nl.byref["J1"]["A6"], nl.byref["U33"]["8"]], "DM": [nl.byref["J1"]["A7"], nl.byref["U33"]["7"]]},
            "r": {r: nl.r(r) for r in ("R82", "R83", "R80", "R81", "R3", "R8")}, "tol": {r: IN.res_tol(r) for r in ("R82", "R83")},
            "rail_3v3d": IN.rail_nets()["3V3D"]}


# ----------------------------------------------------------------------------------------------------------------------- arithmetic
def divider(vbus: float, rs: int) -> dict:
    """Open-circuit voltage and Thevenin resistance at BCBUS7. rs = +1: R82 low and R83 high (the highest voltage), -1 the opposite, 0 nominal."""
    p = paths()
    r82, r83 = p["r"]["R82"], p["r"]["R83"]
    r82 *= 1 - rs * p["tol"]["R82"]
    r83 *= 1 + rs * p["tol"]["R83"]
    return {"voc": vbus * r83 / (r82 + r83), "rth": r82 * r83 / (r82 + r83), "r82": r82, "r83": r83, "i_div": vbus / (r82 + r83)}


def v_diode(i: float, vf10: float, rs: float) -> float:
    """Forward voltage of the assumed clamp at current i (A): a junction that carries 10 mA at `vf10`, plus the series resistance."""
    return VT * math.log(i / RM._is(vf10) + 1.0) + i * rs


def solve_i(voc: float, rth: float, vf10: float, rs: float, v_node: float) -> float:
    """Current (A) into a node held at `v_node` through the divider (voc behind rth) and the assumed clamp: voc = i rth + vd(i) + v_node."""
    f = lambda i: i * rth + v_diode(i, vf10, rs) + v_node - voc      # noqa: E731
    if f(0.0) >= 0:
        return 0.0
    lo, hi = 0.0, voc / rth
    for _ in range(200):
        m = 0.5 * (lo + hi)
        lo, hi = (m, hi) if f(m) < 0 else (lo, m)
    return 0.5 * (lo + hi)


def node_level(voc: float, rth: float, vf10: float, rs: float, i_load: float) -> float:
    """Level of a node that only a constant load current `i_load` (A) pulls down, fed through the divider and the assumed clamp: voc - i rth - vd(i) at i = i_load."""
    return voc - i_load * rth - v_diode(i_load, vf10, rs)


def analyse() -> dict[str, Any]:
    p = paths()
    out: dict[str, Any] = {"paths": p, "corners": {}, "assumptions": {"clamp": A_CLAMP, "sink": A_SINK, "ft_draw": A_FT_DRAW}}
    lim_5v8, lim_3v3d = P.FT_CBUS_ABS_MAX_V, P.FP_VCCO2AUX_V
    for name, c in CORNERS.items():
        d = divider(c["vbus"], c["rs"])
        vf, rs = DIODE[c["diode"]]
        i_max = solve_i(d["voc"], d["rth"], vf, rs, 0.0)
        i_be = solve_i(d["voc"], d["rth"], vf, rs, lim_3v3d)             # the load current on 3V3D at which it settles at the DS181 limit: more load than this keeps it below
        out["corners"][name] = {**d, "note": c["note"], "vbus": c["vbus"], "vf10": vf, "rs_clamp": rs, "i_inject_max_a": i_max, "v3v3d_sink_v": node_level(d["voc"], d["rth"], vf, rs, SINK_A),
                                "i_break_even_a": i_be, "v_pin_clamped": v_diode(i_max, vf, rs), "p_clamp_w": i_max * v_diode(i_max, vf, rs), "i_vbus_a": (c["vbus"] - v_diode(i_max, vf, rs)) / d["r82"]}
    hi, typ = out["corners"]["hi"], out["corners"]["typ"]
    out["summary"] = {"voc_typ": typ["voc"], "voc_worst": hi["voc"], "limit_pin_v": lim_5v8, "i_typ_a": typ["i_inject_max_a"], "i_worst_a": hi["i_inject_max_a"], "i_worst_corner": "hi",
                      "v3v3d_typ": typ["v3v3d_sink_v"], "v3v3d_worst": hi["v3v3d_sink_v"], "v3v3d_limit": lim_3v3d, "i_be_typ": typ["i_break_even_a"], "i_be_worst": hi["i_break_even_a"],
                      "i_divider_worst_a": hi["i_div"], "dm_dp_worst_v": USB_DATA_HIGH_MAX_V, "dm_dp_limit_v": P.FT_DM_ABS_MAX_V, "dm_dp_typ_v": 0.0,
                      "n_chips": len(p["chips"]), "ft_icc1r_a": P.FT_ICC1R_MA * 1e-3}
    return out
