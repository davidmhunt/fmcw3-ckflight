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

PWR-05 (brd-01 step 6): `evaluate()` puts the derated capacitance and the ESR of each linear regulator output (U20-U25, U39)
against the stability window of its datasheet. A window has a capacitance range and an ESR range; the sides are judged on the
set of capacitors that is the worse case for that side:

  minimum capacitance   the capacitors on the regulator's own sheet (the pin capacitors: the ones the regulator is built with)
                        at the derated minimum; the load decoupling of other sheets is not counted on;
  maximum capacitance   every ground capacitor on the rail net (it is all connected to the output with no bead) at the derated
                        maximum (the LD39200 figure's axis is the nominal value, so its upper side takes the nominal sum);
  minimum ESR           the parallel ESR of every bulk capacitor on the rail (the lowest ESR the output can show);
  maximum ESR           the ESR of the pin capacitors only (the highest).

The ESR is the single digitised CL21A106 value at 100 kHz for every part of 1 uF or more (A-CESR): no spread, no trace or
plane resistance. For a lower ESR limit it is therefore a floor, and for an upper one it leaves out the copper in series.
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


def rail_capacitance(nl: NL.Netlist, net: str, v_bias: float, *, sheet: str | None = None) -> dict[str, Any]:
    """Sum of the derated capacitance of the fitted capacitors directly on `net`, and their parallel ESR.

    With `sheet`, only the capacitors of that schematic sheet are summed (the pin capacitors of a regulator on it)."""
    tot = {"min": 0.0, "typ": 0.0, "max": 0.0, "nom": 0.0}
    parts = []
    n_bulk = 0
    for ref, _pin in nl.nets[net]:
        if not ref.startswith("C") or nl.value(ref).upper() == "DNP":
            continue
        other = {n for p, n in nl.byref[ref].items() if n != net}
        if other != {"GND"}:
            continue          # a feed-forward or bypass capacitor (OUT to ADJ), not to ground
        if sheet is not None and nl.comps[ref]["sheet"] != sheet:
            continue
        cn = NL.farads(nl.value(ref))
        cc = part_capacitance(nl.comps[ref]["mpn"], cn, v_bias)
        for k in ("min", "typ", "max"):
            tot[k] += cc[k]
        tot["nom"] += cn
        n_bulk += cn >= 1e-6
        parts.append({"ref": ref, "nominal_uf": round(cn * 1e6, 4), **{f"{k}_uf": round(v * 1e6, 4) for k, v in cc.items()}})
    esr = ESR_100K_OHM / max(n_bulk, 1)
    return {"net": net, "v_bias": v_bias, "sheet": sheet, **{f"{k}_f": v for k, v in tot.items()}, "esr_ohm": esr, "n_bulk": n_bulk,
            "parts": sorted(parts, key=lambda p: p["ref"])}


# ---------------------------------------------------------------------------------------------------- PWR-05: stability window
LP = "ti-lp5907-datasheet"
TPS = "ti-tps7a49-datasheet"
LD = "st-ld39200-datasheet"
FAMILY = {"U20": "lp5907", "U39": "lp5907", "U21": "tps7a49", "U22": "ld39200", "U23": "ld39200", "U24": "ld39200", "U25": "ld39200"}

# LP5907 section 5.6 "Output and Input Capacitors" (p6): COUT 0.7 (MIN) to 10 uF, ESR 5 to 500 mohm; footnote: the 0.7 uF
# minimum holds over the full range of operating conditions (tolerance, temperature, bias), so the derated value is compared.
LP_C_MIN_F = c("lp5907_cout_min_f", 0.7e-6, LP, 6, "Section 5.6, COUT minimum 0.7 uF over the full range of operating conditions")
LP_C_MAX_F = c("lp5907_cout_max_f", 10e-6, LP, 6, "Section 5.6, COUT maximum 10 uF")
LP_ESR_MIN_OHM = c("lp5907_esr_min_ohm", 0.005, LP, 6, "Section 5.6, ESR minimum 5 mohm")
LP_ESR_MAX_OHM = c("lp5907_esr_max_ohm", 0.500, LP, 6, "Section 5.6, ESR maximum 500 mohm")
# TPS7A49 section 6.3 (p5): COUT 2.2 uF is the MIN column, 10 uF the NOM column (a recommended value, not a maximum); 9.1.2 (p14):
# ESR "must be less than 200 mohm". No minimum ESR and no maximum capacitance are stated.
TPS_C_MIN_F = c("tps7a49_cout_min_f", 2.2e-6, TPS, 5, "Section 6.3, COUT MIN column 2.2 uF (10 uF is the NOM column)")
TPS_ESR_MAX_OHM = c("tps7a49_esr_max_ohm", 0.200, TPS, 14, "Section 9.1.2, maximum ESR must be less than 200 mohm")
# LD39200 Figure 20 "Stability plan" (p13), COUT (nominal value) against ESR at 100 kHz, read from the plot at 200 dpi
# (+-1 pixel, +-5 % of ESR): left edge at 1 uF, right edge at 22 uF, upper edge 3.3 ohm; lower edge (uF, ohm). The test condition
# of the figure is not stated.
LD_C_MIN_F = c("ld39200_stab_cout_min_f", 1e-6, LD, 13, "Figure 20, left edge of the stability area at 1 uF (nominal)", source_kind="curve")
LD_C_MAX_F = c("ld39200_stab_cout_max_f", 22e-6, LD, 13, "Figure 20, right edge of the stability area at 22 uF (nominal)", source_kind="curve")
LD_ESR_MAX_OHM = c("ld39200_stab_esr_max_ohm", 3.3, LD, 13, "Figure 20, upper edge of the stability area at 3.3 ohm", source_kind="curve")
LD_ESR_EDGE = c("ld39200_stab_esr_edge", ((1.0, 0.050), (2.2, 0.039), (3.2, 0.036), (4.9, 0.021), (6.0, 0.0175), (8.0, 0.012), (10.0, 0.010)),
                LD, 13, "Figure 20, lower edge of the stability area: (COUT uF, ESR ohm), flat at 10 mohm from 10 uF to 22 uF", source_kind="curve")


def ld_esr_floor(c_nom_f: float) -> float:
    """Lowest ESR inside the LD39200 stability area (Figure 20) at nominal output capacitance c_nom_f (the edge is flat beyond 10 uF)."""
    u = min(max(c_nom_f * 1e6, LD_ESR_EDGE[0][0]), LD_ESR_EDGE[-1][0])
    for (x0, y0), (x1, y1) in zip(LD_ESR_EDGE, LD_ESR_EDGE[1:]):
        if u <= x1:
            return y0 + (y1 - y0) * (u - x0) / (x1 - x0)
    return LD_ESR_EDGE[-1][1]


def _side(value: float, limit: float, kind: str) -> dict[str, float | str]:
    m = value - limit if kind == "min" else limit - value
    return {"value": value, "limit": limit, "type": kind, "margin": m, "rel_pct": 100.0 * m / limit}


def window(ref: str, c_pin_min: float, c_rail_max: float, c_rail_nom: float, esr_rail: float, esr_pin: float) -> dict[str, Any]:
    """Capacitance and ESR sides of the datasheet window of regulator `ref`; each side is {value, limit, type, margin, rel_pct}."""
    fam = FAMILY[ref]
    cap: list[dict[str, Any]] = []
    esr: list[dict[str, Any]] = []
    if fam == "lp5907":
        cap += [_side(c_pin_min, LP_C_MIN_F, "min"), _side(c_rail_max, LP_C_MAX_F, "max")]
        esr += [_side(esr_rail, LP_ESR_MIN_OHM, "min"), _side(esr_pin, LP_ESR_MAX_OHM, "max")]
        src = {"sheet": LP, "page": 6, "cap": "Section 5.6: COUT 0.7 uF minimum over the full range of operating conditions, 10 uF maximum",
               "esr": "Section 5.6: ESR 5 to 500 mohm"}
    elif fam == "tps7a49":
        cap += [_side(c_pin_min, TPS_C_MIN_F, "min")]
        esr += [_side(esr_pin, TPS_ESR_MAX_OHM, "max")]
        src = {"sheet": TPS, "page": 5, "cap": "Section 6.3: COUT 2.2 uF minimum (10 uF is the nominal column; no maximum is stated)",
               "esr": "Section 9.1.2 (p14): ESR below 200 mohm; no minimum is stated"}
    else:
        cap += [_side(c_pin_min, LD_C_MIN_F, "min"), _side(c_rail_nom, LD_C_MAX_F, "max")]
        esr += [_side(esr_rail, ld_esr_floor(c_rail_nom), "min"), _side(esr_pin, LD_ESR_MAX_OHM, "max")]
        src = {"sheet": LD, "page": 13, "cap": "Figure 20: stability area from 1 to 22 uF of nominal COUT",
               "esr": "Figure 20: ESR at 100 kHz from the lower edge (10 mohm at 10 uF and over) to 3.3 ohm"}
    return {"ref": ref, "family": fam, "cap": cap, "esr": esr, "source": src,
            "cap_binding": min(cap, key=lambda s: s["rel_pct"]), "esr_binding": min(esr, key=lambda s: s["rel_pct"])}


def evaluate(nl: NL.Netlist, rails: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """PWR-05: derated output capacitance and ESR of U20-U25 and U39 against their datasheet windows."""
    from . import ldos
    out: dict[str, Any] = {"regs": {}}
    for ld in ldos.LDO_DEFS:
        ref, rail = ld["ref"], ld["rail"]
        vo = rails[rail]["cases"]["typ"]["nom"]
        whole = rail_capacitance(nl, ld["vout_net"], vo)
        pin = rail_capacitance(nl, ld["vout_net"], vo, sheet=nl.comps[ref]["sheet"])
        w = window(ref, pin["min_f"], whole["max_f"], whole["nom_f"], whole["esr_ohm"], pin["esr_ohm"])
        out["regs"][rail] = {
            "ref": ref, "rail": rail, "vo": vo, "sheet": nl.comps[ref]["sheet"], "window": w,
            "pin": {k: pin[k] for k in ("min_f", "typ_f", "max_f", "nom_f", "esr_ohm", "n_bulk")}, "pin_parts": pin["parts"],
            "rail_caps": {k: whole[k] for k in ("min_f", "typ_f", "max_f", "nom_f", "esr_ohm", "n_bulk")}, "rail_parts": whole["parts"],
        }
    return out
