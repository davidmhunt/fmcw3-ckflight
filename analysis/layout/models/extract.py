"""LAY-01: read the board file headless and compare its parts with the netlist.

`read_board()` parses `kicad/fmcw3.kicad_pcb` as text (read-only, no `pcbnew`) into plain dataclasses:
tracks (segments and arcs), vias, pads (absolute position, size, layers, net, mask margin), filled zones
(outline and filled polygons per layer), mask openings (pad openings with their margin, drawn mask shapes,
untented vias) and the board file's own stackup and mask settings. Coordinates are mm in the board frame
(y grows downward), angles are degrees as KiCad stores them.

`compare()` joins the footprints with the netlist. A part is "no geometry yet" when it
  - is in the netlist but not on the board (`missing`),
  - sits on a footprint of another name than the netlist's (`outdated_footprint`),
  - lacks a pad for a netlist pin (`pin_without_pad`), or
  - has a pad on a different net than the netlist puts on that pin (`net_differs`).
Every later evaluation that needs such a part calls `no_geometry(...)` and says so. A footprint on the
board with no netlist part is listed as `extra_on_board` (it carries copper, not a schematic part).

Run `./run uv run python analysis/layout/models/extract.py` for the summary.
"""
from __future__ import annotations

import functools
import math
import pathlib
import re
import sys
from dataclasses import dataclass, field
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PCB = ROOT / "kicad" / "fmcw3.kicad_pcb"

_TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')


# ---------------------------------------------------------------- s-expression reader
def parse_sexpr(text: str) -> list:
    """Nested lists of strings; a quoted token is returned without its quotes."""
    stack: list[list] = [[]]
    for tk in _TOK.findall(text):
        if tk == "(":
            stack.append([])
        elif tk == ")":
            done = stack.pop()
            stack[-1].append(done)
        elif tk[0] == '"':
            stack[-1].append(tk[1:-1].replace('\\"', '"').replace("\\\\", "\\"))
        else:
            stack[-1].append(tk)
    return stack[0][0]


def _kids(node: list | None, key: str) -> list[list]:
    return [c for c in (node or []) if isinstance(c, list) and c and c[0] == key]


def _kid(node: list | None, key: str) -> list | None:
    k = _kids(node or [], key)
    return k[0] if k else None


def _f(node: list | None, i: int = 1, default: float = 0.0) -> float:
    return float(node[i]) if node and len(node) > i else default


def _xy(node: list | None) -> tuple[float, float]:
    return (float(node[1]), float(node[2])) if node else (0.0, 0.0)


# ---------------------------------------------------------------- records
@dataclass
class Track:
    kind: str                      # "segment" | "arc"
    layer: str
    net: str
    width: float
    start: tuple[float, float]
    end: tuple[float, float]
    mid: tuple[float, float] | None = None

    @property
    def length(self) -> float:
        if self.kind == "segment":
            return math.dist(self.start, self.end)
        return _arc_length(self.start, self.mid, self.end)


@dataclass
class Via:
    at: tuple[float, float]
    size: float
    drill: float
    layers: tuple[str, str]
    net: str
    tented_front: bool
    tented_back: bool
    kind: str = "through"          # "through" | "blind" | "micro"


@dataclass
class Pad:
    ref: str
    number: str
    kind: str                      # smd | thru_hole | np_thru_hole | connect
    shape: str
    at: tuple[float, float]
    angle: float
    size: tuple[float, float]      # as stored, before the pad angle
    layers: tuple[str, ...]
    net: str
    drill: float | None
    mask_margin: float | None      # pad's own solder_mask_margin, else None (footprint / board value applies)
    bbox: tuple[float, float, float, float]  # xmin, ymin, xmax, ymax of the copper, board frame
    function: str = ""             # the board file's pinfunction (the symbol's pin name)
    ptype: str = ""                # the board file's pintype (power_in, passive, ...)
    form: str = ""                 # the pad's shape word as the file spells it (circle, rect, roundrect, oval, custom)

    @property
    def mask_open_layers(self) -> list[str]:
        out = []
        for ly in self.layers:
            if ly in ("F.Mask", "B.Mask"):
                out.append(ly)
            elif ly == "*.Mask":
                out += ["F.Mask", "B.Mask"]
        return out


@dataclass
class Footprint:
    ref: str
    lib_id: str
    name: str                      # lib_id without the library
    layer: str
    at: tuple[float, float]
    angle: float
    pads: list[Pad] = field(default_factory=list)
    mask_margin: float | None = None

    @property
    def bottom(self) -> bool:
        return self.layer.startswith("B.")


