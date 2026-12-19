#!/usr/bin/env python3
"""RFC-04: openEMS model of the printed 15 dB coupler Z1 (`brd-04` step 3), four ports, 5.4 to 6.1 GHz.

    ./run uv run python analysis/rf_chain/sim/coupler_z1.py --plan        # tools image: board + stackup -> job file (build/em_jobs)
    ./run --sim python3 analysis/rf_chain/sim/coupler_z1.py --run         # sim image: run what is not cached (hours of wall time)
    ./run uv run python analysis/rf_chain/sim/coupler_z1.py --show        # print the cached result and the LO level cases

Geometry is read from the board file (read-only) and `analysis/_shared/stackup.yaml`:
  - the footprint `Directional_Coupler_15dB_0.169mm_v2` of Z1: two F.Cu polygons (the main line, 0.169 mm wide, 7.92 mm long; the
    coupled line, 0.17 mm wide with a leg at each end), the gap between them 0.14 mm, and its four pads;
  - the ports are idealised: each pad's line carried straight on, at the pad's own width, from the line's end to the window edge and
    on through the port (ports 1 and 2 along -x and +x, ports 3 and 4 along +y out of the coupled line's legs);
  - copper as drawn: F.Cu 35 um thick (the stackup's 1 oz), the inner and bottom layers as zero-thickness sheets;
  - ground as drawn where it matters: the F.Cu zone fills inside the window and the In1.Cu fill under it (the reference plane of the
    coupler and of all four port lines, taken as a solid plane out to the domain edge where the board's In1 is solid under the lines; port 2's launch cutout is idealised away),
    plus the GND vias in the window joined F.Cu to In1.Cu. Deeper layers (In2 to B.Cu) are not modelled: they sit 0.65 mm or more
    below the reference plane and only create trapped parallel-plate cavities that never decay in a window this small;
  - solder mask: er 3.8, 0.0305 mm over the substrate (so over the gap) and 0.0152 mm over the copper tops, from stackup.yaml. The
    footprint draws a mask opening on the four pads only, so the lines and the gap are covered; the pad openings are not modelled;
  - dielectrics lossless (loss tangent not set: the line loss is `layout`'s), copper a perfect conductor, absorbing boundaries (PML_8, the port lines run on into them).
Port impedance (review round 3): openEMS's MSL port reads the current with a zero-height loop at the strip's underside, which misses the
top-surface current of a 0.035 mm strip, so Z_ref read about 80 ohm for a line of about 52 ohm (2D check: 51.9 ohm with mask, 55.7 without; layout.yaml
49.7 to 52.3). `_enclose_strip` gives each port current probes that span the whole strip thickness; the lines now read 49 to 53 ohm.
Ports 1 to 4 are the footprint's pads: 1 input (PA), 2 through (SMA U15), 3 coupled (to U3, the LO path), 4 isolated (R17 49.9 ohm).

Three meshes (coarse 0.07, fine 0.047, finest 0.035 mm) show whether the result has settled (`settled()`). The domain build reads
`sim/em/coupler_z1_{coarse,fine,finest}.json` and uses the finest cached (`best()`).
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared.sim.rf import em as EM  # noqa: E402

KIND = "coupler_z1"
RESULTS = HERE / "em"
JOBS = ROOT / "analysis" / "rf_chain" / "build" / "em_jobs"
WORK = ROOT / "analysis" / "rf_chain" / "build" / "em_work"
RUNNER = "rfc04-runner-1"
FREQ = {"start_hz": 5.4e9, "stop_hz": 6.1e9, "points": 15}
BAND_GHZ = (5.6, 5.9)
EXCITE = {"f0_hz": 5.75e9, "fc_hz": 2.0e9}      # 3.75 to 7.75 GHz at -20 dB; DC content about 100 dB down
END_CRITERIA = 1e-5
MAX_TIMESTEPS = 200_000
STEP = 0.05                                    # mm, copper raster
WIN = (-5.4, 5.2, -1.4, 1.6)                    # x0, x1, y0, y1 in the footprint's frame (mm, y down as in the board file)
PORT_LEN, PORT_GAP, FEED_SHIFT, MEAS_SHIFT = 5.0, 1.0, 0.3, 3.5
MESH = {"fine": {"detail_mm": 0.047, "prepreg_cells": 4, "core_cells": 6, "axis_cap_mm": 0.27, "cells_per_wavelength": 15},
        "finest": {"detail_mm": 0.035, "prepreg_cells": 6, "core_cells": 8, "axis_cap_mm": 0.2, "cells_per_wavelength": 20},
        "coarse": {"detail_mm": 0.07, "prepreg_cells": 3, "core_cells": 4, "axis_cap_mm": 0.4, "cells_per_wavelength": 10}}
KEEPOUT_MM = 0.3                                # pour clearance round the idealised port lines
COPPER = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]
JLC = {"F.Cu": "L1", "In1.Cu": "L2", "In2.Cu": "L3", "In3.Cu": "L4", "In4.Cu": "L5", "B.Cu": "L6"}
Z0 = 50.0
COUPLER_REF = "Z1"


def _r(x, n=4):
    return float(round(float(x), n))


# ============================================================================ plan (tools image)
def _stack():
    st = EM.load_stackup()
    lays = {l["name"]: l for l in EM.layer_z(st)}
    sheets = {}
    for b, j in JLC.items():
        l = lays[j]
        sheets[b] = l["z_bot_mm"] if b == "F.Cu" else (l["z_top_mm"] if b == "B.Cu" else 0.5 * (l["z_top_mm"] + l["z_bot_mm"]))
    names = [l["name"] for l in EM.layer_z(st)]
    slabs = []
    for a, b in zip(COPPER, COPPER[1:]):
        between = [l for l in EM.layer_z(st)[names.index(JLC[a]) + 1:names.index(JLC[b])] if l["kind"] == "dielectric"]
        slabs.append({"top": a, "bottom": b, "z_top": _r(sheets[a]), "z_bot": _r(sheets[b]), "er": float(between[0]["er"]),
                      "kind": "prepreg" if between[0]["thickness_mm"] < 0.2 else "core"})
    mask = st["solder_mask"]
    return {"sheets": {k: _r(v) for k, v in sheets.items()}, "slabs": slabs, "er_max": max(s["er"] for s in slabs),
            "cu_top_mm": _r(lays["L1"]["z_top_mm"]), "cu_bot_mm": _r(lays["L1"]["z_bot_mm"]),
            "mask": {"er": float(mask["er"]), "above_substrate_mm": float(mask["above_substrate_mm"]),
                     "above_trace_mm": float(mask["above_trace_mm"])}, "stackup_id": st["stackup_id"]}


def _scanfill(polys, xs, ys):
    out = np.zeros((len(ys), len(xs)), bool)
    for poly in polys:
        a = np.asarray(poly, float)
        b = np.roll(a, -1, axis=0)
        ax, ay, bx, by = a[:, 0], a[:, 1], b[:, 0], b[:, 1]
        for j in np.nonzero((ys >= ay.min()) & (ys <= ay.max()))[0]:
            y = ys[j]
            span = (ay <= y) != (by <= y)
            if not span.any():
                continue
            xi = np.sort(ax[span] + (y - ay[span]) * (bx[span] - ax[span]) / (by[span] - ay[span]))
            d = np.zeros(len(xs) + 1, int)
            np.add.at(d, np.searchsorted(xs, xi[0::2]), 1)
            np.add.at(d, np.searchsorted(xs, xi[1::2], side="right"), -1)
            out[j] |= np.cumsum(d)[:-1] > 0
    return out


def _rects(mask, x0, y0):
    """Greedy rectangles of a bool [ny, nx] mask: runs along x, rows with the same run merged."""
    runs = {}
    out = []
    for j in range(mask.shape[0] + 1):
        row = []
        if j < mask.shape[0]:
            m = np.concatenate([[0], mask[j].astype(int), [0]])
            d = np.diff(m)
            row = list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))
        cur = {}
        for a, b in row:
            cur[(a, b)] = runs.pop((a, b), j)
        for (a, b), j0 in runs.items():
            out.append([_r(x0 + a * STEP), _r(x0 + b * STEP), _r(y0 + j0 * STEP), _r(y0 + j * STEP)])
        runs = cur
    return out


def geometry():
    from analysis._shared import board_geometry as BD

    tree = BD.parse(BD.PCB.read_text())
    fp = next(f for f in BD._kids(tree, "footprint") if any(p[1] == "Reference" and p[2] == COUPLER_REF for p in BD._kids(f, "property")))
    at = BD._kid(fp, "at")
    cx, cy = float(at[1]), float(at[2])
    assert len(at) == 3 or float(at[3]) == 0.0, "the footprint is placed at an angle; the frame here is the footprint's own"
    polys = []
    for p in BD._kids(fp, "fp_poly"):
        if BD._kid(p, "layer")[1] == "F.Cu":
            polys.append([[_r(float(c[1])), _r(float(c[2]))] for c in BD._kids(BD._kid(p, "pts"), "xy")])
    pads = {}
    for p in BD._kids(fp, "pad"):
        a, s = BD._kid(p, "at"), BD._kid(p, "size")
        pads[p[1]] = {"at": [float(a[1]), float(a[2])], "angle": float(a[3]) if len(a) > 3 else 0.0, "size": [float(s[1]), float(s[2])],
                      "net": BD._kid(p, "net")[1]}
    x0, x1, y0, y1 = WIN
    nx, ny = int(round((x1 - x0) / STEP)), int(round((y1 - y0) / STEP))
    xs, ys = x0 + (np.arange(nx) + 0.5) * STEP, y0 + (np.arange(ny) + 0.5) * STEP
    board = BD.read()
    layers = {}
    for ly in ("In1.Cu",):
        shifted = [[(px - cx, py - cy) for px, py in poly] for poly in board.fills.get(ly, [])
                   if min(p[0] for p in poly) <= cx + x1 and max(p[0] for p in poly) >= cx + x0
                   and min(p[1] for p in poly) <= cy + y1 and max(p[1] for p in poly) >= cy + y0]
        layers[ly] = _rects(_scanfill(shifted, xs, ys), x0, y0)
    f_shift = [[(px - cx, py - cy) for px, py in poly] for poly in board.fills.get("F.Cu", [])
               if min(p[0] for p in poly) <= cx + x1 and max(p[0] for p in poly) >= cx + x0
               and min(p[1] for p in poly) <= cy + y1 and max(p[1] for p in poly) >= cy + y0]
    fmask = _scanfill(f_shift, xs, ys)
    vias = []
    for v in BD._kids(tree, "via"):
        a = BD._kid(v, "at")
        vx, vy = float(a[1]) - cx, float(a[2]) - cy
        if x0 - 0.3 <= vx <= x1 + 0.3 and y0 - 0.3 <= vy <= y1 + 0.3 and BD._kid(v, "net") and BD._kid(v, "net")[1] == "GND":
            vias.append({"x": _r(vx), "y": _r(vy), "r": _r(float(BD._kid(v, "size")[1]) / 2)})
    # which plane each port line is referenced to: the first sheet below F.Cu that has copper under the line at the window edge
    def under(px, py):
        return "In1.Cu"
    p1, p2, p3, p4 = pads["1"], pads["2"], pads["3"], pads["4"]
    main_w = _r(0.369 - 0.2)
    ports = [
        {"n": 1, "axis": "x", "dir": -1, "width": main_w, "centre": -0.2845, "from": -4.07},
        {"n": 2, "axis": "x", "dir": 1, "width": main_w, "centre": -0.2845, "from": 3.85},
        {"n": 3, "axis": "y", "dir": 1, "width": _r(p3["size"][0]), "centre": p3["at"][0], "from": 0.34},
        {"n": 4, "axis": "y", "dir": 1, "width": _r(p4["size"][0]), "centre": p4["at"][0], "from": 0.34},
    ]
    # the port lines are idealised straight on from the pads, so the pour is cleared KEEPOUT_MM round them (the real traces leave
    # differently and the drawn pour reaches the idealised line, which would short it to ground; the left of the window is such a case)
    for p in ports:
        w2, c = p["width"] / 2 + KEEPOUT_MM, p["centre"]
        a, b = sorted([p["from"] - 0.0, (x0 if p["dir"] < 0 else x1) if p["axis"] == "x" else y1])
        if p["axis"] == "x":
            fmask[np.ix_((ys >= c - w2) & (ys <= c + w2), (xs >= a) & (xs <= b))] = False
        else:
            fmask[np.ix_((ys >= a) & (ys <= b), (xs >= c - w2) & (xs <= c + w2))] = False
    layers["F.Cu"] = _rects(fmask, x0, y0)
    for p in ports:
        edge = (x0 if p["dir"] < 0 else x1) if p["axis"] == "x" else y1
        px, py = ((edge, p["centre"]) if p["axis"] == "x" else (p["centre"], edge))
        p["ref_layer"] = under(px, py)
        p["in1_solid_at_edge"] = any(a <= px <= b and c <= py <= d for a, b, c, d in layers["In1.Cu"])
        p["window_edge"] = _r(edge)
        outer = edge + p["dir"] * (PORT_GAP + PORT_LEN)
        inner = edge + p["dir"] * PORT_GAP
        p["start"], p["stop"] = _r(outer), _r(inner)
    return {"window": list(WIN), "footprint_at_board_mm": [cx, cy], "polys": polys, "pads": pads, "layers": layers,
            "gnd_vias": vias, "ports": ports,
            "statement": {"copper_thickness_mm": "F.Cu 0.035 (1 oz, stackup.yaml); inner and B.Cu zero thickness",
                          "mask_over_the_gap": "covered, er 3.8, 0.0305 mm over the substrate and 0.0152 mm over the copper tops (stackup.yaml); "
                                               "the footprint draws mask openings on its four pads only; pad openings not modelled",
                          "ground_pour": "F.Cu zone fill as drawn inside the window, cleared %.1f mm round the idealised port lines (the drawn pour reaches them);" % KEEPOUT_MM + " In1.Cu is the reference plane, solid out to the domain edge (the board's In1 fill is solid under the coupler and ports 1, 3, 4; it has a cutout beyond x=4.6 mm under the port-2 line, the SMA launch, which is idealised here as solid In1, the port line being de-embedded to the pad); In2 to B.Cu not modelled (trapped-cavity artefact, see header); %d GND via barrels F.Cu to In1.Cu" % len(vias)}}


def params_for(g, st, which):
    m = dict(MESH[which])
    lam = 299792458.0 / 6.5e9 / math.sqrt(st["er_max"]) * 1e3
    m["cap_mm"] = _r(min(lam / m["cells_per_wavelength"], 1.5 * m["axis_cap_mm"]))
    m["air_mm"] = _r(2.0 + 8 * m["axis_cap_mm"])
    m["name"] = which
    x0, x1, y0, y1 = g["window"]
    margin = PORT_GAP + PORT_LEN + 8 * m["axis_cap_mm"] + 0.5
    side = 2.0 + 8 * m["axis_cap_mm"]
    zt, zb = st["sheets"]["F.Cu"] + 0.035, st["sheets"]["In1.Cu"]
    domain = [x0 - margin, x1 + margin, y0 - side, y1 + margin, _r(zb - 0.3 - 8 * m["axis_cap_mm"]), _r(zt + m["air_mm"])]
    return {"kind": KIND, "runner": RUNNER, "geometry": g, "stack": st, "mesh": m, "domain": domain, "freq": FREQ, "excite": EXCITE,
            "end_criteria": END_CRITERIA, "max_timesteps": MAX_TIMESTEPS, "boundary": ["PML_8"] * 6,
            "port": {"feed_shift_mm": FEED_SHIFT, "meas_shift_mm": MEAS_SHIFT, "z0_ohm": Z0, "current_loop": "strip_thickness"}}


def plan():
    g, st = geometry(), _stack()
    jobs = [{"name": f"{KIND}_{w}", "mesh": w, "params": params_for(g, st, w)} for w in ("coarse", "fine", "finest")]
    JOBS.mkdir(parents=True, exist_ok=True)
    (JOBS / f"{KIND}.json").write_text(json.dumps(jobs))
    for j in jobs:
        hit = EM.read_cached(RESULTS, j["name"], j["params"]) is not None
        print(f"{j['name']}: domain {[round(x, 2) for x in j['params']['domain']]} mm, cached={hit}")
    return 0


# ============================================================================ run (sim image: no yaml)
def _merge(lists, tol):
    pts = sorted(float(x) for lst in lists for x in lst)
    out = []
    for x in pts:
        if not out or x - out[-1] > tol:
            out.append(x)
    return np.array(out)


def build(params, excite):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS

    g, st, m = params["geometry"], params["stack"], params["mesh"]
    X0, X1, Y0, Y1, Zlo, Zhi = params["domain"]
    zs = st["sheets"]
    fdtd = openEMS(NrTS=params["max_timesteps"], EndCriteria=params["end_criteria"])
    fdtd.SetGaussExcite(params["excite"]["f0_hz"], params["excite"]["fc_hz"])
    fdtd.SetBoundaryCond(params["boundary"])
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    grid = csx.GetGrid()
    grid.SetDeltaUnit(1e-3)
    slabs = [s for s in st["slabs"] if s["top"] == "F.Cu"]          # F.Cu to In1.Cu only; In1 is the reference plane
    for s in slabs:
        csx.AddMaterial(f"d_{s['top']}", epsilon=s["er"]).AddBox([X0, Y0, s["z_bot"]], [X1, Y1, s["z_top"]], priority=1)
    z_sub, cu = zs["F.Cu"], st["cu_top_mm"]
    mk = st["mask"]
    maskm = csx.AddMaterial("mask", epsilon=mk["er"])
    wx0, wx1, wy0, wy1 = g["window"]
    maskm.AddBox([wx0, wy0, z_sub], [wx1, wy1, z_sub + mk["above_substrate_mm"]], priority=2)
    pec = csx.AddMetal("pec")
    eps = 1e-6
    ports_by_side = {}
    for p in g["ports"]:
        ports_by_side[(p["axis"], p["dir"])] = ports_by_side.get((p["axis"], p["dir"]), []) + [p]
    # planes: every layer's fill rectangles; those touching the window edge run on out to the domain edge unless a port line leaves there
    pec.AddBox([X0, Y0, zs["In1.Cu"]], [X1, Y1, zs["In1.Cu"]], priority=5)      # the reference plane, solid
    for ly, rr in g["layers"].items():
        if ly != "F.Cu":
            continue
        z = zs[ly]
        for a0, a1, b0, b1 in rr:
            if ly == "F.Cu":
                pec.AddBox([a0, b0, z_sub], [a1, b1, cu], priority=5)
            else:
                pec.AddBox([a0, b0, z], [a1, b1, z], priority=5)
    for v in g["gnd_vias"]:
        pec.AddCylinder([v["x"], v["y"], zs["In1.Cu"]], [v["x"], v["y"], z_sub], v["r"], priority=10)
    for poly in g["polys"]:
        pts = np.asarray(poly, float).T
        # extruded polygon: AddLinPoly(points[2,N], normal_dir, elevation, length)
        pec.AddLinPoly(pts, 2, z_sub, cu - z_sub, priority=10)
    traces = []
    for p in g["ports"]:                       # the idealised feed: from the line's end to the port, and the port strip itself
        w, c = p["width"], p["centre"]
        # the line runs on through the port to the domain edge (into the PML), which is what absorbs the wave: the ports are not terminated
        end = {("x", -1): X0, ("x", 1): X1, ("y", 1): Y1}[(p["axis"], p["dir"])]
        if p["axis"] == "x":
            a, b = sorted([p["from"], end])
            pec.AddBox([a, c - w / 2, z_sub], [b, c + w / 2, cu], priority=10)
            traces.append(sorted([p["from"], p["start"]]) + [c - w / 2, c + w / 2])
        else:
            a, b = sorted([p["from"], end])
            pec.AddBox([c - w / 2, a, z_sub], [c + w / 2, b, cu], priority=10)
            traces.append([c - w / 2, c + w / 2] + sorted([p["from"], p["start"]]))
    top = csx.AddMaterial("mask_top", epsilon=mk["er"])
    for poly in g["polys"]:
        xs_, ys_ = zip(*poly)
        top.AddBox([min(xs_), min(ys_), cu], [max(xs_), max(ys_), cu + mk["above_trace_mm"]], priority=2)
    for a0, a1, b0, b1 in traces:
        if a1 - a0 > 0 and b1 - b0 > 0:
            top.AddBox([a0, b0, cu], [a1, b1, cu + mk["above_trace_mm"]], priority=2)
    # ---- mesh
    det, tol = m["detail_mm"], 0.4 * m["detail_mm"]
    keys = {"x": [X0, X1, wx0, wx1], "y": [Y0, Y1, wy0, wy1]}
    third = {"x": [], "y": []}
    for poly in g["polys"]:
        for px, py in poly:
            keys["x"].append(px)
            keys["y"].append(py)
    for p in g["ports"]:
        a, t = p["axis"], ("y" if p["axis"] == "x" else "x")
        keys[a] += [p["start"], p["stop"]]
        for s in (1, -1):
            e = p["centre"] + s * p["width"] / 2
            keys[t].append(e)
            third[t] += [e - s * det / 3, e + s * 2 * det / 3]
    port_axes = {p["axis"] for p in g["ports"]}
    for ax, lo, hi in (("x", X0, X1), ("y", Y0, Y1)):
        w0, w1 = (wx0, wx1) if ax == "x" else (wy0, wy1)
        lines = _merge([[lo, hi], third[ax], keys[ax], np.arange(w0, w1 + det / 2, det)], tol)
        grid.AddLine(ax, lines)
        grid.SmoothMeshLines(ax, m["axis_cap_mm"] if ax in port_axes else m["cap_mm"], 1.4)
    zl = [Zlo, Zhi, cu, z_sub, cu + mk["above_trace_mm"]]
    for s in slabs:
        n = m["prepreg_cells"] if s["kind"] == "prepreg" else m["core_cells"]
        zl += list(np.linspace(s["z_bot"], s["z_top"], n + 1))
    grid.AddLine("z", _merge([zl], 1e-4))
    grid.SmoothMeshLines("z", m["cap_mm"], 1.4)
    ports = []
    for p in g["ports"]:
        hw, c = p["width"] / 2, p["centre"]
        zref = zs[p["ref_layer"]]
        if p["axis"] == "x":
            start, stop, prop = [p["start"], c - hw, z_sub], [p["stop"], c + hw, zref], "x"
        else:
            start, stop, prop = [c - hw, p["start"], z_sub], [c + hw, p["stop"], zref], "y"
        port = fdtd.AddMSLPort(p["n"], pec, start, stop, prop, "z", excite=1 if p["n"] == excite else 0,
                               FeedShift=params["port"]["feed_shift_mm"], MeasPlaneShift=params["port"]["meas_shift_mm"], priority=20)
        if params["port"].get("current_loop") == "strip_thickness":
            _enclose_strip(csx, grid, port, p, z_sub, cu)
        ports.append(port)
    return fdtd, csx, ports


def _enclose_strip(csx, grid, port, p, z_lo, z_hi):
    """Replace the port's current probes by ones that enclose the whole 0.035 mm strip.

    openEMS's MSL port measures the current with a box of zero height at the port's start height (the substrate top here), so its
    H-field loop closes through the middle of the copper cell: it counts the current on the strip's underside only and misses the top
    surface. With a strip of finite thickness the measured I is too small, so Z_ref = V/I and every S renormalised to it come out wrong
    (about 80 ohm for a line of about 52 ohm). The probes here have the same positions, weight and normal as the port's own, but span
    the strip's full thickness, so the loop passes through the substrate cell below and the mask cell above."""
    ax = "xyz".index(p["axis"])
    lines = grid.GetLines(p["axis"])
    idx = int(np.clip(np.argmin(np.abs(lines - port.measplane_pos)), 1, len(lines) - 2))
    upos = lines[[idx - 1, idx, idx + 1]]
    if port.direction < 0:
        upos = upos[::-1]
    ipos = upos[:2] + np.diff(upos) / 2.0
    names = []
    c, hw = p["centre"], p["width"] / 2
    for n, pos in enumerate(ipos):
        name = port.lbl_temp.format("it") + "XY"[n]
        prb = csx.AddProbe(name, p_type=1, weight=port.direction, norm_dir=ax)
        lo, hi = ([pos, c - hw, z_lo], [pos, c + hw, z_hi]) if ax == 0 else ([c - hw, pos, z_lo], [c + hw, pos, z_hi])
        prb.AddBox(lo, hi)
        names.append(name)
    port.I_filenames = names                     # CalcPort reads these; the port's own current probes still run and are ignored


