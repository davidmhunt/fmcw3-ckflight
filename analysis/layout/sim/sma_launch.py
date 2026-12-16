"""LAY-03: openEMS run of each distinct SMA launch on the board (the edge-launch connectors U15, P1, P2).

    ./run uv run python analysis/layout/sim/sma_launch.py --plan      # tools image: geometry -> job file
    ./run --sim python3 analysis/layout/sim/sma_launch.py --run       # sim image: run what is not stored

What is modelled, per launch (geometry from the board file through `models/extract.py`, see `common.py` for
the rules every run shares):
  - the connector's signal pad as drawn (4.06 x 1.52 mm on F.Cu) and the feed track as a straight line of its
    own width onto the pad's inner end;
  - every copper layer in a window from 2 mm before the pad to the pad's outer end and 4 mm to each side:
    the ground pads (F.Cu and B.Cu), the plane voids under the pad, the F.Cu ground around pad and feed, and
    the footprint's ground holes and the board's ground vias in the window as barrels through the board;
  - port 1 on the feed line (over its own reference plane), port 2 on the pad carried on past its outer end
    over the same voids and planes, referenced to the first plane under the pad. Port 2 stands in for the
    connector: the connector body, its centre pin and its ground legs are NOT modelled.
S11 against 50 ohm is then the reflection of the board side of the launch between a 50 ohm track and a 50 ohm
connector at the pad's outer end; the pad's own line impedance is given as port 2's.

Launches whose geometry (as modelled) is the same share one run; `structures()` says which.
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

KIND = "sma_launch"
WIN_BACK = 2.0      # mm of feed and plane inside the window, before the pad's inner end
WIN_SIDE = 4.0      # mm to each side of the pad centre line
GAP_SPAN = (0.1, 0.6)   # mm before the pad's inner end where the feed's same-layer gap is measured
VIEW = "conn"       # the S-matrix view that answers LAY-03 for a launch (common.views)
VIEW_MEANING = ("port 1 at the feed line's own impedance (LAY-02 screens that line against 50 ohm), port 2 at "
                "50 ohm: the reflection of the board side of the launch between a matched feed and a 50 ohm "
                "connector at the copper's end")
CONNECTOR_NOTE = ("the connector body, centre pin and ground legs are not modelled: port 2 on the pad carried "
                  "on past its outer end stands in for the connector")


def launches(board: EX.Board) -> list[str]:
    """Footprints of SMA connectors (footprint name contains SMA) with a signal pad on a net."""
    out = []
    for ref, fp in sorted(board.footprints.items()):
        if "SMA" in fp.name.upper() and any(p.net and p.net != "GND" for p in fp.pads):
            out.append(ref)
    return out


def _edge_axis(board: EX.Board, pad: EX.Pad) -> str:
    """Board axis from the pad centre toward the board edge along the pad's long side."""
    w, h = pad.size
    ang = pad.angle % 180
    long_x = (w >= h) == (ang in (0, 0.0))
    x0, y0, x1, y1 = board.edge_bbox
    cx, cy = pad.at
    if long_x:
        return "+x" if (x1 - cx) < (cx - x0) else "-x"
    return "+y" if (y1 - cy) < (cy - y0) else "-y"


