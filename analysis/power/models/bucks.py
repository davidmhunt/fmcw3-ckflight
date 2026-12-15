"""Pure physics model for the three LMR51420 synchronous buck regulators (1V0, 3V8, 5V6).

`evaluate` is the set point (PWR-01). `operating_points` is PWR-03: on-time against the minimum on-time, the
frequency at which the converter folds back, the inductor ripple current, and the inductor peak current against its
saturation current, over the board input of 11.4 to 12.6 V, the feedback set point corners, the switching frequency
band and the inductor tolerance. Page numbers are 1-indexed PDF pages of `datasheets/files/`; `TABLE` registers every
datasheet constant added here so the test can compare it with the page text.
"""
from __future__ import annotations

import itertools
import math
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL
from analysis._shared.parts import lmr51420 as LMR
from .common import ALL_CASES, HEADLINE_CASE, divider_vout_corners, find_divider

TABLE = AK.Constants()
c = TABLE.const
LMRS = "ti-lmr51420-datasheet"
APS = "coilank-aps-series-datasheet"

TON_MIN_NS = c("lmr51420_ton_min_ns", 70.0, LMRS, 5, "Sec. 7.5 EC tON(min) minimum ON pulse width, typ at VIN 12 V, IOUT 2 A (no min or max given)", symbol="tON(min)")
TOFF_MIN_NS = c("lmr51420_toff_min_ns", 150.0, LMRS, 5, "Sec. 7.5 EC tOFF(min) minimum OFF pulse width, typ at VIN 4.5 V", symbol="tOFF(min)")
TON_MIN_S = TON_MIN_NS * 1e-9
TOFF_MIN_S = TOFF_MIN_NS * 1e-9
IHS_PK_MIN_A = c("lmr51420_ihs_pk_min_a", 2.7, LMRS, 5, "Sec. 7.5 EC IHS_PK(OC) high-side peak current limit min", symbol="IHS_PK(OC)")
IHS_PK_TYP_A = c("lmr51420_ihs_pk_typ_a", 3.5, LMRS, 5, "Sec. 7.5 EC IHS_PK(OC) high-side peak current limit typ", symbol="IHS_PK(OC)")
IHS_PK_MAX_A = c("lmr51420_ihs_pk_max_a", 5.1, LMRS, 5, "Sec. 7.5 EC IHS_PK(OC) high-side peak current limit max", symbol="IHS_PK(OC)")
IOUT_RATED_A = c("lmr51420_iout_rated_a", 2.0, LMRS, 4, "Sec. 7.3 Rec Op output current Iout", symbol="Output current")
KIND_MIN = c("lmr51420_kind_min", 0.20, LMRS, 18, "Sec. 9.2.2.4 recommended KIND 20 % of the maximum output current (lower end)", source_kind="derived")
KIND_MAX = c("lmr51420_kind_max", 0.60, LMRS, 18, "Sec. 9.2.2.4 recommended KIND 60 % of the maximum output current (upper end)", source_kind="derived")
L_TOL = c("aps0650m330a_l_tol", 0.20, APS, 2, "Part number code M: inductance tolerance 20 %", symbol="Tolerance")
ISAT_A = c("aps0650m330a_isat_a", 3.53, APS, 6, "Isat typ: DC current that drops L by about 40 % (APS0650M330A)", symbol="lsat")
IRMS_A = c("aps0650m330a_irms_a", 2.32, APS, 6, "Irms typ: DC current for a 40 C rise (APS0650M330A)", symbol="Irms")
L_AT_ISAT_DROP = c("aps_l_drop_at_isat", 0.40, APS, 1, "Test conditions: Isat makes Lo drop approximately 40 %", source_kind="derived")
BUCK_INDUCTOR_MPN = "APS0650M330A"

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
) -> dict[str, dict[str, Any]]:
    """Evaluate all three LMR51420 buck rails across the 3 standard corner cases (Rule 5 Option A)."""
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
                amb_min_c=amb_min_c,
                amb_max_c=amb_max_c,
            )
            for cname in ALL_CASES
        }
        rip = buck_ripple_pp_v(nl, b, vin_max_v, cases_out["typ"]["nom"])
        val_note = "LMR51420 Vfb +-1.5% (-40..150 C), IFB +-50 nA, divider +-1% +-100 ppm/C over 0..155 C rated_bound (thermal/ verifies T_local <= rating)"
        out[b["rail"]] = {
            "rail": b["rail"],
            "net": b["vout_net"],
            "source": b["ref"],
            "mpn": nl.comps[b["ref"]]["mpn"],
            "topology": "buck",
            "upstream": "12V",
            "inductor": b["inductor"],
            "divider": {"r_top": rt_ref, "r_top_ohm": rt_nom, "r_bot": rb_ref, "r_bot_ohm": rb_nom},
            "placeholder": False,
            "ripple_pp_v": round(rip, 6),
            "cases": cases_out,
            "validity_range": val_note,
        }
    return out