def run(params, work, drive=(1, 2, 3, 4)):
    import shutil

    if work.exists():
        shutil.rmtree(work)
    f = np.linspace(FREQ["start_hz"], FREQ["stop_hz"], FREQ["points"])
    shifts = [abs(p["start"] - p["window_edge"]) for p in params["geometry"]["ports"]]
    waves, zline, wall, ncell = {}, {}, 0.0, []
    for exc in drive:
        wd = work / f"port{exc}"
        wd.mkdir(parents=True)
        fdtd, csx, ports = build(params, exc)
        grid = csx.GetGrid()
        ncell = [len(grid.GetLines(a)) - 1 for a in "xyz"]
        if exc == 1:
            csx.Write2XML(str(work / "model.xml"))
        t0 = time.time()
        fdtd.Run(str(wd), cleanup=True)
        wall += time.time() - t0
        vi = []
        for p, shift in zip(ports, shifts):
            p.CalcPort(str(wd), f, ref_plane_shift=shift)
            vi.append((p.uf_tot.copy(), p.if_tot.copy(), np.real(p.Z_ref).copy()))
        zline[exc] = vi[exc - 1][2]
        for k in range(4):
            zline.setdefault(k + 1, vi[k][2])
        waves[exc] = vi
        print(f"  port {exc} driven: {time.time() - t0:.0f} s", flush=True)
    S = np.zeros((len(f), 4, 4), complex)
    for exc in drive:
        ab = []
        for k, (V, I, _) in enumerate(waves[exc], start=1):
            z = zline[k]
            ab.append(((V + z * I) / (2 * np.sqrt(z)), (V - z * I) / (2 * np.sqrt(z))))
        for k in range(4):
            S[:, k, exc - 1] = ab[k][1] / ab[exc - 1][0]
    return {"f_hz": f.tolist(), "s_own": {f"s{i + 1}{j + 1}": [S[:, i, j].real.round(6).tolist(), S[:, i, j].imag.round(6).tolist()]
                                         for i in range(4) for j in range(4)},
            "z_line_ohm": [zline[k].round(3).tolist() for k in (1, 2, 3, 4)],
            "reference_planes": "all four moved back to the window edges", "cells": ncell, "cells_total": int(np.prod(ncell)),
            "wall_s": round(wall, 1)}


