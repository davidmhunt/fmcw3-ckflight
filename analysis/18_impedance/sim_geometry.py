#!/usr/bin/env python3
"""rf-02 step 4: the geometry the openEMS runs and the CST checklist need, read from the board files.

    ./run uv run python analysis/18_impedance/sim_geometry.py

Writes `data/sim_geometry.json`: for the SMA launch (U15, the TX connector) and the two LO layer changes
(F1, F2 on /LO), on both boards: the pad, the void under it on each inner layer, the ground pads and vias,
the antipad on each inner layer, the return pads and nearest ground vias, the track widths each side. All
lengths in mm, in a local frame (x along the track toward the pad or via, y up when the board is seen from
the top, origin at the pad or via centre). The simulations (`sim_launch.py`, `sim_via.py`) run in the
`fmcw3-sim` image, whose Python cannot import the board reader (matplotlib), so they read this file.
Reads the board files only; no timestamps (a rerun gives the same bytes).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

import extract as ex  # noqa: E402

BOARDS = {"2rx": "kicad/fmcw3.kicad_pcb", "1rx": "kicad-1rx/fmcw3_1rx.kicad_pcb"}
INNER = ["In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu"]
JLC_NAME = {"In1.Cu": "L2", "In2.Cu": "L3", "In3.Cu": "L4", "In4.Cu": "L5"}


def _rel(p, c):
    """Board coordinates (y down) to the local frame (y up), origin at c."""
    return [round(p[0] - c[0], 4), round(-(p[1] - c[1]), 4)]


def _void_box(board: ex.Board, layer: str, c: tuple[float, float], reach: float = 4.0,
              x_limit: float = 2.1) -> dict | None:
    """Bounding box of the connected GND-free area of `layer` that contains the point c (grid 0.05 mm), searched
    to `x_limit` mm beyond c in x (the board-edge keep-out strip lies further out and would join it)."""
    step = 0.05
    xs = np.arange(c[0] - reach, c[0] + x_limit + 1e-9, step)
    ys = np.arange(c[1] - reach, c[1] + reach + 1e-9, step)
    P = np.array([[x, y] for x in xs for y in ys])
    free = ~ex.covered(board, layer, P)
    grid = free.reshape(len(xs), len(ys))
    i0, j0 = int(round(reach / step)), int(round(reach / step))
    if not grid[i0, j0]:
        return None
    seen = np.zeros_like(grid)
    stack = [(i0, j0)]
    seen[i0, j0] = True
    while stack:
        i, j = stack.pop()
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = i + di, j + dj
            if 0 <= a < grid.shape[0] and 0 <= b < grid.shape[1] and grid[a, b] and not seen[a, b]:
                seen[a, b] = True
                stack.append((a, b))
    ii, jj = np.nonzero(seen)
    x0, x1 = xs[ii.min()] - step / 2, xs[ii.max()] + step / 2
    y0, y1 = ys[jj.min()] - step / 2, ys[jj.max()] + step / 2
    fill = float(seen.sum() * step * step / ((x1 - x0) * (y1 - y0)))
    return {"x": [round(x0 - c[0], 3), round(x1 - c[0], 3)],
            "y": [round(-(y1 - c[1]), 3), round(-(y0 - c[1]), 3)], "rectangular_fill": round(fill, 3)}


def _pads_of(board: ex.Board, ref: str) -> list[dict]:
    return [p for p in board.pads if p["ref"] == ref]


def _antipad(board: ex.Board, layer: str, c: tuple[float, float]) -> float:
    """Smallest radius (0.05 mm steps) at which three quarters of a ring around c lies on GND copper of `layer`
    (return pads and vias beside the via sit on the ring only beyond this radius)."""
    th = np.linspace(0, 2 * math.pi, 48, endpoint=False)
    for r in np.arange(0.2, 1.5, 0.05):
        P = np.column_stack([c[0] + r * np.cos(th), c[1] + r * np.sin(th)])
        if ex.covered(board, layer, P).mean() >= 0.75:
            return round(float(r), 2)
    return float("nan")


def launch(board: ex.Board, ref: str = "U15") -> dict:
    sig = [p for p in _pads_of(board, ref) if p["num"] == "1"][0]
    c = sig["at"]
    gnd = [p for p in _pads_of(board, ref) if p["num"] == "2"]
    pads = [{"layer": "F.Cu" if "F.Cu" in p["layers"] else "B.Cu", "centre": _rel(p["at"], c), "size": list(p["size"])}
            for p in gnd if p["type"] == "smd"]
    vias = [_rel(p["at"], c) + [p["size"][0], p["drill"]] for p in gnd if p["type"] == "thru_hole"]
    voids = {JLC_NAME[l]: _void_box(board, l, c) for l in INNER}
    return {
        "pad": {"centre": [0.0, 0.0], "size": list(sig["size"]), "layer": "F.Cu", "mask_margin": 0.2},
        "ground_pads": pads, "ground_vias": [{"at": v[:2], "pad": v[2], "drill": v[3]} for v in vias],
        "voids": voids, "voids_note": "connected GND-free area around the pad, rectangle of its bounding box, "
                                      "searched to 2.1 mm past the pad centre in x; the void continues to the "
                                      "board edge (the keep-out strip joins it); rectangular_fill is the share "
                                      "of the box it fills",
        "board_edge_x_mm": 2.49,  # Edge.Cuts arc at x 197.96 (read by hand), pad centre at 195.47
        "track_in": {"width": 0.17, "layer": "F.Cu", "direction": "toward +x"},
        "centre_board_mm": [round(c[0], 3), round(c[1], 3)],
    }


def via(board: ex.Board, ref: str) -> dict:
    mine = [p for p in _pads_of(board, ref)]
    sig = [p for p in mine if p["net"] == "/LO"][0]
    c = sig["at"]
    ret = [p for p in mine if p["net"] == "GND"]
    near = []
    for v in board.vias:
        if v["net"] == "GND":
            d = math.hypot(v["at"][0] - c[0], v["at"][1] - c[1])
            if d < 2.2:
                near.append({"at": _rel(v["at"], c), "size": v["size"], "drill": v["drill"], "distance": round(d, 3)})
    near.sort(key=lambda v: v["distance"])
    lo = [s for s in board.segments if s["net"] == "/LO" and any(
        math.hypot(q[0] - c[0], q[1] - c[1]) < 0.02 for q in (s["pts"][0], s["pts"][-1]))]
    tracks = []
    for s in lo:
        a, b = s["pts"][0], s["pts"][-1]
        other = b if math.hypot(a[0] - c[0], a[1] - c[1]) < 0.02 else a
        tracks.append({"layer": s["layer"], "width": s["width"], "toward": _rel(other, c),
                       "length": round(math.hypot(other[0] - c[0], other[1] - c[1]), 3)})
    return {
        "ref": ref, "centre_board_mm": [round(c[0], 3), round(c[1], 3)],
        "pad_diameter": sig["size"][0], "drill": sig["drill"],
        "antipad_radius": {JLC_NAME[l]: _antipad(board, l, c) for l in INNER},
        "return_pads": [{"at": _rel(p["at"], c), "size": p["size"][0], "drill": p["drill"]} for p in ret],
        "nearest_gnd_vias": near[:6],
        "tracks_on_via": sorted(tracks, key=lambda t: t["layer"]),
    }


def main() -> None:
    out = {"frame": "local, mm: x right, y up as the board is seen from the top, origin at the pad or via centre; "
                    "layer names are JLC's (In1.Cu = L2 ... In4.Cu = L5)", "boards": {}}
    for tag, path in BOARDS.items():
        b = ex.Board(ROOT / path)
        out["boards"][tag] = {"board": path, "sma_launch_U15": launch(b),
                              "sma_launch_P1": launch(b, "P1"), "sma_launch_P2": launch(b, "P2"),
                              "lo_vias": {r: via(b, r) for r in ("F1", "F2")}}
    a, b = out["boards"]["2rx"], out["boards"]["1rx"]
    keys = ("pad", "ground_pads", "ground_vias", "voids", "track_in")
    def same(x, y, tol=0.11):
        """Equal, with numbers compared within tol (the void boxes come from a 0.05 mm grid; 0.11 = two cells)."""
        if isinstance(x, dict):
            return x.keys() == y.keys() and all(same(x[k], y[k], tol) for k in x)
        if isinstance(x, list):
            return len(x) == len(y) and all(same(p, q, tol) for p, q in zip(x, y))
        if isinstance(x, (int, float)) and not isinstance(x, bool):
            return abs(x - y) <= tol
        return x == y

    def void_dims(v):
        return {l: None if b is None else {"x": b["x"], "y": b["y"]} for l, b in v.items()}

    out["launches_equal"] = {
        tag: {r: {k: same(void_dims(out["boards"][tag]["sma_launch_" + r][k]) if k == "voids"
                          else out["boards"][tag]["sma_launch_" + r][k],
                          void_dims(out["boards"][tag]["sma_launch_U15"][k]) if k == "voids"
                          else out["boards"][tag]["sma_launch_U15"][k]) for k in keys}
              for r in ("P1", "P2")} for tag in out["boards"]}
    out["boards_match"] = {
        "sma_launch_U15": {k: a["sma_launch_U15"][k] == b["sma_launch_U15"][k]
                           for k in ("pad", "ground_pads", "ground_vias", "voids", "track_in")},
        "lo_vias": {r: {k: a["lo_vias"][r][k] == b["lo_vias"][r][k]
                        for k in ("antipad_radius", "return_pads", "nearest_gnd_vias", "tracks_on_via")}
                    for r in ("F1", "F2")}}
    (HERE / "data").mkdir(exist_ok=True)
    (HERE / "data" / "sim_geometry.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["boards"]["2rx"]["sma_launch_U15"]["voids"]))
    for r in ("F1", "F2"):
        v = out["boards"]["2rx"]["lo_vias"][r]
        print(r, v["antipad_radius"], [t["layer"] + f" {t['width']} mm toward {t['toward']}" for t in v["tracks_on_via"]])
    print("1-RX equals 2-RX:", json.dumps(out["boards_match"]))


if __name__ == "__main__":
    main()