@dataclass
class Zone:
    net: str
    layers: tuple[str, ...]
    name: str
    keepout: bool
    outline: list[tuple[float, float]]
    filled: dict[str, list[list[tuple[float, float]]]]   # layer -> polygons (empty if not filled)

    def filled_area(self, layer: str) -> float:
        return sum(abs(_shoelace(p)) for p in self.filled.get(layer, []))


@dataclass
class MaskOpening:
    layer: str                     # F.Mask | B.Mask
    source: str                    # pad | shape | via
    ref: str | None
    net: str | None
    bbox: tuple[float, float, float, float]
    margin: float = 0.0
    # exact shape in the board frame, for a point test (`models/lines.py`):
    #   ("line", start, end, width) | ("arc", start, mid, end, width) | ("circle", centre, radius, width, filled)
    #   ("poly", points, width, filled) | ("rect", corners, width, filled)
    #   ("pad", centre, angle, (w, h), shape, margin) | ("via", centre, radius); None: only the bbox is known
    geom: tuple | None = None


@dataclass
class Board:
    path: str
    footprints: dict[str, Footprint]
    tracks: list[Track]
    vias: list[Via]
    zones: list[Zone]
    mask_openings: list[MaskOpening]
    nets: list[str]
    stackup: list[dict[str, Any]]
    copper_layers: list[str]
    thickness: float
    mask_clearance: float          # setup pad_to_mask_clearance
    tenting: dict[str, bool]
    edge_bbox: tuple[float, float, float, float] | None

    @property
    def pads(self) -> list[Pad]:
        return [p for fp in self.footprints.values() for p in fp.pads]


# ---------------------------------------------------------------- geometry helpers
def _shoelace(poly: list[tuple[float, float]]) -> float:
    a = 0.0
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        a += x1 * y2 - x2 * y1
    return a / 2.0


def _circle3(p1, p2, p3):
    ax, ay = p1
    bx, by = p2
    cx, cy = p3
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    return (ux, uy), math.dist((ux, uy), p1)


def _arc_length(start, mid, end) -> float:
    c = _circle3(start, mid, end)
    if c is None:
        return math.dist(start, end)
    (cx, cy), r = c
    a1 = math.atan2(start[1] - cy, start[0] - cx)
    a2 = math.atan2(mid[1] - cy, mid[0] - cx)
    a3 = math.atan2(end[1] - cy, end[0] - cx)

    def ccw(a, b):
        return (b - a) % (2 * math.pi)

    sweep = ccw(a1, a3) if ccw(a1, a2) <= ccw(a1, a3) else 2 * math.pi - ccw(a1, a3)
    return r * sweep


def _rot(px: float, py: float, deg: float) -> tuple[float, float]:
    """KiCad's rotation of a local offset (y down, positive angle counter-clockwise on screen)."""
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return px * c + py * s, -px * s + py * c


def _to_board(fp_at, fp_ang, px, py):
    dx, dy = _rot(px, py, fp_ang)
    return fp_at[0] + dx, fp_at[1] + dy


def _pad_bbox(at, angle, size, shape) -> tuple[float, float, float, float]:
    w, h = size
    if shape == "circle":
        hx = hy = max(w, h) / 2
    else:
        t = math.radians(angle)
        c, s = abs(math.cos(t)), abs(math.sin(t))
        hx = (w * c + h * s) / 2
        hy = (w * s + h * c) / 2
    return (at[0] - hx, at[1] - hy, at[0] + hx, at[1] + hy)


def _grow(b, m):
    return (b[0] - m, b[1] - m, b[2] + m, b[3] + m)


def _shape_bbox(node: list, to_board) -> tuple[float, float, float, float] | None:
    """Bounding box (stroke width included) of a gr_/fp_ line, arc, rect, circle or polygon."""
    kind = node[0].split("_", 1)[1]
    width = _f(_kid(_kid(node, "stroke"), "width")) if _kid(node, "stroke") else _f(_kid(node, "width"))
    pts: list[tuple[float, float]] = []
    if kind == "line":
        pts = [_xy(_kid(node, "start")), _xy(_kid(node, "end"))]
    elif kind == "rect":
        (x1, y1), (x2, y2) = _xy(_kid(node, "start")), _xy(_kid(node, "end"))
        pts = [(x1, y1), (x2, y2)]
    elif kind == "arc":
        pts = [_xy(_kid(node, "start")), _xy(_kid(node, "mid")), _xy(_kid(node, "end"))]
    elif kind == "circle":
        cx, cy = _xy(_kid(node, "center"))
        ex, ey = _xy(_kid(node, "end"))
        r = math.hypot(ex - cx, ey - cy)
        pts = [(cx - r, cy - r), (cx + r, cy + r)]
    elif kind == "poly":
        p = _kid(node, "pts")
        pts = [_xy(c) for c in _kids(p, "xy")] if p else []
    else:
        return None
    if not pts:
        return None
    pts = [to_board(*p) for p in pts]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs) - width / 2, min(ys) - width / 2, max(xs) + width / 2, max(ys) + width / 2)


