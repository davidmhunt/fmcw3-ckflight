"""Shared pure helpers for power rail divider discovery and exhaustive corner search."""
from __future__ import annotations

import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import passives as PAS  # noqa: E402

ALL_CASES = ("typ", "ambient", "rated_bound")
HEADLINE_CASE = "rated_bound"

RAIL_NETS: dict[str, str] = {
    "12V": "/power/12V",
    "1V0": "/1V0",
    "3V8": "/3V8",
    "5V6": "/power/5V6",
    "10V": "/10V",
    "5V": "/5V",
    "1V8": "/1V8",
    "3V3A": "/3V3A",
    "3V3D": "/3V3D",
    "3V0": "/3V0",
    "ADC_3V0": "/fpga/adc/3V0",
}


def find_divider(nl: NL.Netlist, fb_net: str, vout_net: str) -> tuple[str, str]:
    """Discover `(R_top, R_bot)` from the live netlist given the FB/ADJ net and output rail net."""
    r_top = r_bot = None
    for ref, pin in nl.nets[fb_net]:
        if not ref.startswith("R"):
            continue
        other_nets = {nt for pn, nt in nl.byref[ref].items() if pn != pin}
        if vout_net in other_nets:
            r_top = ref
        elif "GND" in other_nets:
            r_bot = ref
    if not r_top or not r_bot:
        raise RuntimeError(f"could not locate feedback divider on {fb_net} -> {vout_net} (top={r_top}, bot={r_bot})")
    return r_top, r_bot


def res_temp_bounds(
    case: str,
    amb_min_c: float,
    amb_max_c: float,
) -> tuple[float, float]:
    """Return `(t_min_c, t_max_c)` for a divider resistor in `case` (Rule 5 Option A: no thermal.yaml)."""
    if case == "typ":
        return PAS.R0402_TREF_C, PAS.R0402_TREF_C
    if case == "ambient":
        return amb_min_c, amb_max_c
    if case == "rated_bound":
        return amb_min_c, PAS.R0402_T_MAX_C
    raise ValueError(f"unknown power voltage corner case {case!r}")


def res_scale_bounds(
    tol: float,
    tcr_ppm_c: float,
    t_min_c: float,
    t_max_c: float,
    t_ref_c: float = PAS.R0402_TREF_C,
) -> tuple[float, float]:
    """Worst multiplicative scaling `(lo, hi)` of a resistor with tolerance `tol` and `+-tcr_ppm_c`."""
    dt_max = max(abs(t_min_c - t_ref_c), abs(t_max_c - t_ref_c))
    tcr_frac = (tcr_ppm_c * 1e-6) * dt_max
    return (1.0 - tol) * (1.0 - tcr_frac), (1.0 + tol) * (1.0 + tcr_frac)


def divider_vout_corners(
    *,
    vref_lo: float,
    vref_typ: float,
    vref_hi: float,
    rt_nom: float,
    rb_nom: float,
    rt_ref: str,
    rb_ref: str,
    ifb_lo: float,
    ifb_typ: float,
    ifb_hi: float,
    case: str,
    amb_min_c: float,
    amb_max_c: float,
    r_tol: float = PAS.R0402_TOL,
    r_tcr_ppm_c: float = PAS.R0402_TCR_PPM_C,
) -> dict[str, Any]:
    """Exhaustive sign-combination search (`analysis_kit.worst_case`) for a divider-set regulator."""
    def model(vref: float, rt_s: float, rb_s: float, ifb: float) -> float:
        rt = rt_nom * rt_s
        rb = rb_nom * rb_s
        return vref * (1.0 + rt / rb) + ifb * rt

    v_typ = model(vref_typ, 1.0, 1.0, ifb_typ)
    if case == "typ":
        return {
            "nom": round(v_typ, 6),
            "min": round(v_typ, 6),
            "max": round(v_typ, 6),
            "t_max_c": {rt_ref: PAS.R0402_TREF_C, rb_ref: PAS.R0402_TREF_C},
        }

    t_min, t_max = res_temp_bounds(case, amb_min_c, amb_max_c)
    r_lo, r_hi = res_scale_bounds(r_tol, r_tcr_ppm_c, t_min, t_max)

    wc = AK.worst_case(
        model,
        {
            "vref": (vref_lo, vref_hi),
            "rt_s": (r_lo, r_hi),
            "rb_s": (r_lo, r_hi),
            "ifb": (ifb_lo, ifb_hi),
        },
    )
    return {
        "nom": round(v_typ, 6),
        "min": round(wc["min"], 6),
        "max": round(wc["max"], 6),
        "t_max_c": {rt_ref: t_max, rb_ref: t_max},
    }
