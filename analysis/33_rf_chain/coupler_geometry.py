#!/usr/bin/env python3
"""ana-03 step 3 (finding R6): the geometry of the printed coupler Z1, read from the board file.

    ./run uv run python analysis/33_rf_chain/coupler_geometry.py [--check]

Writes `data/coupler_geometry.json`: the copper polygons and pads of the footprint
`Footprints:Directional_Coupler_15dB_0.169mm_v2` as placed on `kicad/fmcw3.kicad_pcb` (local frame, mm, KiCad's y
down, origin at the footprint origin, the footprint is not rotated on the board), the width of the tracks that
leave its four pads, whether the plane under it (In1.Cu = L2) is solid, and the distance to the nearest F.Cu
ground copper. The openEMS run (`coupler_sim.py`, in the `fmcw3-sim` image, whose Python cannot import this reader)
reads the JSON. Reads the board only; no timestamps (a rerun gives the same bytes).

Port numbering of the footprint, from the netlist (chain.yaml `coupler`): 1 input (U14 RFOUT), 2 through (SMA U15),
3 coupled (LO pad U3), 4 isolated (R17, 49.9 ohm).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "analysis" / "18_impedance"))
import sexpr  # noqa: E402

BOARD = "kicad/fmcw3.kicad_pcb"
REF = "Z1"
OUT = HERE / "data" / "coupler_geometry.json"


def _footprint(tree: list, ref: str) -> list:
    for fp in sexpr.findall(tree, "footprint"):
        if any(p[1] == "Reference" and p[2] == ref for p in sexpr.findall(fp, "property")):
            return fp
    raise SystemExit(f"{ref} is not on the board")


def _rect_of(pad: dict) -> list[float]:
    w, h = pad["size"]
    if round(pad["angle"]) % 180 == 90:
        w, h = h, w
    x, y = pad["at"]
    return [round(x - w / 2, 4), round(x + w / 2, 4), round(y - h / 2, 4), round(y + h / 2, 4)]


def extract() -> dict:
    path = ROOT / BOARD
    tree = sexpr.parse(path.read_text())
    fp = _footprint(tree, REF)
    at = sexpr.find(fp, "at")
    cx, cy = float(at[1]), float(at[2])
    angle = float(at[3]) if len(at) > 3 else 0.0
    if angle:
        raise SystemExit("Z1 is rotated on the board: the local frame assumes none")
    polys = []
    for p in sexpr.findall(fp, "fp_poly"):
        if sexpr.find(p, "layer")[1] != "F.Cu":
            continue
        pts = [[float(q[1]), float(q[2])] for q in sexpr.find(p, "pts")[1:] if isinstance(q, list) and q[0] == "xy"]
        polys.append(pts)
    pads = []
    for pd in sexpr.findall(fp, "pad"):
        pat = sexpr.find(pd, "at")
        sz = sexpr.find(pd, "size")
        d = {"num": pd[1], "at": [float(pat[1]), float(pat[2])], "size": [float(sz[1]), float(sz[2])],
             "angle": float(pat[3]) if len(pat) > 3 else 0.0, "net": sexpr.find(pd, "net")[1],
             "layers": list(sexpr.find(pd, "layers")[1:])}
        d["rect"] = _rect_of(d)
        pads.append(d)
    # the tracks that leave each pad (their width is the feed width of the simulated port)
    tracks = {}
    for pd in pads:
        ax, ay = cx + pd["at"][0], cy + pd["at"][1]
        w = []
        for s in sexpr.findall(tree, "segment"):
            if sexpr.find(s, "net")[1] != pd["net"] or sexpr.find(s, "layer")[1] != "F.Cu":
                continue
            for key in ("start", "end"):
                q = sexpr.find(s, key)
                if math.hypot(float(q[1]) - ax, float(q[2]) - ay) < 0.35:
                    other = sexpr.find(s, "end" if key == "start" else "start")
                    w.append((float(sexpr.find(s, "width")[1]), [round(float(other[1]) - cx, 3), round(float(other[2]) - cy, 3)]))
        tracks[pd["num"]] = {"width_mm": min(x[0] for x in w) if w else None, "toward_mm": w[0][1] if w else None}
    out = {
        "footprint": fp[1], "board": BOARD, "ref": REF,
        "origin_board_mm": [cx, cy], "frame": "local, mm, KiCad y down, origin at the footprint origin, no rotation",
        "polys_fcu": polys, "pads": pads, "tracks_at_pads": tracks,
        "ports": {"1": "input (U14 RFOUT)", "2": "through (SMA U15)", "3": "coupled (LO pad U3)", "4": "isolated (R17)"},
    }
    out["extent_x_mm"] = [min(p[0] for poly in polys for p in poly), max(p[0] for poly in polys for p in poly)]
    out["extent_y_mm"] = [min(p[1] for poly in polys for p in poly), max(p[1] for poly in polys for p in poly)]
    out.update(plane_and_pour(ROOT / BOARD, (cx, cy), out))
    out.update(mask_openings(tree, (cx, cy), out))
    out.update(pour_in_window(ROOT / BOARD, (cx, cy), out))
    return out


def _seg_dist(p, a, b) -> float:
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def mask_openings(tree: list, c: tuple[float, float], g: dict) -> dict:
    """The F.Mask strokes drawn over the coupler (graphic lines of the board file: the fab turns a stroke on a mask layer
    into an opening of its width). Arcs are counted but not used in the coverage test (they lie at the ends)."""
    x0, x1 = g["extent_x_mm"]
    y0, y1 = g["extent_y_mm"]
    lines, arcs = [], 0
    for kind in ("gr_line", "gr_arc"):
        for s in sexpr.findall(tree, kind):
            lay = sexpr.find(s, "layer")
            if not lay or lay[1] != "F.Mask":
                continue
            pts = [(float(sexpr.find(s, k)[1]) - c[0], float(sexpr.find(s, k)[2]) - c[1])
                   for k in ("start", "end") if sexpr.find(s, k)]
            if not any(x0 - 0.5 <= x <= x1 + 0.5 and y0 - 0.5 <= y <= y1 + 1.5 for x, y in pts):
                continue
            w = float(sexpr.find(sexpr.find(s, "stroke"), "width")[1])
            if kind == "gr_arc":
                arcs += 1
            else:
                lines.append({"from_mm": [round(pts[0][0], 3), round(pts[0][1], 3)],
                              "to_mm": [round(pts[1][0], 3), round(pts[1][1], 3)], "width_mm": w})
    wide = [l for l in lines if l["width_mm"] >= 0.5]
    inside = total = 0
    for poly in g["polys_fcu"]:
        a = np.array(poly)
        for x in np.arange(a[:, 0].min(), a[:, 0].max() + 1e-9, 0.05):
            for y in np.arange(a[:, 1].min(), a[:, 1].max() + 1e-9, 0.05):
                # point in polygon (even-odd)
                n = len(poly)
                hit = False
                for i in range(n):
                    (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % n]
                    if (ya > y) != (yb > y) and x < (xb - xa) * (y - ya) / (yb - ya) + xa:
                        hit = not hit
                if not hit:
                    continue
                total += 1
                if any(_seg_dist((x, y), l["from_mm"], l["to_mm"]) <= l["width_mm"] / 2 for l in wide):
                    inside += 1
    return {"mask_openings_over_coupler": {
        "strokes": lines, "arcs": arcs,
        "copper_samples": total, "share_of_copper_under_an_opening": round(inside / total, 3) if total else None,
        "note": "F.Mask graphic strokes of the board file within 0.5 mm of the coupler; the footprint itself draws only "
                "its four pad openings (no fp_line on a mask layer). R7 of docs/findings.md"}}


def plane_and_pour(path: Path, c: tuple[float, float], g: dict) -> dict:
    import extract as ex
    b = ex.Board(path)
    x0, x1 = g["extent_x_mm"]
    y0, y1 = g["extent_y_mm"]
    step = 0.05
    xs = np.arange(c[0] + x0 - 0.2, c[0] + x1 + 0.2 + 1e-9, step)
    ys = np.arange(c[1] + y0 - 0.2, c[1] + y1 + 0.2 + 1e-9, step)
    P = np.array([[x, y] for x in xs for y in ys])
    l2 = ex.covered(b, "In1.Cu", P)
    # the board edge keep-out strip lies past the coupler's right end: the share of L2 covered under the copper extent
    inside = np.array([(x0 <= p[0] - c[0] <= x1) and (y0 <= p[1] - c[1] <= y1) for p in P])
    # F.Cu ground pour: distance from its copper to the nearest coupler copper rectangle
    rects = [r["rect"] for r in g["pads"]]
    for poly in g["polys_fcu"]:
        a = np.array(poly)
        rects.append([a[:, 0].min(), a[:, 0].max(), a[:, 1].min(), a[:, 1].max()])
    big = np.arange(-1.2, 1.2 + 1e-9, 0.05)
    xs2 = np.arange(c[0] + x0 - 1.0, c[0] + x1 + 1.0 + 1e-9, 0.05)
    ys2 = np.arange(c[1] + big[0], c[1] + big[-1] + 1e-9, 0.05)
    P2 = np.array([[x, y] for x in xs2 for y in ys2])
    gnd = ex.covered(b, "F.Cu", P2)
    dmin, where = float("inf"), None
    for (px, py), isg in zip(P2, gnd):
        if not isg:
            continue
        lx, ly = px - c[0], py - c[1]
        for r in rects:
            dx = max(r[0] - lx, 0, lx - r[1])
            dy = max(r[2] - ly, 0, ly - r[3])
            if math.hypot(dx, dy) < dmin:
                dmin, where = math.hypot(dx, dy), [round(lx, 2), round(ly, 2)]
    return {"l2_covered_share_under_copper": round(float(l2[inside].mean()), 3),
            "fcu_ground_nearest_mm": round(dmin, 2), "fcu_ground_nearest_at_mm": where,
            "note": "F.Cu ground pour is not modelled: it lies at least fcu_ground_nearest_mm from the coupler copper"}


WINDOW = (-7.0, 7.0, -1.6, 3.2)   # the openEMS domain of coupler_sim.py (x0, x1, y0, y1, local mm)
POUR_STEP = 0.025                  # sampling step of the F.Cu ground copper in the window (mm)


def pour_in_window(path: Path, c: tuple[float, float], g: dict) -> dict:
    """The F.Cu GND copper and the GND vias inside the openEMS window, in the local frame, for the run with the pour
    as drawn (coupler_sim.py case `cu35_pour`). The copper is sampled on a POUR_STEP grid (cell centres) and merged
    into rectangles: a run along x per row, then equal runs of consecutive rows into one rectangle."""
    import extract as ex
    b = ex.Board(path)
    x0, x1, y0, y1 = WINDOW
    nx, ny = int(round((x1 - x0) / POUR_STEP)), int(round((y1 - y0) / POUR_STEP))
    xc = x0 + POUR_STEP * (np.arange(nx) + 0.5)
    yc = y0 + POUR_STEP * (np.arange(ny) + 0.5)
    P = np.array([[c[0] + x, c[1] + y] for y in yc for x in xc])
    m = ex.covered(b, "F.Cu", P).reshape(ny, nx)
    # the model's feed lines run straight from the pads to the window edge; where the board's track turns away the
    # pour would touch them: clear the pour within the board's own clearance of each feed line (counted)
    pads = {p["num"]: p for p in g["pads"]}
    w2 = 0.5 * min(v["width_mm"] for v in g["tracks_at_pads"].values()) + g["fcu_ground_nearest_mm"]
    X, Y = np.meshgrid(xc, yc)
    y_thru = pads["1"]["at"][1]
    feed = ((np.abs(Y - y_thru) < w2) & ((X < pads["1"]["at"][0]) | (X > pads["2"]["at"][0])))
    for n in ("3", "4"):
        feed |= (np.abs(X - pads[n]["at"][0]) < w2) & (Y > pads[n]["at"][1])
    cleared = int((m & feed).sum())
    m &= ~feed
    runs_by_row = []
    for j in range(ny):
        row, i = [], 0
        while i < nx:
            if m[j, i]:
                k = i
                while k < nx and m[j, k]:
                    k += 1
                row.append((i, k))
                i = k
            else:
                i += 1
        runs_by_row.append(row)
    rects, open_ = [], {}
    for j, row in enumerate(runs_by_row + [[]]):
        cur = set(row)
        for run in list(open_):
            if run not in cur:
                j0 = open_.pop(run)
                rects.append([round(x0 + run[0] * POUR_STEP, 4), round(x0 + run[1] * POUR_STEP, 4),
                              round(y0 + j0 * POUR_STEP, 4), round(y0 + j * POUR_STEP, 4)])
        for run in row:
            open_.setdefault(run, j)
    vias = [{"at_mm": [round(v["at"][0] - c[0], 4), round(v["at"][1] - c[1], 4)], "drill_mm": v["drill"],
             "size_mm": v["size"]}
            for v in b.vias if v["net"] == "GND" and x0 < v["at"][0] - c[0] < x1 and y0 < v["at"][1] - c[1] < y1]
    vias.sort(key=lambda v: (v["at_mm"][0], v["at_mm"][1]))
    return {"pour_window_mm": list(WINDOW), "pour_step_mm": POUR_STEP, "pour_rects_mm": sorted(rects),
            "pour_share_of_window": round(float(m.mean()), 3), "gnd_vias_in_window": vias,
            "pour_cells_cleared_at_feeds": cleared,
            "outer_copper_mm": round(float(b.cu_thickness.get("F.Cu") or 0.0), 4)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="compare with the committed file, never write")
    a = ap.parse_args()
    res = extract()
    text = json.dumps(res, indent=1, sort_keys=True) + "\n"
    if a.check:
        ok = OUT.exists() and OUT.read_text() == text
        print("coupler_geometry.json is current" if ok else "coupler_geometry.json is missing or stale")
        return 0 if ok else 1
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}: L2 under the copper {res['l2_covered_share_under_copper']:.0%} covered, "
          f"nearest F.Cu ground {res['fcu_ground_nearest_mm']} mm, tracks {json.dumps(res['tracks_at_pads'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
