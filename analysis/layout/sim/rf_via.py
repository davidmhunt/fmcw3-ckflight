"""LAY-03: openEMS run of each distinct RF via on the board (the `RF_via` footprints F1, F2 on /LO, and any
board via on an RF net).

    ./run uv run python analysis/layout/sim/rf_via.py --plan      # tools image: geometry -> job file
    ./run --sim python3 analysis/layout/sim/rf_via.py --run       # sim image: run what is not stored

What is modelled, per via (geometry from the board file through `models/extract.py`, see `common.py` for the
rules every run shares):
  - the signal via as drawn: plated barrel (the drill diameter) through the whole board and its pad on all
    six layers (the footprint keeps unused inner pads, `remove_unused_layers no`);
  - every copper layer in a 5 x 5 mm window around it: the antipads in the planes, the outer-layer ground
    around the pads and tracks, the footprint's two ground holes beside it and the board's ground vias in the
    window as barrels through the board;
  - the track on each outer layer as a straight line of its own width leaving the via in the direction the
    board's first segment leaves it, carried on to a microstrip port over that layer's reference plane;
    port 1 on F.Cu, port 2 on B.Cu.
S11 against each port line's impedance (from its plain-line check, the same reference on both meshes) is the
reflection of the via itself; against 50 ohm it adds the two lines' own mismatch at the ports. The power not accounted for by S11 and S21 is what the via leaks into the
cavities between the planes and into the air.
"""
from __future__ import annotations

import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis.layout.sim import common as C  # noqa: E402

KIND = "rf_via"
HALF = 2.5            # mm, half-width of the window around the via
GAP_SPAN = (0.15, 0.65)   # mm beyond the via pad where each track's same-layer gap is measured
# the answer on the finer mesh, checked against the fine one: between fine and coarse F2's |S11| moved by 0.056
# against one fixed reference, nearly three times the 0.02 the mesh check allows
LEVELS = ("finer", "fine")
REFINE = 0.6         # mm, half-width of the square around the via meshed at half the window's cell
VIEW = "line"       # the S-matrix view that answers LAY-03 for a via (common.views)
VIEW_MEANING = ("each port at its track's impedance from the plain-line check: the reflection and loss of the "
                "via itself (the two tracks' own match to 50 ohm is LAY-02's)")


def vias(board: EX.Board) -> list[dict]:
    """RF vias: footprints named RF_via (their signal hole), and board vias on an RF net (`models/lines.py`)."""
    out = []
    for ref, fp in sorted(board.footprints.items()):
        if fp.name.lower() == "rf_via":
            sig = next(p for p in fp.pads if p.net and p.net != "GND" and p.drill)
            out.append({"id": ref, "at": sig.at, "drill": sig.drill, "pad": max(sig.size), "net": sig.net,
                        "inner_pads": True})
    from analysis.layout.models import lines as LN   # yaml: tools image only

    nets = LN.rf_nets(board)
    for i, v in enumerate(board.vias):
        if v.net in nets:
            out.append({"id": f"via{i}", "at": v.at, "drill": v.drill, "pad": v.size, "net": v.net,
                        "inner_pads": False})
    return out


def _snap(d: tuple[float, float]) -> tuple[str, int, float]:
    """Local direction (du, dv) -> axis ("u" or "v"), sign, and the angle it is off that axis (degrees)."""
    ang = math.degrees(math.atan2(d[1], d[0]))
    k = int(round(ang / 90.0)) % 4
    axis, sign = [("u", 1), ("v", 1), ("u", -1), ("v", -1)][k]
    return axis, sign, round(abs((ang - 90.0 * round(ang / 90.0) + 180) % 360 - 180), 2)


def _seg_dist(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    s = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - s * dx, p[1] - a[1] - s * dy)


