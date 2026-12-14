#!/usr/bin/env python3
"""rf-02 step 4: openEMS of the LO layer change (F1 and F2 on /LO, bottom layer B.Cu to top layer F.Cu).

    ./run --sim python3 analysis/18_impedance/sim_via.py [--case F1|F2|F1_no_return_pads|F1_coarse|all]

Each case is one through-hole via of the board's `Via` footprint (drill 0.26 mm, pad 0.55 mm, the whole
1.54 mm board) on JLC06161H-3313, with what the board has around it: the antipad on each of L2 to L5 (square of
the measured radius), the two return pads of the footprint 0.75 mm to each side, and the ground vias within
2.2 mm. Port 1 is a microstrip port on the B.Cu track (0.17 mm, over L5), port 2 on the F.Cu track (over L2),
each on a straight continuation of the track, in the direction the board's track leaves the via. S11 is the
reflection of the transition against the 0.17 mm line's own impedance, S21 the transmission; the missing power
is what the via leaks into the plane cavities and the air. `F1_no_return_pads` removes the footprint's two
return pads (only the ground vias 1.1 mm and more away remain), to show what they buy.

Output: data/sim_via.json (summary, curves) and sim/via_<case>.xml. Metal is zero thickness, the barrel a solid
0.26 mm cylinder (no plating thickness, no solder mask); sim_common.py lists the other approximations.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from CSXCAD import ContinuousStructure
from openEMS import openEMS

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sim_common as sc  # noqa: E402

UNIT = 1e-3
NR_TS = 80000
X_END, Y_LO, Y_HI = 4.2, -5.4, 5.4    # the PML (8 cells) lies inside these; the ports are clear of it
PORT_Y, PORT_LEN = 3.9, 1.8
AIR = 3.0                              # air above F.Cu and below B.Cu
# PML along the ports (y), as in the launch run, with the tracks running through it to the domain end; MUR in x and z.
# (Tracks ending short of the PML reflect: the first trials, with the tracks stopped 0.6 mm past the ports, left a
# standing wave in the port signals, S11 of -10 dB where a via and a 45 to 55 ohm step give -20 dB, and a power
# balance 17 percent off.)
BOUNDARY = ["MUR", "MUR", "PML_8", "PML_8", "MUR", "MUR"]

CASES = {  # name: (via, return pads kept, mesh step)
    "F1": ("F1", True, 0.12), "F2": ("F2", True, 0.12),
    "F1_no_return_pads": ("F1", False, 0.12), "F1_coarse": ("F1", True, 0.18),
}


def build(via: str, keep_return_pads: bool, res: float):
    g = sc.geometry()["boards"]["2rx"]["lo_vias"][via]
    d = sc.JLC_DIELECTRICS
    layers_up = [d[4], d[3], d[2], d[1], d[0]]           # B.Cu up: L6-L5, L5-L4, L4-L3, L3-L2, L2-L1
    z = sc.z_levels(layers_up)                            # [B.Cu, L5, L4, L3, L2, F.Cu]
    z_b, z_l5, z_l4, z_l3, z_l2, z_f = z
    tracks = {t["layer"]: t for t in g["tracks_on_via"]}
    b_tr = max((t for t in g["tracks_on_via"] if t["layer"] == "B.Cu"), key=lambda t: t["length"])
    f_tr = max((t for t in g["tracks_on_via"] if t["layer"] == "F.Cu"), key=lambda t: t["length"])
    sgn_b = 1 if b_tr["toward"][1] > 0 else -1
    sgn_f = 1 if f_tr["toward"][1] > 0 else -1
    wb, wf = b_tr["width"], f_tr["width"]
    r_barrel, r_pad = g["drill"] / 2, g["pad_diameter"] / 2

    fdtd = openEMS(NrTS=NR_TS, EndCriteria=1e-4)
    fdtd.SetGaussExcite(5.5e9, 4.5e9)         # 1 to 10 GHz
    fdtd.SetBoundaryCond(BOUNDARY)
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    mesh = csx.GetGrid()
    mesh.SetDeltaUnit(UNIT)

    for (name, t, er), a, b in zip(layers_up, z, z[1:]):
        csx.AddMaterial(f"d{a:.4f}", epsilon=er).AddBox([-X_END, Y_LO, a], [X_END, Y_HI, b], priority=1)
    pec = csx.AddMetal("pec")

    ap = g["antipad_radius"]
    for zz, layer in ((z_l5, "L5"), (z_l4, "L4"), (z_l3, "L3"), (z_l2, "L2")):
        r = ap[layer]
        sc.rect_plane_with_holes(pec, zz, (-X_END, X_END, Y_LO, Y_HI), [(-r, r, -r, r)], prio=5)
    # the via: barrel and the two outer pads
    pec.AddCylinder([0, 0, z_b], [0, 0, z_f], r_barrel, priority=10)
    t = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    disc = np.array([r_pad * np.cos(t), r_pad * np.sin(t)])
    for zz in (z_b, z_f):
        pec.AddPolygon(disc, "z", zz, priority=10)
    # tracks: from the via along the board's direction to the end of the domain, through the PML (the ports sit on
    # them; a strip that ends short of the PML reflects and the ports see a standing wave)
    pec.AddBox([-wb / 2, 0, z_b], [wb / 2, sgn_b * Y_HI, z_b], priority=10)
    pec.AddBox([-wf / 2, 0, z_f], [wf / 2, sgn_f * Y_HI, z_f], priority=10)
    # return pads and nearby ground vias (barrels through the whole board)
    gnd = []
    if keep_return_pads:
        gnd += [(p["at"][0], p["at"][1], p["drill"] / 2) for p in g["return_pads"]]
    gnd += [(v["at"][0], v["at"][1], v["drill"] / 2) for v in g["nearest_gnd_vias"] if abs(v["at"][0]) < X_END - 0.5
            and abs(v["at"][1]) < 2.3]
    # a ground barrel must not touch a track (the sim's tracks run straight; the board's turn away)
    def _clear(q):
        for w, s in ((wb, sgn_b), (wf, sgn_f)):
            if abs(q[0]) < w / 2 + q[2] + 0.05 and np.sign(q[1]) == s:
                return False
        return True
    gnd = [q for q in gnd if _clear(q)]
    for x, y, r in gnd:
        pec.AddCylinder([x, y, z_b], [x, y, z_f], r, priority=10)

    # mesh
    strip = [s * w / 2 + d for w in (wb, wf) for s in (1, -1) for d in sc.third(res)]   # port strips first
    aps = [-ap[k] for k in ap] + [ap[k] for k in ap]
    around = [-r_barrel, r_barrel, -r_pad, r_pad] + aps
    gx = [v for x, y, r in gnd for v in (x - r, x + r)]
    gy = [v for x, y, r in gnd for v in (y - r, y + r)]
    mesh.AddLine("x", sc.merge_lines([strip, [0.0], around, gx, [-1.9, 1.9]]))
    mesh.SmoothMeshLines("x", res / 2.5)
    mesh.AddLine("x", [-X_END, X_END])
    mesh.SmoothMeshLines("x", res)
    mesh.AddLine("y", sc.merge_lines([[0.0], around, gy, [-1.9, 1.9]]))
    mesh.SmoothMeshLines("y", res / 2.5)
    mesh.AddLine("y", [Y_LO, Y_HI, PORT_Y, -PORT_Y, PORT_Y - PORT_LEN, -PORT_Y + PORT_LEN])
    mesh.SmoothMeshLines("y", res)
    sc.add_z_lines(mesh, z, layers_up)
    mesh.AddLine("z", [z_b - AIR, z_f + AIR])
    mesh.SmoothMeshLines("z", 0.3)

    yb = sgn_b * PORT_Y
    yf = sgn_f * PORT_Y
    ports = [
        fdtd.AddMSLPort(1, pec, [-wb / 2, yb, z_b], [wb / 2, yb - sgn_b * PORT_LEN, z_l5], "y", "z",
                        excite=1, FeedShift=0.4, MeasPlaneShift=PORT_LEN / 2, priority=20),
        fdtd.AddMSLPort(2, pec, [-wf / 2, yf, z_f], [wf / 2, yf - sgn_f * PORT_LEN, z_l2], "y", "z",
                        MeasPlaneShift=PORT_LEN / 2, priority=20),
    ]
    info = {"via": via, "return_pads_kept": keep_return_pads, "mesh_step_mm": res,
            "z_levels_mm": dict(zip(("B.Cu", "L5", "L4", "L3", "L2", "F.Cu"), z)),
            "track_b_mm": [wb, sgn_b], "track_f_mm": [wf, sgn_f], "antipad_radius_mm": ap,
            "ground_barrels_xy_r": [[round(x, 3), round(y, 3), r] for x, y, r in gnd]}
    return fdtd, csx, ports, info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="all", choices=[*CASES, "all"])
    ap.add_argument("--work", default=str(HERE.parent.parent / "runs" / "rf-02" / "sim_via"),
                    help="scratch directory (field dumps); untracked")
    ap.add_argument("--out", default=str(HERE / "data" / "sim_via.json"), help="result file")
    ap.add_argument("--res", type=float, help="override the mesh step (mm) of the case, for trials")
    ap.add_argument("--nts", type=int, help="override the maximum number of timesteps, for trials")
    a = ap.parse_args()
    global NR_TS
    NR_TS = a.nts or NR_TS
    names = list(CASES) if a.case == "all" else [a.case]
    out_path = Path(a.out).resolve()      # openEMS changes the working directory while it runs
    result = json.loads(out_path.read_text()) if out_path.exists() else {}
    (HERE / "sim").mkdir(exist_ok=True)
    f = np.linspace(1e9, 10e9, 91)
    for name in names:
        via, keep, step = CASES[name]
        step = a.res or step
        work = Path(a.work).resolve() / name
        work.mkdir(parents=True, exist_ok=True)
        fdtd, csx, ports, info = build(via, keep, step)
        if step == 0.12 and a.out == str(HERE / "data" / "sim_via.json"):
            csx.Write2XML(str(HERE / "sim" / f"via_{name}.xml"))
        fdtd.Run(str(work), cleanup=True)
        res = sc.sparams(ports, str(work), f)
        summ = sc.summarise(res)
        # the two tracks differ in width, so part of S11 is the plain impedance step between them; what the via adds
        # is the difference between the simulated S11 and that step
        z1, z2 = summ["z_port1_ohm"], summ["z_port2_ohm"]
        summ["s11_step_only_db"] = 20 * float(np.log10(abs(z2 - z1) / (z1 + z2)))
        result[name] = {"setup": info, "summary": summ, "curves": res}
        print(name, json.dumps(result[name]["summary"]))
    result["model"] = ("JLC06161H-3313 dielectrics, zero-thickness PEC, lossless, no solder mask; S-parameters "
                       "against each port's own line impedance")
    out_path.write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
