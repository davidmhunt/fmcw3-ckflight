#!/usr/bin/env python3
"""rf-02 step 4: openEMS of the SMA launch (U15, the TX connector) on JLC06161H-3313.

    ./run --sim python3 analysis/18_impedance/sim_launch.py [--variant as_built|no_void|all] [--work DIR]

What is simulated: the 0.17 mm 50 ohm track on F.Cu running onto the connector's signal pad (4.06 x 1.52 mm,
`fmcw3:CONSMA003.062` pad 1) over the voids the board has under it on L2, L3 and L4 (the reference is then L5,
1.31 mm below), the two ground pads at +-2.54 mm and their 12 vias. Port 1 is a microstrip port on the 0.17 mm
track, port 2 a microstrip port on the pad treated as a line continued past its end (the void and the pad
line continue to the port; the real connector's pin and body are NOT modelled). S11 is then the reflection of
the board-side step, track to pad over the void, measured from the 0.17 mm line against its own impedance;
S21 the transmission; the line impedance of the pad as the port reports it. `no_void` repeats it with the
inner layers solid (the pad then lies 0.0994 mm above L2), to show what the void is for.

Output: data/sim_launch.json (summary and the S-parameter curves) and sim/launch_<variant>.xml (the geometry,
for CSXCAD's viewer AppCSXCAD, which the image does not ship; see the runbook). Metal is zero thickness, the
solder mask and the copper thickness are not modelled (sim_common.py).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from CSXCAD import ContinuousStructure
from openEMS import openEMS
from openEMS.physical_constants import C0

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sim_common as sc  # noqa: E402

UNIT = 1e-3
X_PORT, X_END = 5.5, 7.5      # port reference ends and domain ends (mm, from the pad centre)
Y_END = 6.0
PORT_LEN = 2.2


def build(variant: str, work: Path, res: float = 0.12):
    g = sc.geometry()["boards"]["2rx"]["sma_launch_U15"]
    pad_w, pad_l = g["pad"]["size"][1], g["pad"]["size"][0]        # across (y), along (x): 1.52, 4.06
    track_w = g["track_in"]["width"]
    voids = g["voids"]
    d = sc.JLC_DIELECTRICS
    layers_up = [d[3], d[2], d[1], d[0]]                            # L5 up to L1: core, 2116, core, 3313
    z = sc.z_levels(layers_up)                                      # [L5, L4, L3, L2, L1]
    z_l5, z_l4, z_l3, z_l2, z_l1 = z
    void = variant == "as_built"
    x_void0 = voids["L2"]["x"][0]
    y_void = round(np.mean([abs(voids["L3"]["y"][0]), abs(voids["L3"]["y"][1])]), 2)
    z_ref2 = z_l5 if void else z_l2

    fdtd = openEMS(NrTS=80000, EndCriteria=1e-4)
    fdtd.SetGaussExcite(5e9, 5e9)
    fdtd.SetBoundaryCond(["PML_8", "PML_8", "MUR", "MUR", "PEC", "MUR"])
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    mesh = csx.GetGrid()
    mesh.SetDeltaUnit(UNIT)

    # materials
    for (name, t, er), a, b in zip(layers_up, z, z[1:]):
        m = csx.AddMaterial(f"d{a:.4f}", epsilon=er)
        m.AddBox([-X_END, -Y_END, a], [X_END, Y_END, b], priority=1)
    pec = csx.AddMetal("pec")

    # inner planes (L2, L3, L4), with the void under the pad in the as-built variant
    hole = [(x_void0, X_END + 1.0, -y_void, y_void)] if void else []
    for zz in (z_l4, z_l3, z_l2):
        sc.rect_plane_with_holes(pec, zz, (-X_END, X_END, -Y_END, Y_END), hole, prio=5)
    # outer layer: track, pad, extension, ground pads
    pec.AddBox([-X_END, -track_w / 2, z_l1], [-pad_l / 2, track_w / 2, z_l1], priority=10)
    pec.AddBox([-pad_l / 2, -pad_w / 2, z_l1], [X_END, pad_w / 2, z_l1], priority=10)
    for gp in g["ground_pads"]:
        if gp["layer"] != "F.Cu":
            continue
        cx, cy = gp["centre"]
        w, h = gp["size"]
        pec.AddBox([cx - w / 2, cy - h / 2, z_l1], [cx + w / 2, cy + h / 2, z_l1], priority=10)
    for v in g["ground_vias"]:
        pec.AddCylinder([v["at"][0], v["at"][1], z_l5], [v["at"][0], v["at"][1], z_l1], v["drill"] / 2, priority=10)

    # mesh
    for w in (track_w, pad_w):
        for s in (1, -1):
            mesh.AddLine("y", s * w / 2 + sc.third(res))
            mesh.AddLine("y", s * w / 2 - sc.third(res))
    mesh.AddLine("y", [0.0, -1.5, 1.5])
    mesh.SmoothMeshLines("y", res / 3)
    mesh.AddLine("y", [-Y_END, Y_END, y_void, -y_void, 1.78, -1.78, 3.30, -3.30])
    mesh.AddLine("y", [v["at"][1] + d for v in g["ground_vias"] for d in (-0.15, 0.15)])
    mesh.SmoothMeshLines("y", res)
    mesh.AddLine("x", [-X_END, X_END, -pad_l / 2, pad_l / 2, x_void0, -X_PORT, X_PORT, 2.49])
    mesh.AddLine("x", [-pad_l / 2 + d for d in (-0.1, 0.1)] + [pad_l / 2 + d for d in (-0.1, 0.1)])
    mesh.AddLine("x", [v["at"][0] + d for v in g["ground_vias"] for d in (-0.15, 0.15)])
    mesh.SmoothMeshLines("x", res)
    sc.add_z_lines(mesh, z, layers_up)
    mesh.AddLine("z", [z_l1 + 1.0, z_l1 + 2.0])
    mesh.SmoothMeshLines("z", 0.4)

    # ports
    ports = [
        fdtd.AddMSLPort(1, pec, [-X_PORT, -track_w / 2, z_l1], [-X_PORT + PORT_LEN, track_w / 2, z_l2], "x", "z",
                        excite=-1, FeedShift=0.5, MeasPlaneShift=PORT_LEN / 2, priority=20),
        fdtd.AddMSLPort(2, pec, [X_PORT, -pad_w / 2, z_l1], [X_PORT - PORT_LEN, pad_w / 2, z_ref2], "x", "z",
                        MeasPlaneShift=PORT_LEN / 2, priority=20),
    ]
    return fdtd, csx, ports, {"variant": variant, "z_levels_mm": dict(zip(("L5", "L4", "L3", "L2", "L1"), z)),
                              "pad_mm": [pad_l, pad_w], "track_mm": track_w, "void_x0_mm": x_void0,
                              "void_half_y_mm": y_void, "port2_reference_z_mm": z_ref2}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="all", choices=["as_built", "no_void", "as_built_coarse", "all"])
    ap.add_argument("--work", default=str(HERE.parent.parent / "runs" / "rf-02" / "sim_launch"),
                    help="scratch directory (field dumps); untracked")
    ap.add_argument("--out", default=str(HERE / "data" / "sim_launch.json"), help="result file")
    a = ap.parse_args()
    # (name, variant, mesh step): the coarse run is the mesh-sensitivity check of as_built
    runs = [("as_built", "as_built", 0.12), ("no_void", "no_void", 0.12), ("as_built_coarse", "as_built", 0.18)]
    if a.variant != "all":
        runs = [r for r in runs if r[0] == a.variant]
    out_path = Path(a.out).resolve()      # openEMS changes the working directory while it runs
    result = json.loads(out_path.read_text()) if out_path.exists() else {}
    (HERE / "sim").mkdir(exist_ok=True)
    f = np.linspace(1e9, 10e9, 91)
    for name, v, step in runs:
        work = Path(a.work).resolve() / name
        work.mkdir(parents=True, exist_ok=True)
        fdtd, csx, ports, info = build(v, work, step)
        info["mesh_step_mm"] = step
        if step == 0.12 and a.out == str(HERE / "data" / "sim_launch.json"):
            csx.Write2XML(str(HERE / "sim" / f"launch_{v}.xml"))
        fdtd.Run(str(work), cleanup=True)
        res = sc.sparams(ports, str(work), f)
        result[name] = {"setup": info, "summary": sc.summarise(res), "curves": res}
        print(name, json.dumps(result[name]["summary"]))
    result["model"] = ("JLC06161H-3313 dielectrics, zero-thickness PEC, lossless, no solder mask, connector body "
                       "not modelled; S-parameters against each port's own line impedance")
    out_path.write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
