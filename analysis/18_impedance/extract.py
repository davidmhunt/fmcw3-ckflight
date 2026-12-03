#!/usr/bin/env python3
"""rf-02 step 1: read the board file and list every RF segment with what surrounds it.

    ./run uv run python analysis/18_impedance/extract.py [--project kicad|kicad-1rx] [--out DIR]

For each RF net of the rf-01 chain (analysis/17_rf_chain/chain.yaml, or chain_1rx.yaml for
kicad-1rx/): VCO to SMA (TX), LO, both receive paths, balun to mixer, the PLL feed. Per segment:

  layer, width, length (mm), start and end;
  gap     measured gap from the track edge to same-layer GND copper on each side (left/right of the
          direction of travel on the board image, y down), from the filled zones (plus GND pads,
          GND tracks and GND via annuli on that layer); perpendicular rays every STEP mm along the
          segment, search range GAP_RANGE mm; min, median and the share of the length with ground
          copper in range;
  ref     the reference plane(s): the nearest copper layer(s) toward the board centre (F.Cu -> In1.Cu,
          B.Cu -> In4.Cu, an inner layer -> both neighbours), the dielectric thickness and Dk from
          the board stackup, the share of the strip (track width) under the segment that is GND
          copper on that layer, the uncovered intervals along the segment, and other-net tracks
          on that layer under it;
  stitch  GND vias beside the run (collinear segments joined) within VIA_RANGE mm: count, nearest
          lateral distance and the largest spacing along the run, per side.

Nothing here is a judgement: widths, gaps and spacings are measured, impedance is step 2 onward.
Reads the board file only (never written). Output: data/extract_<2rx|1rx>.json and
data/segments_<2rx|1rx>.csv beside this file (deterministic: no timestamps).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml
from matplotlib.path import Path as MPath

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

from sexpr import find, findall, parse  # noqa: E402

STEP = 0.1          # mm between samples along a segment
GAP_RANGE = 3.0     # mm, ray length when looking for same-layer ground copper
VIA_RANGE = 2.5     # mm, lateral reach when counting stitching vias beside a run
COVER_OK = 0.999    # share of strip samples that must lie on GND copper to call the plane unbroken
COLINEAR = math.sin(math.radians(1.0))

CHAIN = {"kicad": "chain.yaml", "kicad-1rx": "chain_1rx.yaml"}
TAG = {"kicad": "2rx", "kicad-1rx": "1rx"}
# stage groups that are not RF paths (supply and enable pins, resistive loads)
SKIP_GROUPS = ("bias", "load")


# ----------------------------------------------------------------------------- board reading

def _xy(node: list) -> tuple[float, float]:
    return float(node[1]), float(node[2])


def _rot(x: float, y: float, deg: float) -> tuple[float, float]:
    """KiCad angles are counter-clockwise on screen with y down."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return x * c + y * s, -x * s + y * c


def _circle(cx: float, cy: float, r: float, n: int = 16) -> np.ndarray:
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.column_stack([cx + r * np.cos(t), cy + r * np.sin(t)])


def _rect(cx: float, cy: float, w: float, h: float, deg: float) -> np.ndarray:
    pts = []
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        dx, dy = _rot(sx * w / 2, sy * h / 2, deg)
        pts.append((cx + dx, cy + dy))
    return np.array(pts)


def _track_poly(p: tuple, q: tuple, w: float) -> np.ndarray:
    dx, dy = q[0] - p[0], q[1] - p[1]
    n = math.hypot(dx, dy)
    if n == 0:
        return _circle(p[0], p[1], w / 2)
    ux, uy = dx / n, dy / n
    nx, ny = -uy * w / 2, ux * w / 2
    return np.array([(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny),
                     (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)])


def _arc_points(s: tuple, m: tuple, e: tuple, n: int = 24) -> list[tuple[float, float]]:
    """Polyline through an arc given by start, mid and end."""
    ax, ay = s
    bx, by = m
    cx, cy = e
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [s, e]
    ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    a0, a1, a2 = (math.atan2(y - uy, x - ux) for x, y in (s, m, e))
    # choose the direction that passes through the mid point
    def norm(a: float) -> float:
        return a % (2 * math.pi)
    ccw = norm(a1 - a0) < norm(a2 - a0)
    span = norm(a2 - a0) if ccw else -norm(a0 - a2)
    return [(ux + r * math.cos(a0 + span * i / n), uy + r * math.sin(a0 + span * i / n))
            for i in range(n + 1)]