def geometry(board: EX.Board, ref: str) -> dict:
    fp = board.footprints[ref]
    sig = next(p for p in fp.pads if p.net and p.net != "GND" and p.kind == "smd")
    axis = _edge_axis(board, sig)
    fr = C.Frame(sig.at, axis)
    L, W = max(sig.size), min(sig.size)
    pu0, pu1 = -L / 2, L / 2
    step = C.RASTER
    n = math.ceil((L + WIN_BACK) / step)
    win = (C._r(pu1 - n * step), C._r(pu1), -WIN_SIDE, WIN_SIDE)
    rs = C.raster(board, fr, win)
    uc, vc = rs["_grid"]["u"], rs["_grid"]["v"]

    # feed: the track pieces on the pad's net that cross the pad's inner end
    feed = []
    for t in board.tracks:
        if t.net != sig.net or t.layer != "F.Cu":
            continue
        ends = [fr.local(t.start), fr.local(t.end)]
        on = [pu0 <= u <= pu1 and abs(v) <= W / 2 for u, v in ends]
        if any(on) and not all(on):
            inner = ends[on.index(True)]
            outer = ends[on.index(False)]
            feed.append({"width": t.width, "kind": t.kind, "outer_end": [C._r(outer[0]), C._r(outer[1])],
                         "v_at_pad": C._r(inner[1] if abs(inner[0] - pu0) < abs(outer[0] - pu0) else outer[1])})
    if not feed:
        raise ValueError(f"{ref}: no feed track crosses the pad's inner end")
    wf = max(f["width"] for f in feed)

    # same-layer gap beside the feed, measured on the board's F.Cu copper just before the pad
    fcu = rs["F.Cu"]["gnd"] | rs["F.Cu"]["other"]
    gp, gm = [], []
    for i, u in enumerate(uc):
        if pu0 - GAP_SPAN[1] <= u <= pu0 - GAP_SPAN[0]:
            a, b = C.free_run(fcu[i], vc, 0.0, wf / 2)
            if a is not None:
                gp.append(a)
            if b is not None:
                gm.append(b)
    gap_p = C._r(max(step, float(np.median(gp)))) if gp else C._r(WIN_SIDE)
    gap_m = C._r(max(step, float(np.median(gm)))) if gm else C._r(WIN_SIDE)
    # clear F.Cu copper nearer the idealised feed than the smaller measured gap (a side the board leaves open,
    # e.g. beside a part's pads that are not modelled, is not widened further)
    gap_c = min(gap_p, gap_m)
    cleared = 0
    for i, u in enumerate(uc):
        if u < pu0:
            sel = (vc > -(wf / 2 + gap_c)) & (vc < wf / 2 + gap_c)
            for ly in ("gnd", "other"):
                cleared += int(rs["F.Cu"][ly][i, sel].sum())
                rs["F.Cu"][ly][i, sel] = False

    layers = {ly: C.rects(rs[ly]["gnd"] | rs[ly]["other"], win) for ly in C.COPPER}
    other_cells = {ly: int(rs[ly]["other"].sum()) for ly in C.COPPER if rs[ly]["other"].any()}

    barrels, dropped = [], []
    for b in C.ground_barrels(board, fr, win):
        in_feed = b["u"] < pu0 + b["r"] and abs(b["v"]) < wf / 2 + gap_c + b["r"]
        on_pad = pu0 - b["r"] <= b["u"] <= pu1 + b["r"] and abs(b["v"]) < W / 2 + b["r"]
        (dropped if in_feed or on_pad else barrels).append(b)

    # the void under the pad: per layer, the copper-free v extent at the pad centre and where it starts in u
    ic = int(np.argmin(np.abs(uc - 0.0)))
    kc = int(np.argmin(np.abs(vc - 0.0)))
    voids = {}
    for ly in C.COPPER[1:]:
        m = rs[ly]["gnd"] | rs[ly]["other"]
        if m[ic, kc]:
            voids[ly] = None
            continue
        a, b = C.free_run(m[ic], vc, 0.0, 0.0)
        i0 = ic
        while i0 > 0 and not m[i0 - 1, kc]:
            i0 -= 1
        voids[ly] = {"v_plus_mm": None if a is None else C._r(a), "v_minus_mm": None if b is None else C._r(b),
                     "u_start_mm": C._r(uc[i0] - step / 2)}
    ref1 = C.first_metal_below(rs, "F.Cu", 0, kc)
    ref2 = C.first_metal_below(rs, "F.Cu", len(uc) - 1, kc)
    others = sorted({f"{p.ref}.{p.number}" for p in board.pads if p.net and p.net != "GND" and p.ref != ref
                     and (lambda q: win[0] <= q[0] <= win[1] and win[2] <= q[1] <= win[3])(fr.local(p.at))
                     and ("F.Cu" in p.layers or "*.Cu" in p.layers)})
    return {
        "window": list(win),
        "layers": layers,
        "ground_barrels": [{k: b[k] for k in ("u", "v", "r")} for b in barrels],
        "signal": {
            "boxes": [{"layer": "F.Cu", "u0": -1e3, "u1": C._r(pu0), "v0": C._r(-wf / 2), "v1": C._r(wf / 2)},
                      {"layer": "F.Cu", "u0": C._r(pu0), "u1": 1e3, "v0": C._r(-W / 2), "v1": C._r(W / 2)}],
            "discs": [], "barrels": []},
        "mesh_keys": {"u": [C._r(pu0), C._r(pu1)],
                      "v": sorted({C._r(s * x) for s in (1, -1) for x in (wf / 2, W / 2)} |
                                  {C._r(wf / 2 + gap_c), C._r(-wf / 2 - gap_c)})},
        "port_lines": {"feed": {"width": wf, "ref_layer": ref1}, "pad": {"width": W, "ref_layer": ref2}},
        "_info": {
            "ref": ref, "net": sig.net, "frame": {"centre_board_mm": [C._r(x) for x in sig.at], "u_axis": axis},
            "pad_mm": [L, W], "feed": feed, "feed_gap_mm": {"v_plus": gap_p, "v_minus": gap_m, "cleared_to": gap_c},
            "fcu_cells_cleared": cleared, "voids": voids, "other_net_zone_cells": other_cells,
            "ground_barrels_dropped": dropped, "ground_barrels": len(barrels),
            "not_modelled_pads": others,
        },
    }


