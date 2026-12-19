#!/usr/bin/env python3
"""Digitise the datasheet rejection curves of `analysis/supply_noise/` from the vector paths of the PDF pages (`brd-06` step 2).

    ./run --native python3 analysis/supply_noise/sim/digitise.py --write     # needs `mutool` (not in the tools image); writes sim/curves.json
    ./run uv run python analysis/supply_noise/sim/digitise.py --lib           # the shared library text from sim/curves.json (checked by a test)

Each figure below is one `mutool draw -F svg` page. The curve is a polyline of the page's own drawing (the vendor's plot), so there is no reading
error from the eye: the value at a vertex is the vertex. The axis is calibrated from two plot grid lines per axis (page coordinates in points,
read off the same SVG: the decade grid line positions of the plot), and the calibration is recorded with the curve in `sim/curves.json`.
Only the polyline vertices are kept (frequency in Hz, rejection in dB, positive = rejected).

Conditions of every figure (what the sheet states, which the board does not always meet) are in `FIGURES[..]["conditions"]`.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CURVES_JSON = HERE / "curves.json"
LIB = ROOT / "analysis" / "_shared" / "sim" / "spice" / "regulators_ripple.lib"

# grid-line anchors: ((x_pt, f_hz), (x_pt, f_hz)) and ((y_pt, v), (y_pt, v)); `sign` = +1 when the plot's axis is rejection in dB, -1 when it is a negative PSRR (dB)
FIGURES = {
    "u21": dict(part="TPS7A4901DGNR (U21)", sheet="ti-tps7a49-datasheet", file="datasheets/files/ti/tps7a49.pdf", page=9, figure="Figure 14 (PSRR vs COUT), COUT = 2.2 uF curve",
                conditions="VOUT 5 V, VIN 6.2 V, IOUT 150 mA, CIN 2.2 uF, CNR/SS 10 nF, CFF 10 nF, TJ 25 C typical; the board runs 10 V out of 12 V, about 2 mA, the same 10 nF on NR/SS and FB",
                x=((534.0, 1e7), (503.4, 1e6)), y=((245.5, 0.0), (121.3, 90.0)), sign=1, select=dict(stroke="#0000ff", min_pts=500, bbox=(340.0, 540.0, 110.0, 250.0))),
    "u21_cout10": dict(part="TPS7A4901DGNR (U21)", sheet="ti-tps7a49-datasheet", file="datasheets/files/ti/tps7a49.pdf", page=9, figure="Figure 14, COUT = 10 uF curve (kept for the record, not used)",
                       conditions="as Figure 14", x=((534.0, 1e7), (503.4, 1e6)), y=((245.5, 0.0), (121.3, 90.0)), sign=1, select=dict(stroke="#ff00ff", min_pts=500, bbox=(340.0, 540.0, 110.0, 250.0))),
    "ldo_lp5907": dict(part="LP5907MFX-3.0 (U20, U39)", sheet="ti-lp5907-datasheet", file="datasheets/files/ti/lp5907.pdf", page=10, figure="Figure 5-20 (PSRR, loads averaged 10 Hz to 10 MHz), six load curves, least rejection kept",
                       conditions="VIN 3.7 V, VOUT 2.8 V, IOUT 1 mA, CIN 1 uF, COUT 1 uF, TA 25 C; loads 20, 50, 100, 150, 200, 250 mA; the board runs 3.8 V in and 3.0 V out",
                       x=((524.5, 1e7), (496.2, 1e6)), y=((123.5, 0.0), (243.8, -120.0)), sign=-1, select=dict(many=True, min_pts=400, bbox=(350.0, 530.0, 110.0, 250.0))),
    "ldo_ld39200": dict(part="LD39200DPUR / LD39200PU33R (U22, U23, U24, U25)", sheet="st-ld39200-datasheet", file="datasheets/files/st/ld39200.pdf", page=12, figure="Figure 17 (SVR vs frequency), both curves, least rejection kept",
                        conditions="VIN = 2.3 V + Vripple and VIN = 4.0 V + Vripple, 100 Hz to 1 MHz; VOUT, load and COUT are not stated on the figure (Table 5 p6: 10 uF, VIN = VOUT + 0.5 V)",
                        x=((359.2, 100.0), (536.5, 1e6)), y=((505.6, 0.0), (394.8, 100.0)), sign=1, select=dict(strokes=("#9ba6ab", "#000000"), min_pts=30, max_pts=40, bbox=(355.0, 540.0, 410.0, 465.0))),
    "u7_tlv172": dict(part="TLV172IDCKT (U7)", sheet="ti-tlv172-datasheet", file="datasheets/files/ti/tlv172.pdf", page=11, figure="Figure 6 (CMRR and PSRR vs frequency, referred to input), +PSRR curve",
                      conditions="VS = +-18 V, VCM = VS / 2, RLOAD 10 kohm, CL 100 pF; referred to the input; the board runs V+ = 10 V, V- = 0 V",
                      x=((538.3, 1e6), (507.1, 1e5)), y=((635.8, 0.0), (502.6, 160.0)), sign=1, select=dict(stroke="#000000", min_pts=50, max_pts=60, bbox=(345.0, 545.0, 530.0, 625.0))),
    "u45_lt6232": dict(part="LT6232CGN (U45)", sheet="adi-lt6232-datasheet", file="datasheets/files/adi/lt6232.pdf", page=13, figure="Power Supply Rejection Ratio vs Frequency, positive supply curve",
                       conditions="VS = 5 V, 0 V, TA 25 C, VCM = VS / 2; the board runs V+ = 3.3 V (U24), V- = 0 V",
                       x=((73.5, 1e3), (205.4, 1e8)), y=((292.1, 0.0), (160.2, 120.0)), sign=1, select=dict(stroke="#000000", min_pts=11, max_pts=11, bbox=(70.0, 210.0, 160.0, 295.0), pick="higher_at_1e5")),
}


def _paths(svg: str):
    out = []
    for m in re.finditer(r"<path([^>]*)/?>", svg):
        a = m.group(1)
        d = re.search(r' d="([^"]*)"', a)
        if not d:
            continue
        tr = re.search(r'transform="matrix\(([^)]*)\)"', a)
        mat = [float(x) for x in tr.group(1).split(",")] if tr else [1, 0, 0, 1, 0, 0]
        st = re.search(r'stroke="([^"]*)"', a)
        out.append(dict(d=d.group(1), mat=mat, stroke=st.group(1) if st else None))
    return out


def _points(d: str):
    toks = re.findall(r"[MLHVZCmlhvzc]|-?\d*\.?\d+(?:e-?\d+)?", d)
    pts, i, cmd, x, y = [], 0, None, 0.0, 0.0
    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
        if cmd in "Zz":
            continue
        if cmd in ("M", "L"):
            x, y = float(toks[i]), float(toks[i + 1])
            i += 2
            pts.append((x, y))
            cmd = "L"
        elif cmd == "H":
            x = float(toks[i])
            i += 1
            pts.append((x, y))
        elif cmd == "V":
            y = float(toks[i])
            i += 1
            pts.append((x, y))
        elif cmd == "C":
            i += 4
            x, y = float(toks[i]), float(toks[i + 1])
            i += 2
            pts.append((x, y))
        else:
            i += 1
    return pts


def _apply(mat, pts):
    a, b, c, d, e, f = mat
    return [(a * x + c * y + e, b * x + d * y + f) for x, y in pts]


def _cal(fig):
    (px1, f1), (px2, f2) = fig["x"]
    (py1, v1), (py2, v2) = fig["y"]

    def fn(pt):
        f = 10 ** (math.log10(f1) + (pt[0] - px1) / (px2 - px1) * (math.log10(f2) - math.log10(f1)))
        v = v1 + (pt[1] - py1) / (py2 - py1) * (v2 - v1)
        return f, fig["sign"] * v
    return fn


def _interp_db(pts, f):
    """Linear in log f between vertices; the value at `f` of a vertex list sorted by frequency, held at its ends."""
    if f <= pts[0][0]:
        return pts[0][1]
    if f >= pts[-1][0]:
        return pts[-1][1]
    for (fa, va), (fb, vb) in zip(pts, pts[1:]):
        if fa <= f <= fb:
            if fb == fa:
                return va
            return va + (vb - va) * (math.log(f) - math.log(fa)) / (math.log(fb) - math.log(fa))
    return pts[-1][1]


def _centre(curve, ratio: float = 1.03):
    """A curve drawn as a closed outline (along one edge and back along the other) is reduced to its centre line: vertices within 3 % of each other in frequency are averaged."""
    out, grp = [], [curve[0]]
    for p in curve[1:]:
        if p[0] <= grp[0][0] * ratio:
            grp.append(p)
        else:
            out.append((sum(q[0] for q in grp) / len(grp), sum(q[1] for q in grp) / len(grp)))
            grp = [p]
    out.append((sum(q[0] for q in grp) / len(grp), sum(q[1] for q in grp) / len(grp)))
    return out


def digitise_page(key: str, svg_text: str):
    fig = FIGURES[key]
    fn = _cal(fig)
    sel = fig["select"]
    x0, x1, y0, y1 = sel["bbox"]
    cands = []
    for p in _paths(svg_text):
        pg = _apply(p["mat"], _points(p["d"]))
        if len(pg) < sel.get("min_pts", 10) or len(pg) > sel.get("max_pts", 10 ** 9):
            continue
        if not pg or not (min(q[0] for q in pg) >= x0 and max(q[0] for q in pg) <= x1 and min(q[1] for q in pg) >= y0 and max(q[1] for q in pg) <= y1):
            continue
        if "stroke" in sel and p["stroke"] != sel["stroke"]:
            continue
        if "strokes" in sel and p["stroke"] not in sel["strokes"]:
            continue
        cur = sorted(fn(q) for q in pg)
        cands.append(_centre(cur) if pg[0] == pg[-1] else cur)
    if not cands:
        raise RuntimeError(f"{key}: no curve found in the page")
    if sel.get("pick") == "higher_at_1e5":
        cands = [max(cands, key=lambda c: _interp_db(c, 1e5))]
    return cands


def reduce(key: str, cands) -> list[list[float]]:
    """One curve: the pointwise LEAST rejection of the candidates (several load curves, two supply voltages) on the union of their vertex frequencies."""
    fs = sorted({p[0] for c in cands for p in c})
    lo = max(c[0][0] for c in cands)
    hi = min(c[-1][0] for c in cands)
    fs = [f for f in fs if lo <= f <= hi]
    # thin the union to at most 8 points per decade so the table stays readable: keep the first and last, then the points at least 1/8 decade apart
    keep, last = [], None
    for f in fs:
        if last is None or math.log10(f / last) >= 1 / 8 or f == fs[-1]:
            keep.append(f)
            last = f
    return [[f, min(_interp_db(c, f) for c in cands)] for f in keep]


def write_curves() -> None:
    out: dict = {"method": "vertices of the vector plot paths of the datasheet page (mutool draw -F svg), axis calibrated by two plot grid lines per axis; sign + = rejection in dB", "figures": {}}
    for key, fig in FIGURES.items():
        with tempfile.TemporaryDirectory() as tmp:
            dest = pathlib.Path(tmp) / "p%d.svg"
            subprocess.run(["mutool", "draw", "-q", "-F", "svg", "-o", str(dest), str(ROOT / fig["file"]), str(fig["page"])], check=True, capture_output=True)
            svg = next(pathlib.Path(tmp).glob("p*.svg")).read_text()
        cands = digitise_page(key, svg)
        pts = reduce(key, cands)
        out["figures"][key] = {k: fig[k] for k in ("part", "sheet", "file", "page", "figure", "conditions", "x", "y")} | {"curves_merged": len(cands), "points": [[round(f, 3), round(v, 2)] for f, v in pts]}
    CURVES_JSON.write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {CURVES_JSON.relative_to(ROOT)}")


def last_slope_db_per_decade(points: list[list[float]]) -> float:
    """The fall of rejection over the last decade of the curve, in dB per decade (0 when it rises there)."""
    f_end, v_end = points[-1]
    return max(0.0, _interp_db([(f, v) for f, v in points], f_end / 10.0) - v_end)


def _pwl(points: list[list[float]], f_floor: float = 1e3) -> str:
    """The table from 1 kHz up: the value at 1 kHz is interpolated (below it the curve is held), then every vertex above it."""
    v0 = _interp_db([(f, v) for f, v in points], f_floor)
    pts = [[f_floor, v0]] + [[f, v] for f, v in points if f > f_floor]
    return ",\n+ ".join(", ".join(f"{math.log10(f):.4f},{v:.2f}" for f, v in pts[i:i + 6]) for i in range(0, len(pts), 6))


REG_TABLES = {   # subcircuit name -> (curve key, regulators it stands for)
    "PSRR_TPS7A4901": ("u21", "U21"),
    "PSRR_LP5907": ("ldo_lp5907", "U20, U39"),
    "PSRR_LD39200": ("ldo_ld39200", "U22, U23, U24, U25"),
    "PSRR_TLV172": ("u7_tlv172", "U7 (an amplifier: its positive-supply rejection referred to the input)"),
    "PSRR_LT6232": ("u45_lt6232", "U45 (an amplifier: its positive-supply rejection referred to the input)"),
}


def lib_text(curves: dict) -> str:
    L = ["* ============================================================================",
         "* Regulator and amplifier supply-rejection library for ripple and noise (ngspice-44 syntax; `hertz` is the AC frequency of a B-source).",
         "* Location: analysis/_shared/sim/spice/regulators_ripple.lib   Regime: small-signal ripple transfer (AC) from a supply tone to an output node.",
         "* Consumed by: analysis/supply_noise/ (sim/ripple_ac.py, sim/tune_line.py). Generated by analysis/supply_noise/sim/digitise.py --lib from sim/curves.json:",
         "* do not edit by hand (a test regenerates it and compares).",
         "*",
         "* PSRR_<name> in out gnd PARAMS: MODE=0 SPREAD=0",
         "*   out = in x 10^(-(R(f) - SPREAD) / 20): R(f) is the datasheet curve in dB of rejection (positive), a polyline in log frequency through the vertices",
         "*   of the vendor's own plot (sim/curves.json: page, figure, conditions). Below the first listed frequency (1 kHz) it is held. Past the LAST point it is",
         "*     MODE 0  held flat at the last value (the shared-library rule of brd-06);",
         "*     MODE 1  continued at the fall over the last decade of the curve (the slope is listed per part below), never below 0 dB;",
         "*     MODE 2  falling by the larger of 20 dB per decade (a single-pole loop) and the MODE 1 slope, never below 0 dB: the pessimistic bound.",
         "*   SPREAD (dB, default 0) lowers the rejection by that amount: a typical-only curve has no sheet minimum, so the default takes none.",
         "*   The block is a magnitude only (phase 0): a tone is judged by its amplitude, the phase of the sheet curve is not published.",
         "*",
         "* ZOUT_LDO a b PARAMS: RPK TAU   (the defaults 1 ohm and 1 us only make the library parse: the domain passes both, from the power hand-over)",
         "*   Closed-loop output impedance of a regulator as a parallel R and L: Z = RPK x s TAU / (1 + s TAU): zero at DC (the loop's integrator), RPK above 1 / (2 pi TAU),",
         "*   held flat past that (above the loop bandwidth the pass element and its own output capacitance rise further: not modelled). RPK = peak deviation / load step",
         "*   and TAU = recovery time / ln 5 of the regulator's step response (power hand-over `regulator_step_response`, fitted there to the load-transient figure of the sheet:",
         "*   TPS7A4901 Figures 23, 24 p10; LP5907 Figures 5-13, 5-14 p9; LD39200 Figures 26, 27 p14). None of the three sheets plots an output impedance (every page was searched).",
         "* ============================================================================", ""]
    for name, (key, who) in REG_TABLES.items():
        fig = curves["figures"][key]
        pts = fig["points"]
        slope = last_slope_db_per_decade(pts)
        f_last, v_last = pts[-1]
        L += [f"* {name} for {who}",
              f"*   {fig['sheet']} p{fig['page']}, {fig['figure']}. Conditions: {fig['conditions']}.",
              f"*   Last point {f_last:.6g} Hz at {v_last:.2f} dB; MODE 1 slope {slope:.2f} dB per decade (the fall over the last decade of the curve); MODE 2 {max(20.0, slope):.2f} dB per decade.",
              f".subckt {name} in out gnd PARAMS: MODE=0 SPREAD=0",
              f".param FL={f_last:.6g} VL={v_last:.2f} S1={slope:.2f}",
              ".param SX={(MODE < 0.5) ? 0 : ((MODE < 1.5) ? S1 : max(20, S1))}",
              f"Bp out gnd V = v(in) * pow(10, -(max(0, ((hertz > FL) ? (VL - SX * log10(hertz / FL)) : pwl(log10(hertz),\n+ {_pwl(pts)})) - SPREAD)) / 20)",
              f".ends {name}", ""]
    L += [".subckt ZOUT_LDO a b PARAMS: RPK=1 TAU=1u",
          "Rz a b {RPK}", "Lz a b {RPK*TAU}", ".ends ZOUT_LDO", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="digitise the pages (needs mutool) and write sim/curves.json")
    ap.add_argument("--lib", action="store_true", help="write the shared library from sim/curves.json")
    a = ap.parse_args(argv)
    if a.write:
        write_curves()
    if a.lib:
        text = lib_text(json.loads(CURVES_JSON.read_text()))
        LIB.write_text(text)
        print(f"wrote {LIB.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
