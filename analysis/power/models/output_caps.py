"""Capacitance and ESR on a regulator output, as the regulator's loop sees it (PWR-04, PWR-06; PWR-05 builds on it).

`rail_capacitance(nl, net, v_bias)` sums every fitted ceramic capacitor directly on a rail net (not behind a bead or a
choke: above a few kHz the bead isolates the capacitors behind it from the loop, and the loop of the bucks crosses over
at 10 to 40 kHz where the beads are still low impedance, so leaving those capacitors out is the side that gives less
capacitance; it is stated in the validity of every row) and derates each part for DC bias, tolerance and temperature:

  C_typ = C_nom (1 - loss(V))
  C_min = C_nom (1 - tol) (1 - k_nc loss(V)) (1 - dC_T)        (k_nc = 1 for the part whose own curve is on file)
  C_max = C_nom (1 + tol) (1 - loss(V))

loss(V) is the DC-bias curve of the Samsung CL21A106KAYNNN (the only bias curve on file, read from its sheet). A part
with no curve on file takes that curve at the same fraction of its own rated voltage (named assumption A-CBIAS), and its
minimum takes 1.5 times that loss (at most 90 %). dC_T is the CL21A106 temperature curve at the 70 C board ambient (the
local temperature is brd-02's). C0G parts keep their value. The ESR of each part is the CL21A106 ESR curve at 100 kHz
(also used for the parts with no curve, A-CESR); the parallel ESR is that over the number of parts of 1 uF or more.

PWR-05 (brd-01 step 6) adds the stability window of each regulator and the ESR against it from the same table.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402

TABLE = AK.Constants()
c = TABLE.const
SAM = "samsung-cl21a106kaynnne-sheet"

# DC bias curve of CL21A106KAYNNN (sheet p1, "DC Bias Characteristics", LCR meter 1 kHz 1 Vrms), read from the plot:
# (V, change of capacitance in %). Read at 440 dpi, the curve centre, +-1 % of reading.
BIAS_CURVE = c("cl21a106_dc_bias_curve", (
    (0.0, 0.0), (0.5, -0.7), (1.0, -3.0), (1.5, -7.7), (2.0, -12.9), (2.5, -19.6), (3.0, -26.7), (3.5, -33.6),
    (4.0, -39.8), (4.5, -45.6), (5.0, -50.6), (5.5, -54.8), (6.0, -58.9), (7.0, -65.4), (8.0, -70.5), (9.0, -74.8),
    (10.0, -77.6), (12.0, -81.4), (14.0, -84.7), (16.0, -87.5), (18.0, -89.6), (20.0, -90.6), (22.0, -91.5),
    (24.0, -92.3), (25.0, -92.7)), SAM, 1, "DC Bias Characteristics curve (1 kHz, 1 Vrms), digitised", source_kind="curve")
TCC_70C = c("cl21a106_tcc_70c", -0.103, SAM, 1, "Temperature Characteristics of Capacitance curve at 70 C: -10.3 %, digitised", source_kind="curve")
ESR_100K_OHM = c("cl21a106_esr_100khz_ohm", 0.0066, SAM, 1, "Frequency Characteristics: ESR at 100 kHz about 6.6 mohm, digitised", source_kind="curve")
NC_MIN_FACTOR = 1.5          # A-CBIAS: the minimum of a part with no curve takes 1.5 times the scaled loss
NC_MAX_LOSS = 0.90

# Rated voltage, tolerance and dielectric of each capacitor MPN on the bucks' and LDOs' outputs (each sheet p1, the
# "Description" line). Values the netlist gives are taken from the netlist.
CAP_PARTS: dict[str, dict[str, Any]] = {
    "CL21A106KAYNNNE": {"v": c("cl21a106_v", 25.0, "dk-cl21a106kaynnne", 1, "Description: CAP, 10uF, 25V, +-10%, X5R, 0805", symbol="25V"),
                        "tol": 0.10, "x5r": True, "curve": True},
    "CL32A107MPVNNNE": {"v": c("cl32a107_v", 10.0, "dk-cl32a107mpvnnne", 1, "Description: CAP, 100uF, 10V, +-20%, X5R, 1210", symbol="10V"),
                        "tol": 0.20, "x5r": True, "curve": False},
    "CL31A476MPHNNNE": {"v": c("cl31a476_v", 10.0, "dk-cl31a476mphnnne", 1, "Description: CAP, 47uF, 10V, +-20%, X5R, 1206", symbol="10V"),
                        "tol": 0.20, "x5r": True, "curve": False},
    "CL10A475KO8NNNC": {"v": c("cl10a475_v", 16.0, "dk-cl10a475ko8nnnc", 1, "Description: CAP, 4.7uF, 16V, +-10%, X5R, 0603", symbol="16"),
                        "tol": 0.10, "x5r": True, "curve": False},
    "CL05A474KP5NNNC": {"v": c("cl05a474_v", 10.0, "dk-cl05a474kp5nnnc", 1, "Description: CAP, 470nF, 10V, +-10%, X5R, 0402", symbol="10V"),
                        "tol": 0.10, "x5r": True, "curve": False},
    "CL05B104KO5NNNC": {"v": c("cl05b104_v", 16.0, "dk-cl05b104ko5nnnc", 1, "Description: CAP, 100nF, 16V, +-10%, X7R, 0402", symbol="16"),
                        "tol": 0.10, "x5r": True, "curve": False},
    "CL10A105KB8NNNC": {"v": c("cl10a105_v", 50.0, "dk-cl10a105kb8nnnc", 1, "Description: CAP, 1uF, 50V, +-10%, X5R, 0603", symbol="50V"),
                        "tol": 0.10, "x5r": True, "curve": False},
    "CL05B103KB5NNNC": {"v": 50.0, "tol": 0.10, "x5r": True, "curve": False},
    "CL05C100JB5NNNC": {"v": 50.0, "tol": 0.05, "x5r": False, "curve": False},
    "0402CG101J500NT": {"v": 50.0, "tol": 0.05, "x5r": False, "curve": False},
}


def bias_loss(v: float) -> float:
    """Fractional capacitance loss of the CL21A106KAYNNN at DC bias v (linear between the read points)."""
    pts = BIAS_CURVE
    if v <= pts[0][0]:
        return 0.0
    for (v0, p0), (v1, p1) in zip(pts, pts[1:]):
        if v <= v1:
            return -(p0 + (p1 - p0) * (v - v0) / (v1 - v0)) / 100.0
    return -pts[-1][1] / 100.0


def part_capacitance(mpn: str, c_nom: float, v_bias: float) -> dict[str, float]:
    """min / typ / max capacitance of one part at DC bias v_bias (rules of the module docstring)."""
    p = CAP_PARTS.get(mpn)
    if p is None:
        raise KeyError(f"capacitor {mpn} has no rated voltage and tolerance in output_caps.CAP_PARTS")
    if not p["x5r"]:
        return {"min": c_nom * (1 - p["tol"]), "typ": c_nom, "max": c_nom * (1 + p["tol"])}
    loss = bias_loss(v_bias * CAP_PARTS["CL21A106KAYNNNE"]["v"] / p["v"])
    loss_min = loss if p["curve"] else min(NC_MAX_LOSS, NC_MIN_FACTOR * loss)
    return {
        "min": c_nom * (1 - p["tol"]) * (1 - loss_min) * (1 + TCC_70C),
        "typ": c_nom * (1 - loss),
        "max": c_nom * (1 + p["tol"]) * (1 - loss),
    }


def rail_capacitance(nl: NL.Netlist, net: str, v_bias: float) -> dict[str, Any]:
    """Sum of the derated capacitance of the fitted capacitors directly on `net`, and their parallel ESR."""
    tot = {"min": 0.0, "typ": 0.0, "max": 0.0}
    parts = []
    n_bulk = 0
    for ref, _pin in nl.nets[net]:
        if not ref.startswith("C") or nl.value(ref).upper() == "DNP":
            continue
        other = {n for p, n in nl.byref[ref].items() if n != net}
        if other != {"GND"}:
            continue          # a feed-forward or bypass capacitor (OUT to ADJ), not to ground
        cn = NL.farads(nl.value(ref))
        cc = part_capacitance(nl.comps[ref]["mpn"], cn, v_bias)
        for k in tot:
            tot[k] += cc[k]
        n_bulk += cn >= 1e-6
        parts.append({"ref": ref, "nominal_uf": round(cn * 1e6, 4), **{f"{k}_uf": round(v * 1e6, 4) for k, v in cc.items()}})
    esr = ESR_100K_OHM / max(n_bulk, 1)
    return {"net": net, "v_bias": v_bias, **{f"{k}_f": v for k, v in tot.items()}, "esr_ohm": esr, "n_bulk": n_bulk,
            "parts": sorted(parts, key=lambda p: p["ref"])}