def run_jobs(only=None):
    jobs = json.loads((JOBS / f"{KIND}.json").read_text())
    for job in sorted(jobs, key=lambda j: j["mesh"] != "coarse"):
        if only and job["name"] not in only:
            continue
        if EM.read_cached(RESULTS, job["name"], job["params"]) is not None:
            print(f"{job['name']}: cached")
            continue
        print(f"{job['name']}: running", flush=True)
        res = run(job["params"], WORK / job["name"])
        EM.write_cached(RESULTS, job["name"], job["params"], res)
        print(f"{job['name']}: stored, {res['cells_total']} cells, {res['wall_s']} s", flush=True)
    return 0


# ============================================================================ read the cache (domain build; needs numpy only)
def s_matrix(res, z_ref=Z0):
    """S against `z_ref` ohm on every port (the run's S is against each port line's own impedance)."""
    n = len(res["f_hz"])
    S = np.zeros((n, 4, 4), complex)
    for i in range(4):
        for j in range(4):
            re, im = res["s_own"][f"s{i + 1}{j + 1}"]
            S[:, i, j] = np.array(re) + 1j * np.array(im)
    z_old = np.array([np.mean(z) for z in res["z_line_ohm"]], float)
    out = np.empty_like(S)
    eye = np.eye(4)
    for k in range(n):
        zn = np.diag(np.sqrt(z_old)) @ (eye + S[k]) @ np.linalg.inv(eye - S[k]) @ np.diag(np.sqrt(z_old))   # impedance matrix
        zn = zn / z_ref
        out[k] = (zn - eye) @ np.linalg.inv(zn + eye)
    return out


