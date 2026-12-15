"""Pure physics model for the 12 V board input rail after FB11 (`MPZ2012S101AT000`)."""
from __future__ import annotations

from typing import Any

from analysis._shared import netlist as NL
from analysis._shared.parts import passives as PAS
from .common import RAIL_NETS


def evaluate(
    nl: NL.Netlist,
    *,
    vin_nom_v: float,
    vin_min_v: float,
    vin_max_v: float,
    i12_max_a: float,
) -> dict[str, Any]:
    """Evaluate `/power/12V` voltage corners including `FB11` worst-case DC drop."""
    fb11_drop_max = i12_max_a * PAS.FB11_DCR_MAX_OHM
    wc_case = {
        "nom": round(vin_nom_v, 6),
        "min": round(vin_min_v - fb11_drop_max, 6),
        "max": round(vin_max_v, 6),
        "clamped_parts": [],
    }
    return {
        "rail": "12V",
        "net": RAIL_NETS["12V"],
        "source": "FB11",
        "mpn": nl.comps["FB11"]["mpn"],
        "topology": "input_bead",
        "uses_thermal_handover": False,
        "placeholder": False,
        "ripple_pp_v": 0.0,
        "cases": {
            "typ": {"nom": round(vin_nom_v, 6), "min": round(vin_nom_v, 6), "max": round(vin_nom_v, 6), "clamped_parts": []},
            "ambient": dict(wc_case),
            "local_typ": dict(wc_case),
            "local_worst": dict(wc_case),
        },
        "fb11_drop_max_v": round(fb11_drop_max, 6),
        "validity_range": f"REQ-06 {vin_min_v:.1f}..{vin_max_v:.1f} V at J1; FB11 drop uses {i12_max_a:.3f} A max placeholder (P12)",
    }