def _clearance(board: EX.Board, layer: str, c, reach: float) -> float | None:
    """Distance from board point c to the nearest edge of a filled zone on `layer` within `reach` mm (the
    antipad's radius); 0 if c lies in a fill, None if there is none."""
    polys = []
    for z in board.zones:
        if not z.keepout:
            for p in z.filled.get(layer, []):
                x0, y0, x1, y1 = C._bbox(p)
                if x0 - reach <= c[0] <= x1 + reach and y0 - reach <= c[1] <= y1 + reach:
                    polys.append(p)
    best = None
    for poly in polys:
        inside = False
        n = len(poly)
        for i in range(n):
            (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
            if (y1 <= c[1]) != (y2 <= c[1]) and c[0] < x1 + (c[1] - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
        if inside:
            return 0.0
        d = min(_seg_dist(c, poly[i], poly[(i + 1) % n]) for i in range(n))
        if d <= reach and (best is None or d < best):
            best = d
    return best


def geometry(board: EX.Board, via: dict) -> dict:
    fr = C.Frame(via["at"], "+x")
    win = (-HALF, HALF, -HALF, HALF)
    rs = C.raster(board, fr, win)
    uc, vc = rs["_grid"]["u"], rs["_grid"]["v"]
    step = C.RASTER
    r_pad, r_drill = via["pad"] / 2, via["drill"] / 2

    tracks = []
    for ly in ("F.Cu", "B.Cu"):
        cand = []
        for t in board.tracks:
            if t.net != via["net"] or t.layer != ly:
                continue
            for a, b in ((t.start, t.end), (t.end, t.start)):
                if math.dist(a, via["at"]) <= r_pad:
                    cand.append((t.length, t, a, b))
                    break
        if not cand:
            continue
        _, t, a, b = max(cand, key=lambda c: c[0])
        if t.kind == "arc" and t.mid is not None:
            b = t.mid                                    # an arc: leave toward its midpoint
        du, dv = fr.dir_local((b[0] - a[0], b[1] - a[1]))
        axis, sign, off = _snap((du, dv))
        tracks.append({"layer": ly, "width": t.width, "axis": axis, "sign": sign, "off_axis_deg": off,
                       "first_piece_mm": C._r(t.length), "kind": t.kind})
    if len(tracks) != 2:
        raise ValueError(f"{via['id']}: needs one track on F.Cu and one on B.Cu, found {len(tracks)}")

    def along(tr):
        """(coordinate along the track, transverse coordinate) of every cell, as 2D arrays [nu, nv]."""
        U, V = np.meshgrid(uc, vc, indexing="ij")
        return (U, V) if tr["axis"] == "u" else (V, U)

    cleared = {}
    for tr in tracks:
        ly = tr["layer"]
        m = rs[ly]["gnd"] | rs[ly]["other"]
        A, T = along(tr)
        A = A * tr["sign"]
        gp, gm = [], []
        line_pos = uc if tr["axis"] == "u" else vc
        for j, s in enumerate(line_pos * tr["sign"]):
            if r_pad + GAP_SPAN[0] <= s <= r_pad + GAP_SPAN[1]:
                col = m[j, :] if tr["axis"] == "u" else m[:, j]
                tc = vc if tr["axis"] == "u" else uc
                a, b = C.free_run(col, tc, 0.0, tr["width"] / 2)
                if a is not None:
                    gp.append(a)
                if b is not None:
                    gm.append(b)
        g_p = C._r(max(step, float(np.median(gp)))) if gp else C._r(HALF)
        g_m = C._r(max(step, float(np.median(gm)))) if gm else C._r(HALF)
        g_c = min(g_p, g_m)
        sel = (A > 0) & (np.abs(T) < tr["width"] / 2 + g_c)
        n = 0
        for k in ("gnd", "other"):
            n += int((rs[ly][k] & sel).sum())
            rs[ly][k][sel] = False
        cleared[ly] = n
        tr["gap_mm"] = {"plus": g_p, "minus": g_m, "cleared_to": g_c}

    # inner planes: the antipad as the exact circle it is in the fill (its radius is the distance from the via
    # centre to the nearest copper edge), not as the raster's staircase. The staircase cells are filled back and
    # the circle cut by a hole of higher priority than the plane (common.build).
    U, V = np.meshgrid(uc, vc, indexing="ij")
    R = np.hypot(U, V)
    # GND copper that is not a fill (the footprint's return pads, vias) reaching into the circle is drawn over
    # the hole again, as its own polygon.
    holes, antipad_exact, patches = [], {}, []
    for ly in C.COPPER[1:-1]:
        r_ap = _clearance(board, ly, via["at"], HALF)
        antipad_exact[ly] = None if r_ap is None else C._r(r_ap)
        if r_ap is None or r_ap <= r_pad:
            continue
        ring = (R < r_ap + step) & ~(rs[ly]["gnd"] | rs[ly]["other"])
        rs[ly]["gnd"][ring] = True
        holes.append({"layer": ly, "u": 0.0, "v": 0.0, "r": C._r(r_ap)})
        box = (via["at"][0] - r_ap, via["at"][1] - r_ap, via["at"][0] + r_ap, via["at"][1] + r_ap)
        for poly in C.layer_polygons(board, ly, box)["gnd"]:
            if any(math.dist(q, via["at"]) < r_ap for q in poly) or min(
                    _seg_dist(via["at"], poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))) < r_ap:
                if any(z.filled.get(ly) and poly in z.filled[ly] for z in board.zones):
                    continue
                patches.append({"layer": ly, "points": [[C._r(x) for x in fr.local(q)] for q in poly]})

    layers = {ly: C.rects(rs[ly]["gnd"] | rs[ly]["other"], win) for ly in C.COPPER}
    other_cells = {ly: int(rs[ly]["other"].sum()) for ly in C.COPPER if rs[ly]["other"].any()}

    barrels, dropped = [], []
    for b in C.ground_barrels(board, fr, win):
        bad = math.hypot(b["u"], b["v"]) < r_pad + b["r"] + 0.05
        for tr in tracks:
            a, t = (b["u"], b["v"]) if tr["axis"] == "u" else (b["v"], b["u"])
            if a * tr["sign"] > 0 and abs(t) < tr["width"] / 2 + tr["gap_mm"]["cleared_to"] + b["r"]:
                bad = True
        (dropped if bad else barrels).append(b)

    # antipad per layer: inner layers exact (above); outer layers the copper-free radius around the via on the
    # raster (smallest over 16 directions: the clearance there joins the track's channel)
    antipad = dict(antipad_exact)
    for ly in ("F.Cu", "B.Cu"):
        m = rs[ly]["gnd"] | rs[ly]["other"]
        rmin = None
        for th in np.linspace(0, 2 * math.pi, 16, endpoint=False):
            for rr in np.arange(r_drill, HALF, step / 2):
                i = int((rr * math.cos(th) - win[0]) / step)
                k = int((rr * math.sin(th) - win[2]) / step)
                if 0 <= i < len(uc) and 0 <= k < len(vc) and m[i, k]:
                    rmin = rr if rmin is None else min(rmin, rr)
                    break
        antipad[ly] = None if rmin is None else C._r(rmin)

    ports, boxes = [], []
    for tr in tracks:
        hw = tr["width"] / 2
        edge = HALF * tr["sign"]
        # reference: first copper below (F.Cu) or above (B.Cu) at the window edge on the line
        if tr["axis"] == "u":
            i, k = (len(uc) - 1 if tr["sign"] > 0 else 0), int(np.argmin(np.abs(vc)))
        else:
            i, k = int(np.argmin(np.abs(uc))), (len(vc) - 1 if tr["sign"] > 0 else 0)
        ref = C.first_metal_below(rs, tr["layer"], i, k)
        ports.append({"layer": tr["layer"], "ref_layer": ref, "axis": tr["axis"], "width": tr["width"],
                      "centre": 0.0, "start": C._r(edge + tr["sign"] * (C.PORT_GAP + C.PORT_LEN)),
                      "stop": C._r(edge + tr["sign"] * C.PORT_GAP)})
        far = 1e3 * tr["sign"]
        a0, a1 = sorted((0.0, far))
        if tr["axis"] == "u":
            boxes.append({"layer": tr["layer"], "u0": a0, "u1": a1, "v0": C._r(-hw), "v1": C._r(hw)})
        else:
            boxes.append({"layer": tr["layer"], "u0": C._r(-hw), "u1": C._r(hw), "v0": a0, "v1": a1})
    pad_layers = C.COPPER if via["inner_pads"] else ["F.Cu", "B.Cu"]
    keys_u = {C._r(s * x) for s in (1, -1) for x in (r_drill, r_pad, *[h["r"] for h in holes])}
    keys_v = set(keys_u)
    for tr in tracks:
        tgt = keys_v if tr["axis"] == "u" else keys_u
        tgt |= {C._r(s * tr["width"] / 2) for s in (1, -1)}
    others = sorted({f"{p.ref}.{p.number}" for p in board.pads if p.net and p.net != "GND"
                     and math.dist(p.at, via["at"]) > 1e-3
                     and (lambda q: win[0] <= q[0] <= win[1] and win[2] <= q[1] <= win[3])(fr.local(p.at))})
    return {
        "window": list(win),
        "layers": layers,
        "ground_barrels": [{k: b[k] for k in ("u", "v", "r")} for b in barrels],
        "signal": {"boxes": boxes,
                   "discs": [{"layer": ly, "u": 0.0, "v": 0.0, "r": C._r(r_pad)} for ly in pad_layers],
                   "barrels": [{"u": 0.0, "v": 0.0, "r": C._r(r_drill)}]},
        "holes": holes,
        "patches": patches,
        "mesh_keys": {"u": sorted(keys_u), "v": sorted(keys_v)},
        # the via, its pads and the antipad rings (0.15 to 0.2 mm wide) on half the window's cell
        "mesh_refine": {"box": [C._r(-REFINE), C._r(REFINE), C._r(-REFINE), C._r(REFINE)], "factor": 0.5},
        "ports": ports,
        "_info": {
            "id": via["id"], "net": via["net"], "frame": {"centre_board_mm": [C._r(x) for x in via["at"]],
                                                          "u_axis": "+x (board x)", "v_axis": "+y (board y, down)"},
            "drill_mm": via["drill"], "pad_mm": via["pad"], "tracks": tracks, "antipad_radius_mm": antipad,
            "cells_cleared": cleared, "other_net_zone_cells": other_cells,
            "ground_barrels": len(barrels), "ground_barrels_dropped": dropped, "not_modelled_pads": others,
        },
    }


def params_for(geom: dict, which: str, st: dict) -> dict:
    return C.base_params(KIND, geom, geom["ports"], which, st)


def structures(board: EX.Board | None = None) -> list[dict]:
    """Distinct RF vias: [{rep, members, geometry}] (members share the modelled geometry exactly)."""
    import json

    board = board or EX.read_board()
    groups: list[dict] = []
    for via in vias(board):
        geo = geometry(board, via)
        sig = json.dumps({k: v for k, v in geo.items() if not k.startswith("_")}, sort_keys=True)
        for gr in groups:
            if gr["_sig"] == sig:
                gr["members"].append(via["id"])
                gr["infos"][via["id"]] = geo["_info"]
                break
        else:
            groups.append({"rep": via["id"], "members": [via["id"]], "geometry": geo,
                           "infos": {via["id"]: geo["_info"]}, "_sig": sig})
    for gr in groups:
        del gr["_sig"]
    return groups


def plan() -> list[dict]:
    return C.plan_jobs(KIND, structures(), params_for, LEVELS)


def results() -> dict:
    """For the domain build: every distinct RF via with its fine and coarse result (or why there is none)."""
    out = C.collect(KIND, structures(), params_for, VIEW, LEVELS)
    out["model"] = C.model_notes() + [
        "port 1 is the F.Cu track, port 2 the B.Cu track; the tracks are carried on straight past the board's "
        "first bend, so parts on them (for example the balun pad 1 mm from F1) are not modelled"]
    out["view_meaning"] = VIEW_MEANING
    return out


if __name__ == "__main__":
    sys.exit(C.cli(KIND, plan))