def _shape_geom(node: list, to_board) -> tuple | None:
    """Exact shape of a gr_/fp_ line, arc, rect, circle or polygon in the board frame (see `MaskOpening.geom`)."""
    kind = node[0].split("_", 1)[1]
    width = _f(_kid(_kid(node, "stroke"), "width")) if _kid(node, "stroke") else _f(_kid(node, "width"))
    fill_n = _kid(node, "fill")
    filled = bool(fill_n) and len(fill_n) > 1 and (
        fill_n[1] in ("yes", "solid") or (isinstance(fill_n[1], list) and fill_n[1][-1] in ("solid", "yes")))
    if kind == "line":
        return ("line", to_board(*_xy(_kid(node, "start"))), to_board(*_xy(_kid(node, "end"))), width)
    if kind == "arc":
        return ("arc", to_board(*_xy(_kid(node, "start"))), to_board(*_xy(_kid(node, "mid"))),
                to_board(*_xy(_kid(node, "end"))), width)
    if kind == "circle":
        c = _xy(_kid(node, "center"))
        e = _xy(_kid(node, "end"))
        return ("circle", to_board(*c), math.dist(c, e), width, filled)
    if kind == "rect":
        (x1, y1), (x2, y2) = _xy(_kid(node, "start")), _xy(_kid(node, "end"))
        return ("rect", [to_board(x, y) for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2))], width, filled)
    if kind == "poly":
        p = _kid(node, "pts")
        return ("poly", [to_board(*_xy(c)) for c in _kids(p, "xy")] if p else [], width, filled)
    return None


# ---------------------------------------------------------------- reader
def _read_footprint(node: list, board_mask_clear: float, openings: list[MaskOpening]) -> Footprint:
    lib_id = node[1]
    at_n = _kid(node, "at")
    at = _xy(at_n)
    ang = _f(at_n, 3)
    ref = ""
    for p in _kids(node, "property"):
        if p[1] == "Reference":
            ref = p[2]
    if not ref:
        for t in _kids(node, "fp_text"):
            if t[1] == "reference":
                ref = t[2]
    layer = _kid(node, "layer")[1]
    fp_margin = _f(_kid(node, "solder_mask_margin")) if _kid(node, "solder_mask_margin") else None
    fp = Footprint(ref=ref, lib_id=lib_id, name=lib_id.split(":")[-1], layer=layer, at=at, angle=ang,
                   mask_margin=fp_margin)
    for pn in _kids(node, "pad"):
        pat = _kid(pn, "at")
        lx, ly = _xy(pat)
        pang = _f(pat, 3)
        pos = _to_board(at, ang, lx, ly)
        size = _xy(_kid(pn, "size"))
        shape = pn[4] if len(pn) > 4 else ""
        drill_n = _kid(pn, "drill")
        drill = None
        if drill_n:
            nums = [t for t in drill_n[1:] if isinstance(t, str) and re.fullmatch(r"-?[\d.]+", t)]
            drill = float(nums[0]) if nums else None
        net_n = _kid(pn, "net")
        mm = _kid(pn, "solder_mask_margin")
        pad = Pad(ref=ref, number=pn[1], kind=pn[2], shape=shape, at=pos, angle=pang, size=size,
                  layers=tuple(_kid(pn, "layers")[1:]) if _kid(pn, "layers") else (),
                  net=net_n[1] if net_n else "", drill=drill,
                  mask_margin=float(mm[1]) if mm else None,
                  bbox=_pad_bbox(pos, pang, size, shape),
                  function=(_kid(pn, "pinfunction") or ["", ""])[1],
                  ptype=(_kid(pn, "pintype") or ["", ""])[1],
                  form=pn[3] if len(pn) > 3 and isinstance(pn[3], str) else "")
        fp.pads.append(pad)
        eff = pad.mask_margin if pad.mask_margin is not None else (
            fp_margin if fp_margin is not None else board_mask_clear)
        for ly in pad.mask_open_layers:
            openings.append(MaskOpening(ly, "pad", ref, pad.net or None, _grow(pad.bbox, eff), eff,
                                        geom=("pad", pos, pang, size, shape, eff)))
    # drawn mask shapes inside the footprint
    for sh in node:
        if isinstance(sh, list) and sh and isinstance(sh[0], str) and sh[0].startswith("fp_") and sh[0] != "fp_text":
            lay = _kid(sh, "layer")
            if lay and lay[1] in ("F.Mask", "B.Mask"):
                tb = (lambda x, y: _to_board(at, ang, x, y))
                bb = _shape_bbox(sh, tb)
                if bb:
                    openings.append(MaskOpening(lay[1], "shape", ref, None, bb, 0.0, geom=_shape_geom(sh, tb)))
    return fp