class Board:
    """What the extractor needs from a .kicad_pcb, read headless."""

    def __init__(self, path: Path):
        self.path = Path(path)
        tree = parse(self.path.read_text())
        lay = find(tree, "layers")
        self.copper = [c[1] for c in lay[1:] if isinstance(c, list) and c[1].endswith(".Cu")]
        self._stackup(tree)
        self.segments: list[dict] = []
        for kind in ("segment", "arc"):
            for s in findall(tree, kind):
                st, en = _xy(find(s, "start")), _xy(find(s, "end"))
                pts = [st, en] if kind == "segment" else _arc_points(st, _xy(find(s, "mid")), en)
                self.segments.append({
                    "net": find(s, "net")[1], "layer": find(s, "layer")[1],
                    "width": float(find(s, "width")[1]), "pts": pts, "arc": kind == "arc",
                    "uuid": (find(s, "uuid") or [None, ""])[1]})
        self.vias: list[dict] = []
        for v in findall(tree, "via"):
            self.vias.append({"net": find(v, "net")[1], "at": _xy(find(v, "at")),
                              "size": float(find(v, "size")[1]), "drill": float(find(v, "drill")[1]),
                              "layers": list(find(v, "layers")[1:])})
        self.pads: list[dict] = []
        for fp in findall(tree, "footprint"):
            ref = next((p[2] for p in findall(fp, "property") if p[1] == "Reference"), "?")
            at = find(fp, "at")
            fx, fy = float(at[1]), float(at[2])
            fa = float(at[3]) if len(at) > 3 else 0.0
            for pd in findall(fp, "pad"):
                pat = find(pd, "at")
                px, py = float(pat[1]), float(pat[2])
                pa = float(pat[3]) if len(pat) > 3 else fa     # pad angle is absolute in the file
                dx, dy = _rot(px, py, fa)
                cx, cy = fx + dx, fy + dy
                sz = find(pd, "size")
                w, h = float(sz[1]), float(sz[2])
                shape = pd[3]
                poly = _circle(cx, cy, w / 2) if shape == "circle" else _rect(cx, cy, w, h, pa)
                layers = list(find(pd, "layers")[1:])
                net = (find(pd, "net") or [None, ""])[1]
                dr = find(pd, "drill")
                drill = float(next((x for x in dr[1:] if x not in ("oval",)), 0)) if dr else 0.0
                self.pads.append({"ref": ref, "num": pd[1], "type": pd[2], "shape": shape, "drill": drill,
                                  "at": (cx, cy), "size": (w, h), "angle": pa, "layers": layers,
                                  "net": net, "poly": poly})
        # filled zones: (layer, net) -> list of polygons (N,2)
        self.fills: dict[tuple[str, str], list[np.ndarray]] = defaultdict(list)
        for z in findall(tree, "zone"):
            net = (find(z, "net") or [None, ""])[1]
            for f in findall(z, "filled_polygon"):
                lyr = find(f, "layer")[1]
                pts = find(f, "pts")
                arr = np.array([(float(p[1]), float(p[2])) for p in pts[1:]
                                if isinstance(p, list) and p and p[0] == "xy"])
                if len(arr) >= 3:
                    self.fills[(lyr, net)].append(arr)
        self._paths: dict[int, MPath] = {}

    def _stackup(self, tree: list) -> None:
        stack = find(find(tree, "setup"), "stackup")
        items = []
        for l in findall(stack, "layer"):
            typ = find(l, "type")[1]
            th = find(l, "thickness")
            items.append({"name": l[1], "type": typ,
                          "thickness": float(th[1]) if th else None,
                          "epsilon_r": float(find(l, "epsilon_r")[1]) if find(l, "epsilon_r") else None,
                          "loss_tangent": float(find(l, "loss_tangent")[1]) if find(l, "loss_tangent") else None,
                          "material": find(l, "material")[1] if find(l, "material") else None})
        self.stackup = items
        # dielectric between consecutive copper layers
        self.between: dict[tuple[str, str], dict] = {}
        cu = [i for i in items if i["type"] == "copper"]
        for a, b in zip(cu, cu[1:]):
            ia, ib = items.index(a), items.index(b)
            d = [x for x in items[ia + 1:ib]]
            self.between[(a["name"], b["name"])] = {
                "thickness": round(sum(x["thickness"] for x in d), 4),
                "epsilon_r": d[0]["epsilon_r"], "loss_tangent": d[0]["loss_tangent"],
                "layers": [x["name"] for x in d]}
        self.cu_thickness = {c["name"]: c["thickness"] for c in cu}

    def path_of(self, poly: np.ndarray) -> MPath:
        k = id(poly)
        if k not in self._paths:
            self._paths[k] = MPath(poly)
        return self._paths[k]

    def gnd_polys(self, layer: str, net: str = "GND") -> list[np.ndarray]:
        return self.fills.get((layer, net), [])

    def gnd_copper_edges(self, layer: str, window: tuple[float, float, float, float]) -> np.ndarray:
        """Edges (E,4) of every GND copper shape on `layer` that touches the window."""
        x0, y0, x1, y1 = window
        shapes: list[np.ndarray] = list(self.gnd_polys(layer))
        for p in self.pads:
            if p["net"] == "GND" and (layer in p["layers"] or "*.Cu" in p["layers"]):
                shapes.append(p["poly"])
        for s in self.segments:
            if s["net"] == "GND" and s["layer"] == layer:
                for a, b in zip(s["pts"], s["pts"][1:]):
                    shapes.append(_track_poly(a, b, s["width"]))
        if layer in ("F.Cu", "B.Cu"):
            for v in self.vias:
                if v["net"] == "GND" and layer in v["layers"]:
                    shapes.append(_circle(v["at"][0], v["at"][1], v["size"] / 2))
        out = []
        for poly in shapes:
            if (poly[:, 0].max() < x0 or poly[:, 0].min() > x1
                    or poly[:, 1].max() < y0 or poly[:, 1].min() > y1):
                continue
            nxt = np.roll(poly, -1, axis=0)
            e = np.hstack([poly, nxt])
            keep = ((np.maximum(e[:, 0], e[:, 2]) >= x0) & (np.minimum(e[:, 0], e[:, 2]) <= x1)
                    & (np.maximum(e[:, 1], e[:, 3]) >= y0) & (np.minimum(e[:, 1], e[:, 3]) <= y1))
            out.append(e[keep])
        return np.vstack(out) if out else np.zeros((0, 4))