# ------------------------------------------------------------------------------------------------ PWR-03
def corner_point(vin_v: float, vout_v: float, fsw_hz: float, l_h: float) -> dict[str, float]:
    """One corner of one buck, ideal duty (a conduction drop only lengthens the on-time, so this is the pessimistic side
    for the minimum on-time): demanded on-time, running frequency after fold-back, ripple current."""
    duty = vout_v / vin_v
    t_on = duty / fsw_hz                                    # Eq. 4 and 6 solved for the on-time
    f_run = fsw_hz if t_on >= TON_MIN_S else vout_v / (vin_v * TON_MIN_S)   # fold-back: on-time held at the minimum
    ripple = vout_v * (1.0 - duty) / (l_h * f_run)          # Eq. 10 at the running frequency
    t_off = (1.0 - duty) / f_run
    return {"duty": duty, "t_on_s": t_on, "f_run_hz": f_run, "ripple_a": ripple, "t_off_s": t_off,
            "vin_foldback_v": vout_v / (fsw_hz * TON_MIN_S)}


def operating_points(nl: NL.Netlist, rails: dict[str, dict[str, Any]], loadres: dict[str, Any],
                     *, vin_min_v: float, vin_max_v: float, vin_nom_v: float, case: str) -> dict[str, dict[str, Any]]:
    """PWR-03 for U17-U19: every combination of input voltage, set point, switching frequency and inductance."""
    out: dict[str, dict[str, Any]] = {}
    fsw = (LMR.FSW_MIN_HZ, LMR.FSW_TYP_HZ, LMR.FSW_MAX_HZ)
    for b in BUCK_DEFS:
        rail = b["rail"]
        mpn = nl.comps[b["inductor"]]["mpn"]
        if mpn != BUCK_INDUCTOR_MPN:
            raise RuntimeError(f"{b['inductor']} is {mpn}, not the {BUCK_INDUCTOR_MPN} whose sheet rows this model reads")
        l_nom = NL.henries(nl.value(b["inductor"]))
        cs = rails[rail]["cases"][case]
        v_lo, v_nom, v_hi = cs["min"], rails[rail]["cases"]["typ"]["nom"], cs["max"]
        l_set = (l_nom * (1 - L_TOL), l_nom, l_nom * (1 + L_TOL))
        ld = loadres["rails"][rail]
        i_typ, i_max, i_floor = ld["typ_a"], ld["max_a"], ld["floor_max_a"]

        typ = corner_point(vin_nom_v, v_nom, LMR.FSW_TYP_HZ, l_nom)
        combos = [(vin, vo, f, lh, corner_point(vin, vo, f, lh))
                  for vin, vo, f, lh in itertools.product((vin_min_v, vin_nom_v, vin_max_v), (v_lo, v_nom, v_hi), fsw, l_set)]
        t_on_min = min(combos, key=lambda x: x[4]["t_on_s"])
        vfb_min = min(combos, key=lambda x: x[4]["vin_foldback_v"])
        rip_max = max(combos, key=lambda x: x[4]["ripple_a"])
        rip_min = min(combos, key=lambda x: x[4]["ripple_a"])
        t_off_min = min(combos, key=lambda x: x[4]["t_off_s"])
        f_low = min(combos, key=lambda x: x[4]["f_run_hz"] if x[0] == vin_max_v and x[1] == v_lo and x[2] == LMR.FSW_MAX_HZ else 9e99)

        def desc(x: tuple) -> str:
            return f"{x[0]:.1f} V in, {x[1]:.3f} V out, {x[2] / 1e6:.2f} MHz, {x[3] * 1e6:.1f} uH"

        ripple_typ = typ["ripple_a"]
        ripple_hi = rip_max[4]["ripple_a"]
        ripple_lo = rip_min[4]["ripple_a"]
        peak_typ = i_typ + ripple_typ / 2.0
        peak_max = i_max + ripple_hi / 2.0
        peak_floor = i_floor + ripple_hi / 2.0
        irms_max = math.sqrt(i_max ** 2 + ripple_hi ** 2 / 12.0)
        vin_fb_typ = typ["vin_foldback_v"]
        out[rail] = {
            "rail": rail, "ref": b["ref"], "inductor": b["inductor"], "inductor_mpn": mpn, "l_nom_h": l_nom,
            "vin_min_v": vin_min_v, "vin_max_v": vin_max_v, "case": case,
            "vout_min_v": v_lo, "vout_nom_v": v_nom, "vout_max_v": v_hi,
            "i_out_typ_a": i_typ, "i_out_max_a": i_max, "i_out_floor_a": i_floor, "i_out_assumed": (i_max - i_floor) > 1e-6,
            "t_on_typ_s": typ["t_on_s"], "t_on_min_s": t_on_min[4]["t_on_s"], "t_on_corner": desc(t_on_min),
            "t_on_limit_s": TON_MIN_S,
            "vin_foldback_typ_v": vin_fb_typ, "vin_foldback_min_v": vfb_min[4]["vin_foldback_v"], "vin_foldback_corner": f"{vfb_min[1]:.3f} V out, {vfb_min[2] / 1e6:.2f} MHz",
            "f_fold_worst_hz": f_low[4]["f_run_hz"], "f_fold_worst_corner": desc(f_low), "fsw_max_hz": LMR.FSW_MAX_HZ, "fsw_typ_hz": LMR.FSW_TYP_HZ,
            "f_typ_at_vin_max_hz": corner_point(vin_max_v, v_nom, LMR.FSW_TYP_HZ, l_nom)["f_run_hz"],
            "folds_in_range": vfb_min[4]["vin_foldback_v"] < vin_max_v,
            "folds_typ": vin_fb_typ < vin_max_v,
            "t_off_min_s": t_off_min[4]["t_off_s"], "t_off_limit_s": TOFF_MIN_S, "t_off_corner": desc(t_off_min),
            "ripple_typ_a": ripple_typ, "ripple_max_a": ripple_hi, "ripple_min_a": ripple_lo,
            "ripple_max_corner": desc(rip_max), "ripple_min_corner": desc(rip_min),
            "kind_typ": ripple_typ / IOUT_RATED_A, "kind_max": ripple_hi / IOUT_RATED_A, "kind_min": ripple_lo / IOUT_RATED_A,
            "kind_window": (KIND_MIN, KIND_MAX),
            "peak_at_rated_a": IOUT_RATED_A + ripple_hi / 2.0,
            "peak_typ_a": peak_typ, "peak_max_a": peak_max, "peak_floor_a": peak_floor, "isat_a": ISAT_A,
            "peak_margin_a": ISAT_A - peak_max, "peak_margin_rel_pct": 100.0 * (ISAT_A - peak_max) / ISAT_A,
            "irms_max_a": irms_max, "irms_rating_a": IRMS_A,
            "ilim_min_a": IHS_PK_MIN_A, "ilim_typ_a": IHS_PK_TYP_A, "ilim_max_a": IHS_PK_MAX_A,
            "ilim_over_isat": IHS_PK_MAX_A / ISAT_A,
            "l_at_isat_pct_drop": L_AT_ISAT_DROP * 100.0,
        }
    return out