def metrics(res):
    f = np.array(res["f_hz"]) / 1e9
    S = s_matrix(res)
    db = lambda x: 20 * np.log10(np.maximum(np.abs(x), 1e-12))
    band = (f >= BAND_GHZ[0] - 1e-9) & (f <= BAND_GHZ[1] + 1e-9)
    m = {"f_ghz": f.tolist(), "coupling_db": db(S[:, 2, 0]).tolist(), "through_db": db(S[:, 1, 0]).tolist(),
         "isolation_db": db(S[:, 3, 0]).tolist(), "match_s11_db": db(S[:, 0, 0]).tolist(),
         "match_s22_db": db(S[:, 1, 1]).tolist(), "match_s33_db": db(S[:, 2, 2]).tolist(), "match_s44_db": db(S[:, 3, 3]).tolist()}
    m["directivity_db"] = (np.array(m["coupling_db"]) - np.array(m["isolation_db"])).tolist()
    m["through_loss_db"] = (-np.array(m["through_db"])).tolist()
    m["in_band"] = band.tolist()
    return m


def results(allow_missing=True):
    """{mesh: result} for the meshes that are cached for the current board and stackup, else {} (the domain flags the row)."""
    try:
        g, st = geometry(), _stack()
    except Exception:       # the build image without the board in reach
        return {}
    out = {}
    for w in ("finest", "fine", "coarse"):
        p = params_for(g, st, w)
        rec = EM.read_cached(RESULTS, f"{KIND}_{w}", p)
        if rec is not None:
            out[w] = rec["result"]
    return out