def _read_zone(node: list) -> Zone:
    net_n = _kid(node, "net")
    lay1 = _kid(node, "layer")
    lays = _kid(node, "layers")
    layers = tuple(lays[1:]) if lays else ((lay1[1],) if lay1 else ())
    outline: list[tuple[float, float]] = []
    poly = _kid(node, "polygon")
    if poly:
        outline = [_xy(c) for c in _kids(_kid(poly, "pts"), "xy")]
    filled: dict[str, list[list[tuple[float, float]]]] = {}
    for fpn in _kids(node, "filled_polygon"):
        ly = _kid(fpn, "layer")[1]
        filled.setdefault(ly, []).append([_xy(c) for c in _kids(_kid(fpn, "pts"), "xy")])
    name = _kid(node, "name")
    return Zone(net=net_n[1] if net_n else "", layers=layers, name=name[1] if name else "",
                keepout=_kid(node, "keepout") is not None, outline=outline, filled=filled)


@functools.lru_cache(maxsize=None)
def read_board(pcb: pathlib.Path = PCB) -> Board:
    """Parse the board file. Opened read-only; nothing is written."""
    p = pathlib.Path(pcb)
    tree = parse_sexpr(p.read_text())
    setup = _kid(tree, "setup") or []
    mask_clear = _f(_kid(setup, "pad_to_mask_clearance"))
    tent = {"front": True, "back": True}
    tn = _kid(setup, "tenting")
    if tn:
        for side in ("front", "back"):
            k = _kid(tn, side)
            if k:
                tent[side] = k[1] == "yes"
    stack = []
    st = _kid(setup, "stackup")
    if st:
        for ly in _kids(st, "layer"):
            d: dict[str, Any] = {"name": ly[1]}
            for k in ly[2:]:
                if isinstance(k, list) and len(k) >= 2:
                    d[k[0]] = float(k[1]) if re.fullmatch(r"-?[\d.]+(e-?\d+)?", k[1]) else k[1]
            stack.append(d)
    copper = [l[1] for l in (_kid(tree, "layers") or [])[1:] if isinstance(l, list) and len(l) > 2 and l[2] == "signal"]

    openings: list[MaskOpening] = []
    fps: dict[str, Footprint] = {}
    tracks: list[Track] = []
    vias: list[Via] = []
    zones: list[Zone] = []
    nets: list[str] = []
    edge: list[tuple[float, float, float, float]] = []
    for node in tree:
        if not isinstance(node, list) or not node:
            continue
        k = node[0]
        if k == "footprint":
            fp = _read_footprint(node, mask_clear, openings)
            fps[fp.ref] = fp
        elif k in ("segment", "arc"):
            net = _kid(node, "net")
            tracks.append(Track(
                kind=k, layer=_kid(node, "layer")[1], net=net[1] if net else "",
                width=_f(_kid(node, "width")), start=_xy(_kid(node, "start")), end=_xy(_kid(node, "end")),
                mid=_xy(_kid(node, "mid")) if k == "arc" else None))
        elif k == "via":
            net = _kid(node, "net")
            lays = tuple(_kid(node, "layers")[1:])
            at = _xy(_kid(node, "at"))
            kind = "through" if set(lays) == {"F.Cu", "B.Cu"} else ("micro" if _kid(node, "micro") else "blind")
            v = Via(at=at, size=_f(_kid(node, "size")), drill=_f(_kid(node, "drill")), layers=(lays[0], lays[-1]),
                    net=net[1] if net else "", tented_front=tent["front"], tented_back=tent["back"], kind=kind)
            vias.append(v)
            for side, ly, on in (("front", "F.Mask", "F.Cu" in lays), ("back", "B.Mask", "B.Cu" in lays)):
                if on and not tent[side]:
                    openings.append(MaskOpening(ly, "via", None, v.net or None,
                                                _grow((at[0], at[1], at[0], at[1]), v.size / 2), 0.0,
                                                geom=("via", at, v.size / 2)))
        elif k == "zone":
            zones.append(_read_zone(node))
        elif k == "net" and len(node) > 2:
            nets.append(node[2])
        elif k.startswith("gr_") and k != "gr_text":
            lay = _kid(node, "layer")
            if lay and lay[1] in ("F.Mask", "B.Mask"):
                bb = _shape_bbox(node, lambda x, y: (x, y))
                if bb:
                    openings.append(MaskOpening(lay[1], "shape", None, None, bb, 0.0,
                                                geom=_shape_geom(node, lambda x, y: (x, y))))
            if lay and lay[1] == "Edge.Cuts":
                bb = _shape_bbox(node, lambda x, y: (x, y))
                if bb:
                    edge.append(bb)
    eb = None
    if edge:
        eb = (min(b[0] for b in edge), min(b[1] for b in edge), max(b[2] for b in edge), max(b[3] for b in edge))
    return Board(path=str(p), footprints=fps, tracks=tracks, vias=vias, zones=zones, mask_openings=openings,
                 nets=nets, stackup=stack, copper_layers=copper,
                 thickness=_f(_kid(_kid(tree, "general"), "thickness")), mask_clearance=mask_clear,
                 tenting=tent, edge_bbox=eb)


