"""Pure physics model for the three LMR51420 synchronous buck regulators (1V0, 3V8, 5V6)."""
from __future__ import annotations

from typing import Any

from analysis._shared import netlist as NL
from analysis._shared.parts import lmr51420 as LMR
from .common import ALL_CASES, HEADLINE_CASE, divider_vout_corners, find_divider

BUCK_DEFS = (
    {"rail": "1V0", "ref": "U17", "inductor": "L5", "fb_net": "Net-(U17-FB)", "vout_net": "/1V0", "i_max_a": 1.35},
    {"rail": "3V8", "ref": "U18", "inductor": "L6", "fb_net": "Net-(U18-FB)", "vout_net": "/3V8", "i_max_a": 1.15},
    {"rail": "5V6", "ref": "U19", "inductor": "L7", "fb_net": "Net-(U19-FB)", "vout_net": "/power/5V6", "i_max_a": 1.00},
)


def buck_ripple_pp_v(nl: NL.Netlist, buck: dict[str, Any], vin_max_v: float, vout_nom_v: float) -> float:
    """Analytical CCM buck output peak-to-peak ripple from live netlist L and output capacitors."""
    l_min = NL.henries(nl.value(buck["inductor"])) * 0.80  # -20% inductor tolerance
    fsw_min = LMR.FSW_MIN_HZ
    duty = vout_nom_v / vin_max_v
    di_l = vout_nom_v * (1.0 - duty) / (fsw_min * l_min)
    c_nom = sum(NL.farads(nl.value(r)) for r, _ in nl.nets[buck["vout_net"]] if r.startswith("C"))
    c_eff = max(c_nom * 0.45, 1e-6)  # conservative DC-bias/tolerance derating
    esr_eff = 0.005
    return di_l / (8.0 * fsw_min * c_eff) + di_l * esr_eff


def evaluate(
    nl: NL.Netlist,
    *,
    vin_max_v: float,
    amb_min_c: float,
    amb_max_c: float,
    thermal_tbl: dict[str, Any],
    thermal_is_ph: bool,
) -> dict[str, dict[str, Any]]:
    """Evaluate all three LMR51420 buck rails across the 4 standard corner cases."""
    out: dict[str, dict[str, Any]] = {}
    for b in BUCK_DEFS:
        rt_ref, rb_ref = find_divider(nl, b["fb_net"], b["vout_net"])
        rt_nom, rb_nom = nl.r(rt_ref), nl.r(rb_ref)
        cases_out = {
            cname: divider_vout_corners(
                vref_lo=LMR.VFB_MIN_V,
                vref_typ=LMR.VFB_TYP_V,
                vref_hi=LMR.VFB_MAX_V,
                rt_nom=rt_nom,
                rb_nom=rb_nom,
                rt_ref=rt_ref,
                rb_ref=rb_ref,
                ifb_lo=-LMR.IFB_LKG_MAX_A,
                ifb_typ=LMR.IFB_LKG_TYP_A,
                ifb_hi=+LMR.IFB_LKG_MAX_A,
                case=cname,
                thermal_tbl=thermal_tbl,
                amb_min_c=amb_min_c,
                amb_max_c=amb_max_c,
            )
            for cname in ALL_CASES
        }
        rip = buck_ripple_pp_v(nl, b, vin_max_v, cases_out["typ"]["nom"])
        clamped_hw = cases_out[HEADLINE_CASE]["clamped_parts"]
        val_note = "LMR51420 Vfb +-1.5% (-40..150 C), IFB +-50 nA, divider +-1% +-100 ppm/C"
        if clamped_hw:
            val_note += f"; {', '.join(clamped_hw)} clamped at 155 C rating (thermal finding T1)"
        out[b["rail"]] = {
            "rail": b["rail"],
            "net": b["vout_net"],
            "source": b["ref"],
            "mpn": nl.comps[b["ref"]]["mpn"],
            "topology": "buck",
            "upstream": "12V",
            "inductor": b["inductor"],
            "divider": {"r_top": rt_ref, "r_top_ohm": rt_nom, "r_bot": rb_ref, "r_bot_ohm": rb_nom},
            "uses_thermal_handover": True,
            "placeholder": thermal_is_ph,
            "ripple_pp_v": round(rip, 6),
            "cases": cases_out,
            "validity_range": val_note,
        }
    return out
