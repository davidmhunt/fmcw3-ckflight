"""Headless board geometry beyond part positions: the board outline, the saved copper fills per layer, and the pad
extent of every footprint. Read-only, from the same board file and path as `analysis/_shared/board.py` (`board.PCB`).

Added by brd-02 (thermal) as a new shared file, so `board.py` itself is not edited: the plate model needs the outline
(the area that loses heat), the copper planes (the path that spreads it) and each part's pad extent (the board area its
heat enters). Parsed as an S-expression tree, no `pcbnew`.

API:
  read(pcb=PCB)    -> Geometry(outline, fills, pads, copper_layers)
    outline        closed polygon of the Edge.Cuts lines and arcs, mm, board frame (arcs sampled every <= 0.5 mm)
    fills          {copper layer name: [polygon, ...]} of the zones' `filled_polygon`s as saved in the file (a fill
                   that was never refilled reads as it was saved; holes are joined to the outline by slits, so a
                   non-zero winding test of a point is exact)
    pads           {ref: (xmin, ymin, xmax, ymax)} of the footprint's copper pads, mm, board frame (pad rotation
                   included); a footprint with no pad has no entry
    copper_layers  copper layer names in stack order (F.Cu first, B.Cu last), from the file's own layer table
"""
from __future__ import annotations

import functools
import math
import pathlib
import re
from dataclasses import dataclass

from . import board as BD

PCB = BD.PCB
_TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def parse(text: str) -> list:
    """S-expression text -> nested lists of strings (quotes removed)."""
    stack: list[list] = [[]]
    for t in _TOK.findall(text):
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def _kid(node: list, key: str):
    for c in node[1:]:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def _kids(node: list, key: str):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == key]


def _xy(node: list) -> tuple[float, float]:
    return float(node[1]), float(node[2])


def _arc_points(s, m, e, step_mm: float = 0.5) -> list[tuple[float, float]]:
    """Points along the circular arc through start, mid, end (end included, start not)."""
    (x1, y1), (x2, y2), (x3, y3) = s, m, e
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-12:
        return [e]
    ux = ((x1**2 + y1**2) * (y2 - y3) + (x2**2 + y2**2) * (y3 - y1) + (x3**2 + y3**2) * (y1 - y2)) / d
    uy = ((x1**2 + y1**2) * (x3 - x2) + (x2**2 + y2**2) * (x1 - x3) + (x3**2 + y3**2) * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    a1, a2, a3 = (math.atan2(p[1] - uy, p[0] - ux) for p in (s, m, e))
    # sweep from a1 through a2 to a3
    def ccw(a, b):
        return (b - a) % (2 * math.pi)
    sweep = ccw(a1, a3)
    if ccw(a1, a2) > sweep:
        sweep -= 2 * math.pi
    n = max(2, int(math.ceil(abs(sweep) * r / step_mm)))
    return [(ux + r * math.cos(a1 + sweep * k / n), uy + r * math.sin(a1 + sweep * k / n)) for k in range(1, n + 1)]


def _chain(segments: list[list[tuple[float, float]]], tol: float = 0.01) -> list[tuple[float, float]]:
    """Join open polylines end to end into one closed outline (a segment may need reversing)."""
    segs = [list(s) for s in segments]
    out = segs.pop(0)
    while segs:
        end = out[-1]
        for i, s in enumerate(segs):
            if math.dist(s[0], end) < tol:
                out += s[1:]
                break
            if math.dist(s[-1], end) < tol:
                out += list(reversed(s))[1:]
                break
        else:
            raise ValueError(f"Edge.Cuts outline is not closed near {end}")
        segs.pop(i)
    if math.dist(out[0], out[-1]) < tol:
        out.pop()
    return out


def _rot(px: float, py: float, ang_deg: float) -> tuple[float, float]:
    """KiCad footprint frame (y down, angle counter-clockwise on screen) to board offsets."""
    t = math.radians(ang_deg)
    c, s = math.cos(t), math.sin(t)
    return px * c + py * s, -px * s + py * c


@dataclass(frozen=True)
class Geometry:
    outline: list
    fills: dict
    pads: dict
    copper_layers: list


def _outline(tree: list) -> list[tuple[float, float]]:
    segs = []
    for node in tree[1:]:
        if not (isinstance(node, list) and node and node[0] in ("gr_line", "gr_arc")):
            continue
        lay = _kid(node, "layer")
        if not lay or lay[1] != "Edge.Cuts":
            continue
        s, e = _xy(_kid(node, "start")), _xy(_kid(node, "end"))
        segs.append([s, e] if node[0] == "gr_line" else [s, *_arc_points(s, _xy(_kid(node, "mid")), e)])
    return _chain(segs)


def _fills(tree: list) -> dict[str, list]:
    out: dict[str, list] = {}
    for z in _kids(tree, "zone"):
        for fp in _kids(z, "filled_polygon"):
            lay = _kid(fp, "layer")[1]
            pts = [_xy(c) for c in _kids(_kid(fp, "pts"), "xy")]
            if len(pts) >= 3:
                out.setdefault(lay, []).append(pts)
    return out


def _pads(tree: list) -> dict[str, tuple]:
    out: dict[str, tuple] = {}
    for fp in _kids(tree, "footprint"):
        ref = None
        for p in _kids(fp, "property"):
            if p[1] == "Reference":
                ref = p[2]
        if ref is None:
            continue
        at = _kid(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        fang = float(at[3]) if len(at) > 3 else 0.0
        xs, ys = [], []
        for pad in _kids(fp, "pad"):
            lays = _kid(pad, "layers")
            if not lays or not any(str(ly).endswith(".Cu") for ly in lays[1:]):
                continue
            pat, size = _kid(pad, "at"), _kid(pad, "size")
            px, py = float(pat[1]), float(pat[2])
            pang = float(pat[3]) if len(pat) > 3 else 0.0
            w, h = float(size[1]), float(size[2])
            dx, dy = _rot(px, py, fang)
            cx, cy = fx + dx, fy + dy
            t = math.radians(pang)
            c, s = abs(math.cos(t)), abs(math.sin(t))
            hx, hy = (w * c + h * s) / 2, (w * s + h * c) / 2
            xs += [cx - hx, cx + hx]
            ys += [cy - hy, cy + hy]
        if xs:
            out[ref] = (min(xs), min(ys), max(xs), max(ys))
    return out


def _copper_layers(tree: list) -> list[str]:
    lays = _kid(tree, "layers")
    names = [n[1] for n in lays[1:] if isinstance(n, list) and len(n) > 1 and str(n[1]).endswith(".Cu")]
    inner = sorted((n for n in names if n.startswith("In")), key=lambda n: int(n[2:].split(".")[0]))
    return ["F.Cu", *inner, "B.Cu"]


@functools.lru_cache(maxsize=None)
def read(pcb: pathlib.Path = PCB) -> Geometry:
    """Outline, saved copper fills, pad extents and copper layer order of the board file (read-only)."""
    tree = parse(pathlib.Path(pcb).resolve().read_text())
    return Geometry(outline=_outline(tree), fills=_fills(tree), pads=_pads(tree), copper_layers=_copper_layers(tree))


def polygon_area(pts) -> float:
    """Shoelace area of a closed polygon, mm^2 (absolute)."""
    a = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        a += x1 * y2 - x2 * y1
    return abs(a) / 2