ORDER = ("coarse", "fine", "finest")
TOL_DB = {"through_loss_db": 0.3, "coupling_db": 0.3, "match_s11_db": 0.3}      # fine-to-finest, in band, the honest tolerance
DIR_TOL_DB = 1.0


def best(res):
    """(mesh name, result) of the finest cached mesh."""
    for w in reversed(ORDER):
        if w in res:
            return w, res[w]
    raise KeyError("no mesh cached")


def settled(res):
    """Convergence over the cached meshes `res` ({mesh: result}, coarse < fine < finest), in the band (5.6 to 5.9 GHz).

    Per metric: the worst in-band difference of each step (coarse-to-fine, fine-to-finest, dB) and the per-frequency trend. Through loss,
    coupling and return loss (S11) are settled if the fine-to-finest step is within 0.3 dB AND the steps are monotone-or-shrinking at every
    in-band frequency (the second step no larger than the first, and the same sign). Directivity (coupling minus isolation, two small
    numbers) is reported as a range over the meshes and is settled only if the fine-to-finest step meets 1 dB. When not settled a
    Richardson-style estimate is given (stated as such): with steps d1 (coarse to fine) and d2 (fine to finest),
    the limit is finest + d2 / (q - 1) with q = d1 / d2 the observed step ratio
    (a geometric series: each refinement moves it 1/q of the last one), per-frequency, and only where the steps are monotone and
    shrinking; where they alternate in sign (an oscillation, not a convergence) there is no estimate and the envelope over the meshes is the range.
    A band-limited estimate only; the true order of convergence is not known."""
    names = [w for w in ORDER if w in res]
    if len(names) < 2:
        return {}
    ms = {w: metrics(res[w]) for w in names}
    ib = ms[names[0]]["in_band"]
    idx = [i for i, b in enumerate(ib) if b]
    out = {}
    for k, tol in (("through_loss_db", 0.3), ("coupling_db", 0.3), ("match_s11_db", 0.3), ("directivity_db", DIR_TOL_DB)):
        rng = [[min(ms[w][k][i] for w in names), max(ms[w][k][i] for w in names)] for i in idx]
        e = {"tol_db": tol, "meshes": names, "range_db": [min(r[0] for r in rng), max(r[1] for r in rng)],
             "max_range_db": max(r[1] - r[0] for r in rng)}
        if len(names) >= 3:
            c, f, z = (np.array(ms[w][k])[idx] for w in ORDER)
            d1, d2 = f - c, z - f
            e["coarse_to_fine_db"], e["fine_to_finest_db"] = float(np.abs(d1).max()), float(np.abs(d2).max())
            monotone = bool(np.all(d1 * d2 >= 0) and np.all(np.abs(d2) <= np.abs(d1) + 1e-9))
            e["trend"] = "monotone and shrinking" if monotone else "not monotone or not shrinking"
            e["settled"] = bool(e["fine_to_finest_db"] <= tol and (monotone or k == "directivity_db"))
            if k == "directivity_db":
                e["settled"] = bool(e["fine_to_finest_db"] <= tol)
            with np.errstate(divide="ignore", invalid="ignore"):
                q = np.where(np.abs(d2) > 1e-9, np.abs(d1) / np.abs(d2), np.inf)
                extra = np.where((q > 1.0) & (d1 * d2 > 0), d2 / (q - 1.0), np.nan)       # only when monotone and shrinking; an oscillating series has no limit to extrapolate
            if np.all(np.isfinite(extra)):
                w_ = int(np.argmax(np.abs(extra)))
                e["richardson_extra_db"] = float(extra[w_])
                e["richardson_estimate_db"] = [float(z[i] + extra[i]) for i in range(len(idx))]
            else:
                e["richardson_estimate_db"] = None
        else:
            e["settled"] = False
            e["trend"] = "only two meshes"
        out[k] = e
    return out