# ---------------------------------------------------------------- netlist comparison
@dataclass
class PartCheck:
    ref: str
    status: str                    # ok | missing | outdated_footprint | pin_without_pad | net_differs | extra_on_board
    reason: str = ""

    @property
    def no_geometry(self) -> bool:
        return self.status in ("missing", "outdated_footprint", "pin_without_pad", "net_differs")


def compare(board: Board, nl) -> list[PartCheck]:
    """Join the board's footprints with the netlist `nl` (`analysis/_shared/netlist.Netlist`)."""
    out: list[PartCheck] = []
    for ref in sorted(nl.comps):
        comp = nl.comps[ref]
        fp = board.footprints.get(ref)
        if fp is None:
            out.append(PartCheck(ref, "missing", "in the netlist, no footprint of this reference on the board"))
            continue
        want = comp["fp"]
        if want and fp.name != want:
            out.append(PartCheck(ref, "outdated_footprint",
                                 f"board has {fp.name!r}, netlist wants {want!r}"))
            continue
        pins = nl.byref.get(ref, {})
        padnums = {p.number for p in fp.pads}
        absent = sorted(pn for pn in pins if pn not in padnums)
        if absent:
            out.append(PartCheck(ref, "pin_without_pad",
                                 "netlist pins with no pad: " + ", ".join(absent[:8])))
            continue
        bad = []
        for pad in fp.pads:
            want_net = pins.get(pad.number)
            if want_net is None:
                if pad.net and not pad.net.startswith("unconnected"):
                    bad.append(f"{pad.number}: board {pad.net!r}, netlist none")
            elif pad.net != want_net.replace("{slash}", "/"):
                bad.append(f"{pad.number}: board {pad.net!r}, netlist {want_net!r}")
        if bad:
            out.append(PartCheck(ref, "net_differs", "; ".join(bad[:4]) + (" ..." if len(bad) > 4 else "")))
            continue
        out.append(PartCheck(ref, "ok"))
    for ref in sorted(set(board.footprints) - set(nl.comps)):
        out.append(PartCheck(ref, "extra_on_board", "footprint on the board, no netlist part of this reference"))
    return out


def no_geometry(checks: list[PartCheck]) -> dict[str, str]:
    """`{ref: reason}` of the parts that have no valid geometry yet."""
    return {c.ref: f"no geometry yet: {c.reason}" for c in checks if c.no_geometry}


def screened(checks: list[PartCheck]) -> set[str]:
    return {c.ref for c in checks if c.status == "ok"}


def summary(board: Board, checks: list[PartCheck]) -> dict[str, Any]:
    by: dict[str, int] = {}
    for c in checks:
        by[c.status] = by.get(c.status, 0) + 1
    segs = [t for t in board.tracks if t.kind == "segment"]
    return {
        "footprints": len(board.footprints), "pads": len(board.pads),
        "segments": len(segs), "arcs": len(board.tracks) - len(segs),
        "vias": len(board.vias), "zones": len(board.zones),
        "zones_filled": sum(1 for z in board.zones if z.filled),
        "mask_openings": len(board.mask_openings),
        "track_length_mm": round(sum(t.length for t in board.tracks), 1),
        "status": by,
    }


def main() -> int:
    from analysis._shared import netlist as NL
    board = read_board()
    checks = compare(board, NL.read())
    s = summary(board, checks)
    for k, v in s.items():
        print(f"{k}: {v}")
    for c in checks:
        if c.status != "ok":
            print(f"  {c.ref:8s} {c.status:20s} {c.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