# ----------------------------------------------------------------------------- geometry

def polyline_length(pts: list) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def sample_polyline(pts: list, step: float = STEP):
    """Points (S,2), unit tangents (S,2) and arc-length positions (S,) every ~step, ends included."""
    total = polyline_length(pts)
    n = max(int(math.ceil(total / step)), 1)
    ts = np.linspace(0, total, n + 1)
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    P, T = [], []
    for t in ts:
        i = min(max(np.searchsorted(cum, t, side="right") - 1, 0), len(pts) - 2)
        a, b = pts[i], pts[i + 1]
        d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
        f = (t - cum[i]) / d
        P.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))
        T.append(((b[0] - a[0]) / d, (b[1] - a[1]) / d))
    return np.array(P), np.array(T), ts


def left_normal(T: np.ndarray) -> np.ndarray:
    """Left of the direction of travel on the board image (y down): (dy, -dx)."""
    return np.column_stack([T[:, 1], -T[:, 0]])


def ray_distances(P: np.ndarray, N: np.ndarray, edges: np.ndarray, cap: float) -> np.ndarray:
    """Distance from each P along N to the nearest edge; inf beyond cap."""
    out = np.full(len(P), np.inf)
    if len(edges) == 0:
        return out
    a = edges[:, 0:2]
    e = edges[:, 2:4] - a
    for i in range(len(P)):
        p, n = P[i], N[i]
        den = n[0] * e[:, 1] - n[1] * e[:, 0]
        ap = a - p
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (ap[:, 0] * e[:, 1] - ap[:, 1] * e[:, 0]) / den
            u = (ap[:, 0] * n[1] - ap[:, 1] * n[0]) / den
        ok = (np.abs(den) > 1e-12) & (s > 1e-9) & (s <= cap) & (u >= 0) & (u <= 1)
        if ok.any():
            out[i] = s[ok].min()
    return out


def covered(board: Board, layer: str, P: np.ndarray) -> np.ndarray:
    """True where P lies on GND filled copper of `layer`."""
    res = np.zeros(len(P), dtype=bool)
    for poly in board.gnd_polys(layer):
        if (P[:, 0].max() < poly[:, 0].min() or P[:, 0].min() > poly[:, 0].max()
                or P[:, 1].max() < poly[:, 1].min() or P[:, 1].min() > poly[:, 1].max()):
            continue
        res |= board.path_of(poly).contains_points(P)
    return res