# ============================================================================ LO level at U26's unbalanced input (R18)
def lo_cases(res, p_pa_out_dbm, f_ghz=5.75, pad_db=6.0, line_db=0.795, balun_il_db=0.0, gamma_pad=0.0, gamma_iso=0.0, vswr=2.0, n_phase=72, gamma_src=0.0):
    """LO level at the unbalanced input of the balun U26 (dBm; the mixer's LO reference plane) from the four-port result, with the TX port (2)
    matched, at VSWR `vswr` at every phase, and open (|G| = 1) at every phase.

    The PA delivers `p_pa_out_dbm` as the incident wave a1 at port 1 (its own source match is not folded in). Port 3 (coupled) looks into
    the 6 dB pad U3 (reflection `gamma_pad`, default 0), port 4 into R17 (`gamma_iso`). The terminated ports' waves are solved from
    b_t = (I - S_tt G)^-1 S_t1 a1; power into port 3 is |b3|^2 (1 - |G3|^2). Then the pad (`pad_db`), the /LO line up to U26's input
    (`line_db`, layout.yaml; the post-balun Net-(U26-OUTP) loss is downstream of the plane and not in it) and `balun_il_db` follow, all in dB.

    `open` and `vswr` hold the fixed-phase value (`lo_dbm`: G = +1 at phase 0, the earlier open case) and the min and max over all `n_phase` phases of the TX load.
    With `gamma_src` > 0 (the magnitude of the PA's reflection at port 1, phase unknown) the PA is a source of reflection `gamma_src`, searched over its phase: the wave
    into Z1 is a1 / (1 - Gs Gin), Gin the input reflection of Z1 with the loads on. Then `p_pa_out_dbm` must be the source wave WITHOUT that loop (cascade `pa_src`; `pa_inc`
    already contains the loop for the file's S22 phase, and using it here would count the S22 twice). `pa_s22` holds matched, vswr and open searched over the load phase AND the source phase.
    """
    f = np.array(res["f_hz"]) / 1e9
    k = int(np.argmin(np.abs(f - f_ghz)))
    S = s_matrix(res)[k]
    a1 = math.sqrt(10 ** (p_pa_out_dbm / 10) * 1e-3)
    t = [1, 2, 3]
    Stt, St1, S1t, S11 = S[np.ix_(t, t)], S[t, 0], S[0, t], S[0, 0]
    db = lambda p: 10 * math.log10(max(p, 1e-30) / 1e-3)

    def level(g2, gs=0.0):
        G = np.diag([g2, gamma_pad, gamma_iso])
        x = np.linalg.solve(np.eye(3) - Stt @ G, St1)           # b_t per unit a1
        gin = S11 + S1t @ G @ x
        a = a1 / (1 - gs * gin)
        b = x * a
        p3 = abs(b[1]) ** 2 * (1 - abs(gamma_pad) ** 2)
        p2 = abs(b[0]) ** 2 * (1 - abs(g2) ** 2)
        return db(p3) - pad_db - line_db - balun_il_db, db(p2)

    ph = np.exp(1j * np.linspace(0, 2 * math.pi, n_phase, endpoint=False))

    def over(mag, gs_mag=0.0):
        pts = [level(mag * u, gs_mag * v) for u in ph for v in (ph if gs_mag else [1.0])]
        lo, tx = [q[0] for q in pts], [q[1] for q in pts]
        return {"lo_dbm_min": min(lo), "lo_dbm_max": max(lo), "tx_dbm_min": min(tx), "tx_dbm_max": max(tx)}

    gm = (vswr - 1) / (vswr + 1)
    m, o = level(0.0), level(1.0)
    out = {"f_ghz": float(f[k]), "p_pa_out_dbm": p_pa_out_dbm, "matched": {"lo_dbm": m[0], "tx_dbm": m[1]},
           "open": {"lo_dbm": o[0], "tx_dbm": o[1], **over(1.0)},
           "vswr": {"vswr": vswr, **over(gm)},
           "terms": {"pad_db": pad_db, "line_db": line_db, "balun_il_db": balun_il_db}}
    if gamma_src > 0:
        out["pa_s22"] = {"gamma_src": gamma_src, "matched": over(0.0, gamma_src), "vswr": over(gm, gamma_src), "open": over(1.0, gamma_src)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--plan", action="store_true")
    g.add_argument("--run", action="store_true")
    g.add_argument("--show", action="store_true")
    g.add_argument("--sanity", choices=["coarse", "fine", "finest"], help="drive one port of one mesh, print S, store nothing")
    ap.add_argument("--port", type=int, default=1)
    ap.add_argument("--mesh", choices=list(MESH), help="with --run: only this mesh (default: whatever is not cached)")
    a = ap.parse_args(argv)
    if a.plan:
        return plan()
    if a.sanity:
        job = next(j for j in json.loads((JOBS / f"{KIND}.json").read_text()) if j["mesh"] == a.sanity)
        res = run(job["params"], WORK / ("sanity_" + a.sanity), drive=(a.port,))
        for k in range(4):
            re, im = res["s_own"][f"s{k + 1}{a.port}"]
            print(f"S{k + 1}{a.port} dB", [round(20 * math.log10(max(abs(complex(x, y)), 1e-9)), 2) for x, y in zip(re, im)])
        print("cells", res["cells"], "wall_s", res["wall_s"])
        return 0
    if a.run:
        return run_jobs([f"{KIND}_{a.mesh}"] if a.mesh else None)
    r = results()
    if not r:
        print("EM run not cached")
        return 0
    for w, res in r.items():
        m = metrics(res)
        print(w, "coupling", [round(x, 2) for x, b in zip(m["coupling_db"], m["in_band"]) if b])
    print(json.dumps(settled(r), indent=1, default=float))
    print(lo_cases(best(r)[1], 33.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