def params_for(geom: dict, which: str, st: dict) -> dict:
    wu0, wu1, _, _ = geom["window"]
    pl = geom["port_lines"]
    ports = [
        {"layer": "F.Cu", "ref_layer": pl["feed"]["ref_layer"], "axis": "u", "width": pl["feed"]["width"],
         "centre": 0.0, "start": C._r(wu0 - C.PORT_GAP - C.PORT_LEN), "stop": C._r(wu0 - C.PORT_GAP)},
        {"layer": "F.Cu", "ref_layer": pl["pad"]["ref_layer"], "axis": "u", "width": pl["pad"]["width"],
         "centre": 0.0, "start": C._r(wu1 + C.PORT_GAP + C.PORT_LEN), "stop": C._r(wu1 + C.PORT_GAP)},
    ]
    return C.base_params(KIND, geom, ports, which, st)


def structures(board: EX.Board | None = None) -> list[dict]:
    """Distinct launches: [{rep, members, geometry}] (members share the modelled geometry exactly)."""
    import json

    board = board or EX.read_board()
    groups: list[dict] = []
    for ref in launches(board):
        geo = geometry(board, ref)
        sig = json.dumps({k: v for k, v in geo.items() if not k.startswith("_")}, sort_keys=True)
        for gr in groups:
            if gr["_sig"] == sig:
                gr["members"].append(ref)
                gr["infos"][ref] = geo["_info"]
                break
        else:
            groups.append({"rep": ref, "members": [ref], "geometry": geo, "infos": {ref: geo["_info"]}, "_sig": sig})
    for gr in groups:
        del gr["_sig"]
    return groups


def plan() -> list[dict]:
    return C.plan_jobs(KIND, structures(), params_for)


def results() -> dict:
    """For the domain build: every distinct launch with its fine and coarse result (or why there is none)."""
    out = C.collect(KIND, structures(), params_for, VIEW)
    out["model"] = C.model_notes() + [CONNECTOR_NOTE]
    out["view_meaning"] = VIEW_MEANING
    return out


if __name__ == "__main__":
    sys.exit(C.cli(KIND, plan))