def intervals(mask_bad: np.ndarray, ts: np.ndarray) -> list[list[float]]:
    out, start = [], None
    for i, bad in enumerate(mask_bad):
        if bad and start is None:
            start = ts[i]
        if not bad and start is not None:
            out.append([round(float(start), 3), round(float(ts[i - 1]), 3)])
            start = None
    if start is not None:
        out.append([round(float(start), 3), round(float(ts[-1]), 3)])
    return out


# ----------------------------------------------------------------------------- per segment

def ref_layers(board: Board, layer: str) -> list[str]:
    i = board.copper.index(layer)
    if i == 0:
        return [board.copper[1]]
    if i == len(board.copper) - 1:
        return [board.copper[-2]]
    return [board.copper[i - 1], board.copper[i + 1]]


def dielectric_to(board: Board, a: str, b: str) -> dict:
    key = (a, b) if (a, b) in board.between else (b, a)
    d = board.between.get(key)
    return {"thickness_mm": d["thickness"], "epsilon_r": d["epsilon_r"],
            "tan_d": d["loss_tangent"]} if d else {}


def measure_gap(board: Board, seg: dict) -> dict:
    P, T, ts = sample_polyline(seg["pts"])
    xs = [p[0] for p in seg["pts"]]
    ys = [p[1] for p in seg["pts"]]
    win = (min(xs) - GAP_RANGE, min(ys) - GAP_RANGE, max(xs) + GAP_RANGE, max(ys) + GAP_RANGE)
    edges = board.gnd_copper_edges(seg["layer"], win)
    L = left_normal(T)
    res = {}
    for side, N in (("left", L), ("right", -L)):
        d = ray_distances(P, N, edges, GAP_RANGE + seg["width"] / 2)
        gap = np.where(np.isfinite(d), d - seg["width"] / 2, np.inf)
        fin = np.isfinite(gap)
        res[side] = {
            "min_mm": round(float(gap.min()), 3) if fin.any() else None,
            "median_mm": round(float(np.median(gap)), 3) if np.isfinite(np.median(gap)) else None,
            "max_in_range_mm": round(float(gap[fin].max()), 3) if fin.any() else None,
            "share_with_ground": round(float(fin.mean()), 3)}
    return res


def measure_reference(board: Board, seg: dict) -> list[dict]:
    P, T, ts = sample_polyline(seg["pts"])
    N = left_normal(T)
    half = seg["width"] / 2
    out = []
    for ref in ref_layers(board, seg["layer"]):
        ok = np.ones(len(P), dtype=bool)
        for off in (-half, 0.0, half):
            ok &= covered(board, ref, P + N * off)
        # other-net copper tracks of that layer crossing the strip
        others = []
        for s in board.segments:
            if s["layer"] != ref or s["net"] == "GND":
                continue
            for a, b in zip(s["pts"], s["pts"][1:]):
                poly = _track_poly(a, b, s["width"])
                if (poly[:, 0].max() < P[:, 0].min() - half or poly[:, 0].min() > P[:, 0].max() + half
                        or poly[:, 1].max() < P[:, 1].min() - half or poly[:, 1].min() > P[:, 1].max() + half):
                    continue
                if MPath(poly).contains_points(P).any():
                    others.append(s["net"])
        out.append({
            "layer": ref, **dielectric_to(board, seg["layer"], ref),
            "gnd_cover": round(float(ok.mean()), 4),
            "unbroken": bool(ok.mean() >= COVER_OK and not others),
            "uncovered_mm": intervals(~ok, ts),
            "other_net_tracks": sorted(set(others))})
    return out


