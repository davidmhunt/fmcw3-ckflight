#!/usr/bin/env python3
"""ana-03 step 3 (finding R6): openEMS of the printed coupler Z1 on JLC06161H-3313, without and with solder mask.

    ./run --sim-batch python3 analysis/33_rf_chain/coupler_sim.py [--case NAME ...] [--jobs N] [--force]

Runs in `fmcw3-sim` (its Python has openEMS and CSXCAD, not yaml or matplotlib: the geometry is read from
`data/coupler_geometry.json`, written by `coupler_geometry.py`; the stackup constants come from
`analysis/18_impedance/sim_common.py`, the setup the impedance analysis uses).

Model (all cases):
- the footprint copper as zero-thickness PEC on the top layer (L1) over the 0.0994 mm prepreg 3313 (Er 4.1) and a
  solid ground plane at L2 (the board has 100 % ground copper there, checked by coupler_geometry.py); the L2 plane is
  the domain floor (PEC). Dielectrics lossless: the line loss is added afterwards from analysis 18 (coupler.py);
- 4 microstrip ports on the footprint's pads (0.17 mm tracks, the width the board uses), port 1 excited:
  S11 reflection, S21 through, S31 coupled (the pad on the input end), S41 isolated; every S-parameter against the
  port's own line impedance. Ports 1 and 2 along x, ports 3 and 4 along y, 1.6 mm long on 2.0 mm feed lines;
- F.Cu ground pour near the coupler, the board edge and the SMA launch past port 2 are not modelled;
- mesh: base step `res` (0.12 mm; the coarse case 0.18 mm is the mesh-sensitivity check), a third-rule line pair
  beside every strip edge, lines on every polygon vertex, 0.025 mm in the substrate and a graded z grid above it
  (the same in every case); PML on the two x ends, Mur on
  the y ends and the top; the run ends at 1e-4 of the peak energy (-40 dB) or 200000 steps.
- cases: `bare` (no mask), `mask_thin` and `mask_thick` (Er 3.8 slab 0.0152 / 0.0305 mm over the top layer: JLC's
  mask over the trace and over the substrate, `analysis/18_impedance/stackups.yaml`), `bare_coarse`.

Output: `data/coupler_sim.json` (per case: the setup, the S-parameters at 5.6, 5.8 and 5.9 GHz and the curve
4.5 to 7.5 GHz) and `sim/coupler_<case>.xml` (the geometry for CSXCAD's viewer). A case is cached by the hash of
its inputs (geometry, mask, frequencies, mesh, model version) in `runs/ana-03/coupler_cache/`: a rerun with the
same inputs reads the cache. At most 4 jobs run in parallel (one thread each).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "analysis" / "18_impedance"))
import sim_common as sc  # noqa: E402

MODEL_VERSION = "coupler-2"
UNIT = 1e-3
D_PREPREG = sc.JLC_DIELECTRICS[0]            # ("prepreg 3313", 0.0994, 4.1): L1 to L2
MASK_ER = 3.8                                 # analysis/18_impedance/stackups.yaml mask.er (JLC's impedance page)
MASK_T = {"thin": 0.0152, "thick": 0.0305}    # 0.6 mil over the trace, 1.2 mil over the substrate (same file)
FREQS = np.round(np.arange(4.5e9, 7.5e9 + 1, 0.1e9), 1)
SPOTS = (5.6e9, 5.8e9, 5.9e9)
X_PORT, X_END = 6.2, 7.0        # port start and domain end in x (mm)
Y_PORT, Y_END = 2.8, 3.2        # port start (ports 3 and 4) and domain end in +y
Y_NEG = -1.6                    # domain end in -y
PORT_LEN = 1.6
X_PORT_LEN = 1.8
Z_AIR = 1.6
NR_TS = 200000                  # a ceiling: the run stops at the end criterion (every case ended there, see data/coupler_sim.json)
CASES = {   # name: (mask thickness mm or None, mesh step mm)
    "bare": (None, 0.12), "mask_thin": (MASK_T["thin"], 0.12), "mask_thick": (MASK_T["thick"], 0.12),
    "bare_coarse": (None, 0.18), "bare_fine": (None, 0.09),
    "cu35": (None, 0.12), "cu35_pour": (None, 0.12),
}
# ana-03 audit (2026-12-12): copper 35 um thick (1 oz outer of JLC06161H-3313; the board file's stackup says 0.0432,
# the plated figure) and, in `cu35_pour`, the F.Cu ground pour and its GND vias as drawn in the window
# (data/coupler_geometry.json pour_rects_mm, gnd_vias_in_window). The coupler sits in a mask opening (R7), so no mask.
CU_T = 0.035
THICK = {"cu35": False, "cu35_pour": True}     # name: with the pour
Z_CU = (0.0117, 0.0233, CU_T)                  # three cells through the copper
CACHE = ROOT / "runs" / "ana-03" / "coupler_cache"


def geometry() -> dict:
    return json.loads((HERE / "data" / "coupler_geometry.json").read_text())


def case_key(name: str, g: dict) -> str:
    mask_t, res = CASES[name]
    parts = [MODEL_VERSION, g["polys_fcu"], [p["rect"] for p in g["pads"]], mask_t, MASK_ER, res,
             FREQS.tolist(), D_PREPREG, X_PORT, Y_PORT, PORT_LEN]
    if name in THICK:
        parts += ["thin port sections", CU_T, Z_CU, g["pour_rects_mm"] if THICK[name] else None,
                  g["gnd_vias_in_window"] if THICK[name] else None]
    blob = json.dumps(parts, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def build(name: str, work: Path):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    g = geometry()
    mask_t, res = CASES[name]
    t_sub, er_sub = D_PREPREG[1], D_PREPREG[2]
    z_top = t_sub
    track_w = min(v["width_mm"] for v in g["tracks_at_pads"].values())
    pads = {p["num"]: p for p in g["pads"]}

    fdtd = openEMS(NrTS=NR_TS, EndCriteria=1e-4)
    fdtd.SetGaussExcite(6e9, 3e9)
    fdtd.SetBoundaryCond(["PML_8", "PML_8", "MUR", "MUR", "PEC", "MUR"])
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    mesh = csx.GetGrid()
    mesh.SetDeltaUnit(UNIT)

    sub = csx.AddMaterial("sub", epsilon=er_sub)
    sub.AddBox([-X_END, Y_NEG, 0], [X_END, Y_END, z_top], priority=1)
    if mask_t:
        mk = csx.AddMaterial("mask", epsilon=MASK_ER)
        mk.AddBox([-X_END, Y_NEG, z_top], [X_END, Y_END, z_top + mask_t], priority=2)
    pec = csx.AddMetal("pec")
    thick = name in THICK
    z_hi = z_top + (CU_T if thick else 0.0)

    def cu_box(xa, ya, xb, yb, prio=10):
        pec.AddBox([xa, ya, z_top], [xb, yb, z_hi], priority=prio)

    for poly in g["polys_fcu"]:
        a = np.array(poly)
        if len(poly) == 4 and len(set(a[:, 0])) == 2 and len(set(a[:, 1])) == 2:
            cu_box(a[:, 0].min(), a[:, 1].min(), a[:, 0].max(), a[:, 1].max())
        elif thick:
            pec.AddLinPoly(a.T.tolist(), "z", z_top, CU_T, priority=10)
        else:
            pec.AddPolygon(a.T.tolist(), "z", z_top, priority=10)
    for p in pads.values():
        x0, x1, y0, y1 = p["rect"]
        cu_box(x0, y0, x1, y1)
    # feed lines from the pads to the port ends (0.17 mm, the width of the tracks on the board)
    p1, p2, p3, p4 = pads["1"], pads["2"], pads["3"], pads["4"]
    y_thru = p1["at"][1]
    assert abs(p2["at"][1] - y_thru) < 1e-6
    # thick copper: the feed is zero-thickness from the domain edge to the inner end of its port (openEMS's microstrip
    # port measures the current on a loop at the strip plane, which a thick strip would cut), then thick to the pad; the
    # step sits inside the reference planes, so it is part of the device
    xin, yin = X_PORT - X_PORT_LEN, Y_PORT - PORT_LEN
    pec.AddBox([-X_END, y_thru - track_w / 2, z_top], [p1["at"][0], y_thru + track_w / 2, z_top], priority=10)
    pec.AddBox([p2["at"][0], y_thru - track_w / 2, z_top], [X_END, y_thru + track_w / 2, z_top], priority=10)
    pec.AddBox([p3["at"][0] - track_w / 2, p3["at"][1], z_top], [p3["at"][0] + track_w / 2, Y_END, z_top], priority=10)
    pec.AddBox([p4["at"][0] - track_w / 2, p4["at"][1], z_top], [p4["at"][0] + track_w / 2, Y_END, z_top], priority=10)
    if thick:
        cu_box(-xin, y_thru - track_w / 2, p1["at"][0], y_thru + track_w / 2)
        cu_box(p2["at"][0], y_thru - track_w / 2, xin, y_thru + track_w / 2)
        cu_box(p3["at"][0] - track_w / 2, p3["at"][1], p3["at"][0] + track_w / 2, yin)
        cu_box(p4["at"][0] - track_w / 2, p4["at"][1], p4["at"][0] + track_w / 2, yin)
    pour_y, via_xy = [], []
    if thick and THICK[name]:
        assert g["pour_window_mm"] == [-X_END, X_END, Y_NEG, Y_END], "the pour window is not the domain"
        for x0, x1, y0, y1 in g["pour_rects_mm"]:
            cu_box(x0, y0, x1, y1, prio=5)
            if x0 < 0 < x1:              # the long pour edges beside the coupled section get mesh lines
                pour_y += [y0, y1]
        for v in g["gnd_vias_in_window"]:   # a PEC wire from the plane (L2, the domain floor) to the pour
            vx, vy = v["at_mm"]
            pec.AddBox([vx, vy, 0.0], [vx, vy, z_hi], priority=6)
            via_xy.append((vx, vy))

    # mesh
    xs = sorted({round(p[0], 3) for poly in g["polys_fcu"] for p in poly} |
                {r for p in pads.values() for r in p["rect"][:2]} | {-X_END, X_END, -X_PORT, X_PORT,
                                                                       -X_PORT + X_PORT_LEN, X_PORT - X_PORT_LEN})
    ys_edges = {round(p[1], 3) for poly in g["polys_fcu"] for p in poly} | {r for p in pads.values() for r in p["rect"][2:]}
    ys = sorted(ys_edges | {Y_NEG, Y_END, Y_PORT, Y_PORT - PORT_LEN})
    strip_y = [y_thru - track_w / 2, y_thru + track_w / 2]
    strip_x = [p3["at"][0] - track_w / 2, p3["at"][0] + track_w / 2, p4["at"][0] - track_w / 2, p4["at"][0] + track_w / 2]
    mesh.AddLine("x", sc.merge_lines([strip_x, xs, [p[0] for p in via_xy]], tol=0.02))
    for e in strip_x:
        mesh.AddLine("x", [e + d for d in sc.third(res)])
    mesh.SmoothMeshLines("x", res)
    gap = [-0.165, -0.13, -0.1]       # three lines across the 0.14 mm coupling gap
    mesh.AddLine("y", sc.merge_lines([strip_y, ys, gap, sorted(set(pour_y)), [p[1] for p in via_xy]], tol=0.02))
    for e in strip_y + [-0.06, 0.11]:
        mesh.AddLine("y", [e + d for d in sc.third(res)])
    mesh.SmoothMeshLines("y", res / 3 if res < 0.15 else res / 3)
    mesh.AddLine("z", np.linspace(0, z_top, 5))
    if thick:
        # three cells through the copper, then the same graded air region above its top face
        mesh.AddLine("z", [z_top + d for d in Z_CU])
        mesh.AddLine("z", [z_hi + d for d in (0.03, 0.06, 0.1, 0.16, 0.24, 0.38, 0.58, 0.88, 1.28)])
    else:
        # one z grid for every zero-thickness case (the mask thicknesses are lines in all of them, so the cases differ
        # only by the material): 0.025 mm in the substrate, then a graded air region above the strips
        mesh.AddLine("z", [z_top + d for d in (*sorted(MASK_T.values()), 0.05, 0.08, 0.12, 0.18, 0.26, 0.4, 0.6, 0.9, 1.3)])
    mesh.AddLine("z", [Z_AIR])

    z0 = 0.0
    thru_prio = 20
    ports = [
        fdtd.AddMSLPort(1, pec, [-X_PORT, y_thru - track_w / 2, z_top], [-X_PORT + X_PORT_LEN, y_thru + track_w / 2, z0],
                        "x", "z", excite=-1, FeedShift=0.5, MeasPlaneShift=X_PORT_LEN / 2, priority=thru_prio),
        fdtd.AddMSLPort(2, pec, [X_PORT, y_thru - track_w / 2, z_top], [X_PORT - X_PORT_LEN, y_thru + track_w / 2, z0],
                        "x", "z", MeasPlaneShift=X_PORT_LEN / 2, priority=thru_prio),
        fdtd.AddMSLPort(3, pec, [p3["at"][0] - track_w / 2, Y_PORT, z_top],
                        [p3["at"][0] + track_w / 2, Y_PORT - PORT_LEN, z0], "y", "z", MeasPlaneShift=PORT_LEN / 2,
                        priority=thru_prio),
        fdtd.AddMSLPort(4, pec, [p4["at"][0] - track_w / 2, Y_PORT, z_top],
                        [p4["at"][0] + track_w / 2, Y_PORT - PORT_LEN, z0], "y", "z", MeasPlaneShift=PORT_LEN / 2,
                        priority=thru_prio),
    ]
    info = {"case": name, "mask_um": None if mask_t is None else round(mask_t * 1000, 1), "mask_er": MASK_ER if mask_t else None,
            "mesh_step_mm": res, "substrate_mm": t_sub, "substrate_er": er_sub, "track_mm": track_w,
            "copper_mm": CU_T if thick else 0.0, "pour": bool(thick and THICK[name]),
            "pour_rects": len(g["pour_rects_mm"]) if thick and THICK[name] else 0, "gnd_vias": len(via_xy),
            "cells": [len(mesh.GetLines(i)) for i in range(3)], "domain_mm": [[-X_END, X_END], [Y_NEG, Y_END], [0, Z_AIR]]}
    return fdtd, csx, ports, info


def run_case(args):
    name, force, threads = args
    g = geometry()
    key = case_key(name, g)
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / f"{name}_{key}.json"
    if cache.exists() and not force:
        out = json.loads(cache.read_text())
        out["from_cache"] = True
        return name, out
    work = ROOT / "runs" / "ana-03" / "coupler_work" / name
    work.mkdir(parents=True, exist_ok=True)
    fdtd, csx, ports, info = build(name, work)
    (HERE / "sim").mkdir(exist_ok=True)
    csx.Write2XML(str(HERE / "sim" / f"coupler_{name}.xml"))
    fdtd.Run(str(work), cleanup=True, numThreads=threads)
    for p in ports:
        p.CalcPort(str(work), FREQS)
    inc = ports[0].uf_inc
    s = {"s11": ports[0].uf_ref / inc}
    for i in (1, 2, 3):   # power waves: scale by the port line impedances
        s[f"s{i + 1}1"] = ports[i].uf_ref / inc * np.sqrt(np.real(ports[0].Z_ref) / np.real(ports[i].Z_ref))
    db = {k: (20 * np.log10(np.abs(v) + 1e-12)).tolist() for k, v in s.items()}
    p_left = (100 * (1 - sum(np.abs(v) ** 2 for v in s.values()))).tolist()
    out = {"setup": info, "f_hz": FREQS.tolist(), "db": db, "power_left_pct": p_left,
           "z_port_ohm": [float(np.mean(np.real(p.Z_ref))) for p in ports], "key": key, "model": MODEL_VERSION}
    cache.write_text(json.dumps(out))
    out["from_cache"] = False
    return name, out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case", action="append", choices=sorted(CASES), help="a case (default: all)")
    ap.add_argument("--jobs", type=int, default=4, help="parallel runs, at most 4")
    ap.add_argument("--force", action="store_true", help="ignore the cache")
    ap.add_argument("--threads", type=int, default=1, help="openEMS threads per run (jobs x threads at most 8)")
    ap.add_argument("--out", default=str(HERE / "data" / "coupler_sim.json"))
    a = ap.parse_args()
    names = a.case or list(CASES)
    jobs = max(1, min(4, a.jobs, len(names)))
    with mp.Pool(jobs) as pool:
        results = dict(pool.map(run_case, [(n, a.force, max(1, min(a.threads, 8 // jobs))) for n in names]))
    out_path = Path(a.out)
    prev = json.loads(out_path.read_text()) if out_path.exists() else {"cases": {}}
    prev["cases"].update({n: r for n, r in results.items()})
    prev["model"] = ("JLC06161H-3313 prepreg 3313 0.0994 mm Er 4.1 over a solid L2 plane, zero-thickness PEC, lossless, "
                     "4 microstrip ports of the board's own track width, port 1 excited; ground pour, board edge and SMA "
                     "launch not modelled; cases cu35 and cu35_pour: copper 35 um thick, cu35_pour adds the F.Cu "
                     "ground pour and its GND vias as drawn in the domain")
    prev["spots_hz"] = list(SPOTS)
    out_path.write_text(json.dumps(prev, indent=1, sort_keys=True) + "\n")
    for n, r in results.items():
        f = np.array(r["f_hz"])
        row = {k: [round(float(np.interp(fs, f, v)), 2) for fs in SPOTS] for k, v in r["db"].items()}
        print(n, "cache" if r["from_cache"] else "run", json.dumps(row), "cells", r["setup"]["cells"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