def build_runs(segs: list[dict]) -> list[list[int]]:
    """Group straight, touching, collinear segments of one net, layer and width."""
    parent = list(range(len(segs)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def key(p: tuple) -> tuple:
        return (round(p[0], 3), round(p[1], 3))

    ends: dict[tuple, list[int]] = defaultdict(list)
    for i, s in enumerate(segs):
        if s["arc"]:
            continue
        for p in (s["pts"][0], s["pts"][-1]):
            ends[(s["layer"], s["width"], key(p))].append(i)
    for idxs in ends.values():
        for a in idxs:
            for b in idxs:
                if a < b:
                    da = np.subtract(segs[a]["pts"][-1], segs[a]["pts"][0])
                    db = np.subtract(segs[b]["pts"][-1], segs[b]["pts"][0])
                    la, lb = np.hypot(*da), np.hypot(*db)
                    if la and lb and abs(da[0] * db[1] - da[1] * db[0]) / (la * lb) < COLINEAR:
                        parent[root(a)] = root(b)
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(segs)):
        groups[root(i)].append(i)
    return sorted(groups.values(), key=min)


def stitching(board: Board, run: list[dict]) -> dict:
    """GND vias beside a straight run: count, nearest and largest spacing per side."""
    pts = [p for s in run for p in (s["pts"][0], s["pts"][-1])]
    a = np.array(pts)
    # run axis from the two extreme points along the first segment's direction
    d0 = np.subtract(run[0]["pts"][-1], run[0]["pts"][0])
    n0 = np.hypot(*d0)
    if n0 == 0 or any(s["arc"] for s in run):
        # arcs: use the chord of the whole polyline, spacing is approximate
        d0 = np.subtract(run[-1]["pts"][-1], run[0]["pts"][0])
        n0 = np.hypot(*d0) or 1.0
    u = d0 / n0
    t_all = (a - a[0]) @ u
    origin = a[int(np.argmin(t_all))]
    length = float(t_all.max() - t_all.min())
    left = np.array([u[1], -u[0]])
    res = {"length_mm": round(length, 3)}
    layer = run[0]["layer"]
    for side, sign in (("left", 1.0), ("right", -1.0)):
        found = []
        for v in board.vias:
            if v["net"] != "GND" or (layer not in v["layers"]):
                continue
            rel = np.subtract(v["at"], origin)
            t = float(rel @ u)
            lat = float(rel @ left) * sign
            if -0.5 <= t <= length + 0.5 and 0 < lat <= VIA_RANGE:
                found.append((t, lat))
        found.sort()
        ts = [t for t, _ in found]
        bounds = [0.0] + [min(max(t, 0.0), length) for t in ts] + [length]
        res[side] = {
            "count": len(found),
            "nearest_lateral_mm": round(min(l for _, l in found), 3) if found else None,
            "max_spacing_mm": round(max(np.diff(bounds)), 3) if found else None,
            "positions_mm": [round(t, 3) for t in ts]}
    return res


def signal_via_info(board: Board, net: str) -> list[dict]:
    gv = [v for v in board.vias if v["net"] == "GND"]
    out = []
    for v in board.vias:
        if v["net"] != net:
            continue
        d = sorted(math.hypot(g["at"][0] - v["at"][0], g["at"][1] - v["at"][1]) for g in gv)
        out.append({"kind": "via", "at": [round(v["at"][0], 3), round(v["at"][1], 3)],
                    "size_mm": v["size"], "drill_mm": v["drill"], "layers": v["layers"],
                    "nearest_gnd_vias_mm": [round(x, 3) for x in d[:4]]})
    # through-hole pads on the net carry the signal between layers too (F1 and F2 on /LO are
    # footprints named "Via")
    for p in board.pads:
        if p["net"] == net and p["type"] == "thru_hole":
            d = sorted(math.hypot(g["at"][0] - p["at"][0], g["at"][1] - p["at"][1]) for g in gv)
            out.append({"kind": "through-hole pad", "ref": p["ref"], "pad": p["num"],
                        "at": [round(p["at"][0], 3), round(p["at"][1], 3)],
                        "size_mm": p["size"][0], "drill_mm": p["drill"], "layers": p["layers"],
                        "nearest_gnd_vias_mm": [round(x, 3) for x in d[:4]]})
    return out


def on_pad(board: Board, seg: dict) -> dict:
    """Share of the segment lying inside pads of its own net on its layer (a track drawn over an
    edge-launch or terminal pad is the pad, not a line)."""
    P, _, ts = sample_polyline(seg["pts"])
    inside = np.zeros(len(P), dtype=bool)
    refs = set()
    for p in board.pads:
        if p["net"] == seg["net"] and (seg["layer"] in p["layers"] or "*.Cu" in p["layers"]):
            m = MPath(p["poly"]).contains_points(P)
            if m.any():
                inside |= m
                refs.add(f"{p['ref']}.{p['num']}")
    return {"share": round(float(inside.mean()), 3), "pads": sorted(refs),
            "inside_mm": intervals(inside, ts)}


# ----------------------------------------------------------------------------- RF nets

def rf_nets(project: str) -> dict[str, dict]:
    """net -> {paths, stages}: every net of a signal port of a stage up to the mixer inputs."""
    chain = yaml.safe_load((ROOT / "analysis" / "17_rf_chain" / CHAIN[project]).read_text())
    nets: dict[str, dict] = {}
    for path, stage_ids in chain["paths"].items():
        if "mixer" in stage_ids:        # the RF part ends at the mixer inputs; IF and ADC are rf-05/par-16
            stage_ids = stage_ids[:stage_ids.index("mixer") + 1]
        for sid in stage_ids:
            stg = chain["stages"][sid]
            for group, pins in (stg.get("ports") or {}).items():
                if group in SKIP_GROUPS or group.startswith("out_if"):
                    continue
                for pin, net in pins.items():
                    e = nets.setdefault(net, {"paths": [], "stages": [], "pins": []})
                    if pin not in e["pins"]:
                        e["pins"].append(pin)
                    if path not in e["paths"]:
                        e["paths"].append(path)
                    tag = f"{sid}.{group}"
                    if tag not in e["stages"]:
                        e["stages"].append(tag)
    return nets


def board_net_name(board: Board, net: str, pins: list[str]) -> tuple[str, str]:
    """The board file is not always in step with the schematic (U12 is still the old three-pad
    footprint, the 1-RX baluns still the Johanson ones): the schematic net name can be absent from
    the board, or differ. Find the board net by the pads of the net's pins in the chain file,
    majority vote, ignoring GND and unconnected pads. Returns (board net, note)."""
    lookup: dict[tuple[str, str], set[str]] = defaultdict(set)
    for p in board.pads:
        if p["net"] and p["net"] != "GND":
            lookup[(p["ref"], p["num"])].add(p["net"])
    votes: dict[str, int] = defaultdict(int)
    for pin in pins:
        ref, num = pin.split(".", 1)
        for n in lookup.get((ref, num), ()):
            votes[n] += 1
    if not votes:
        return net, ""
    best = max(votes.values())
    top = sorted(n for n, v in votes.items() if v == best)
    pick = net if net in top else top[0]
    if pick == net:
        return net, ""
    return pick, f"board net is {pick!r}: the board file is not in step with the schematic"


def not_fitted_nets(project: str, nets: dict) -> set[str]:
    """1-RX board: the receive chain 2 nets of the 2-RX chain that this board does not carry."""
    if project != "kicad-1rx":
        return set()
    two = rf_nets("kicad")
    return {n for n, e in two.items() if "rx_p2" in e["paths"] and n not in nets}


def extract(project: str = "kicad") -> dict:
    from project import resolve_or_exit
    prj = resolve_or_exit(project)
    board = Board(prj.pcb)
    nets = rf_nets(project)
    unfitted = not_fitted_nets(project, nets)
    two = rf_nets("kicad") if unfitted else {}
    for n in unfitted:
        nets[n] = {"paths": ["rx_p2"], "stages": ["not fitted on this board"],
                   "pins": two[n]["pins"]}
    resolved = {n: board_net_name(board, n, e["pins"]) for n, e in nets.items()}
    by_net: dict[str, list[dict]] = defaultdict(list)
    for s in board.segments:
        by_net[s["net"]].append(s)
    out_nets = []
    for net in sorted(nets):
        bnet, bnote = resolved[net]
        segs = sorted(by_net.get(bnet, []), key=lambda s: (s["layer"], s["pts"][0]))
        runs = build_runs(segs)
        run_of = {i: r for r, idxs in enumerate(runs) for i in idxs}
        run_stats = [stitching(board, [segs[i] for i in idxs]) for idxs in runs]
        rows = []
        for i, s in enumerate(segs):
            rows.append({
                "layer": s["layer"], "width_mm": s["width"],
                "length_mm": round(polyline_length(s["pts"]), 3), "arc": s["arc"],
                "start": [round(s["pts"][0][0], 3), round(s["pts"][0][1], 3)],
                "end": [round(s["pts"][-1][0], 3), round(s["pts"][-1][1], 3)],
                "gap": measure_gap(board, s), "reference": measure_reference(board, s),
                "on_own_pad": on_pad(board, s),
                "run": run_of[i]})
        pads = [{"ref": p["ref"], "pad": p["num"], "layer": p["layers"][0], "at": [round(p["at"][0], 3), round(p["at"][1], 3)],
                 "size_mm": list(p["size"]), "angle": p["angle"]}
                for p in board.pads if p["net"] == bnet]
        by_layer: dict[str, float] = defaultdict(float)
        for r in rows:
            by_layer[r["layer"]] += r["length_mm"]
        out_nets.append({
            "net": net, "board_net": bnet,
            "status": "not fitted" if net in unfitted else "fitted",
            "paths": nets[net]["paths"], "stages": nets[net]["stages"],
            "segment_count": len(rows),
            "length_by_layer_mm": {k: round(v, 3) for k, v in sorted(by_layer.items())},
            "segments": rows,
            "runs": [{"segments": idxs, "layer": segs[idxs[0]]["layer"],
                      "width_mm": segs[idxs[0]]["width"], **run_stats[r]}
                     for r, idxs in enumerate(runs)],
            "vias": signal_via_info(board, bnet), "pads": pads,
            "note": "; ".join(x for x in (
                bnote, "" if (rows or net in unfitted) else "no copper track: the net is pad to pad")
                if x)})
    return {
        "board": str(prj.pcb.relative_to(ROOT)), "project": project,
        "settings": {"step_mm": STEP, "gap_range_mm": GAP_RANGE, "via_range_mm": VIA_RANGE,
                     "cover_ok": COVER_OK},
        "copper_layers": board.copper,
        "stackup": [i for i in board.stackup if i["type"] in ("copper", "prepreg", "core")],
        "nets": out_nets}


def write(data: dict, outdir: Path) -> tuple[Path, Path]:
    tag = TAG[data["project"]]
    outdir.mkdir(parents=True, exist_ok=True)
    jp = outdir / f"extract_{tag}.json"
    jp.write_text(json.dumps(data, indent=1) + "\n")
    cp = outdir / f"segments_{tag}.csv"
    cols = ["net", "status", "paths", "layer", "width_mm", "length_mm", "start", "end",
            "gap_left_min_mm", "gap_left_median_mm", "gap_right_min_mm", "gap_right_median_mm",
            "on_own_pad_share", "ref_layer", "ref_h_mm", "ref_er", "ref_gnd_cover", "ref_unbroken",
            "stitch_left_n", "stitch_left_max_spacing_mm", "stitch_right_n", "stitch_right_max_spacing_mm"]
    with cp.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for n in data["nets"]:
            if not n["segments"]:
                w.writerow([n["net"], n["status"], "+".join(n["paths"])] + [""] * (len(cols) - 3))
            for s in n["segments"]:
                ref = s["reference"][0]
                run = n["runs"][s["run"]]
                w.writerow([n["net"], n["status"], "+".join(n["paths"]), s["layer"], s["width_mm"],
                            s["length_mm"], s["start"], s["end"],
                            s["gap"]["left"]["min_mm"], s["gap"]["left"]["median_mm"],
                            s["gap"]["right"]["min_mm"], s["gap"]["right"]["median_mm"],
                            s["on_own_pad"]["share"],
                            "+".join(r["layer"] for r in s["reference"]),
                            ref.get("thickness_mm"), ref.get("epsilon_r"),
                            min(r["gnd_cover"] for r in s["reference"]),
                            all(r["unbroken"] for r in s["reference"]),
                            run["left"]["count"], run["left"]["max_spacing_mm"],
                            run["right"]["count"], run["right"]["max_spacing_mm"]])
    return jp, cp


def summary(data: dict) -> str:
    lines = [f"{data['board']}: {len(data['nets'])} RF nets"]
    for n in data["nets"]:
        lens = ", ".join(f"{k} {v:.2f}" for k, v in n["length_by_layer_mm"].items()) or "-"
        lines.append(f"  {n['net']:<28} {n['status']:<10} {n['segment_count']:>3} seg  {lens} mm"
                     f"{'  ' + n['note'] if n['note'] else ''}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", default="kicad")
    ap.add_argument("--out", default=str(HERE / "data"))
    args = ap.parse_args(argv)
    data = extract(args.project)
    jp, cp = write(data, Path(args.out))
    print(summary(data))
    print(f"wrote {jp.relative_to(ROOT) if jp.is_relative_to(ROOT) else jp} and {cp.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
