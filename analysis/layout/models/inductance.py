"""LAY-04: inductance of the 12 V copper from the bucks (U17, U18, U19) to the LDO U21.

Inputs
  - the board file through `extract.read_board()`, read-only: every track, via, pad and filled zone on
    `/power/12V`;
  - the stackup JLC06161H-3313 (`analysis/_shared/stackup.yaml`, through `lines.dielectric`) and the board
    file's own stackup, both given;
  - the pins that carry the 12 V: VIN is pin 3 of the LMR51420 (ti-lmr51420-datasheet p3, Table 6-1; U17 to U19),
    and the board's own U21 footprint (see "U21" below).

Method (a geometry estimate, no field solver)
  The loop of a 12 V pulse is the copper and its return in the nearest ground plane (F.Cu over In1, B.Cu
  over In4, 0.0994 mm of prepreg on JLC06161H-3313). The net's copper becomes a network of inductances, and
  the effective inductance between two pins is solved like the resistance of the same network:
    - a track is a strip over the plane: L = l Z0air(w, h) / c, with Z0air the Hammerstad-Jensen microstrip
      impedance at permittivity 1 (the line model of `lines.py`; fringing included);
    - a filled zone is a raster of square cells; the link between two cells is one square of sheet:
      L = mu0 h (0.125 nH on the JLC stack), the inductance of a plane pair per square, edge fringing not added;
    - a via is a partial self-inductance, L = 0.2 l (ln(4 l / d) + 1) nH (l board thickness, d drill, mm;
      Johnson and Graham), with no credit for the return plane's help (an upper reading for each via);
    - pads, track ends and via lands that touch are one node; mutual inductance between parallel branches is
      not modelled (it raises a parallel pair above the value given, by tens of percent for close strips).
  Where the plane under a cell is not GND, the value is too low: `analyse()["coverage"]` gives the share of the
  copper with no GND fill on the reference layer.
  A mesh check (cells 0.2 mm against 0.4 mm) and the board file's own stackup (run on the 0.4 mm mesh and
  compared with the 0.4 mm JLC run, to save time) are given beside the answer.

U21
  The netlist wants U21 (TPS7A4901, HVSSOP-8, VIN pins 5 and 8, ti-tps7a49-datasheet) but the board carries the
  footprint SOT-23-5 of the earlier LP2985A: its pads 1 and 3 are on /power/12V. The path is therefore
  measured to those pads and is "no geometry yet" for U21 (`extract.no_geometry`): redo it after the layout pass.

Run `./run uv run python analysis/layout/models/inductance.py` for the summary.
"""
from __future__ import annotations

import functools
import heapq
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis.layout.models import lines as LN  # noqa: E402

NET = "/power/12V"
C0 = LN.C0
MU0 = LN.MU0
CELL = 0.2                   # mm, raster cell of the zone fill
CELL_COARSE = 0.4            # mm, mesh check
JOIN = 0.03                  # mm, two track ends this close are one node
PAD_GROW = 0.02              # mm
TOL = 1e-10                  # conjugate-gradient residual, relative
MESH_TOL = 0.05              # a mesh pair settles when the two answers differ by less than this fraction

# (name, ref, pad numbers): the nodes of the 12 V ladder, input to LDO. The pin each stands for is in `why`.
TERMINALS = (
    ("IN", "FB11", ("2",), "12 V entry: ferrite FB11 pad 2 (the net's input side, with C70 and C71)"),
    ("U17", "U17", ("3",), "VIN of U17 LMR51420 (ti-lmr51420-datasheet p3, Table 6-1)"),
    ("U18", "U18", ("3",), "VIN of U18 LMR51420 (ti-lmr51420-datasheet p3, Table 6-1)"),
    ("U19", "U19", ("3",), "VIN of U19 LMR51420 (ti-lmr51420-datasheet p3, Table 6-1)"),
    ("U21", "U21", ("1", "3"), "the two /power/12V pads of the SOT-23-5 footprint on the board; the netlist's "
                                "HVSSOP-8 (VIN pins 5, 8) has no geometry yet"),
)
SECTIONS = (("IN", "U17"), ("U17", "U18"), ("U18", "U19"), ("U19", "U21"))
TO_U21 = (("U17", "U21"), ("U18", "U21"), ("U19", "U21"), ("IN", "U21"))
LIMIT_NOTE = ("no limit: spec/limits.yaml has none for the 12 V trace. The inductance feeds the 12 V ladder "
              "resonance of the tune-line spur (spec/findings.yaml, brd-06 / SNS-02), whose own criterion decides")


# ---------------------------------------------------------------- stackup
def jlc_h(layer: str) -> float:
    """Height (mm) of the outer copper layer above its adjacent plane on JLC06161H-3313."""
    return LN.dielectric(layer, "In1.Cu" if layer == "F.Cu" else "In4.Cu")[0]


def board_h(board: EX.Board) -> dict[str, float]:
    """Same heights from the board file's own stackup (first and last dielectric)."""
    diel = [l["thickness"] for l in board.stackup if l.get("type") in ("core", "prepreg")]
    return {"F.Cu": diel[0], "B.Cu": diel[-1]}


def strip_l_per_mm(w: float, h: float) -> float:
    """nH per mm of a strip w mm wide at h mm over its plane: Z0 at permittivity 1 over c (fringing included)."""
    z = LN.microstrip(w, h, 1.0001, 0.0, freq=1e6).z0
    return z / C0 * 1e6          # H/m -> nH/mm: x 1e9 x 1e-3


def sheet_l(h: float) -> float:
    """nH per square of a plane pair, mu0 h."""
    return MU0 * h * 1e-3 * 1e9


def via_l(length: float, drill: float) -> float:
    """nH, partial self-inductance of a via of `length` and `drill` diameter (mm), Johnson and Graham."""
    return 0.2 * length * (math.log(4.0 * length / drill) + 1.0)


# ---------------------------------------------------------------- inductive network
def solve_pair(n: int, ei: np.ndarray, ej: np.ndarray, el: np.ndarray, a: int, b: int) -> float:
    """Effective inductance (nH) between nodes a and b of a network of inductors `el` (nH) on edges ei-ej:
    the resistance analogy, conjugate gradient with a Jacobi preconditioner on the nodal matrix."""
    if a == b:
        return 0.0
    y = 1.0 / np.asarray(el, float)
    deg = np.bincount(ei, y, n) + np.bincount(ej, y, n)
    deg[deg == 0] = 1.0

    def mul(x):
        f = y * (x[ei] - x[ej])
        return np.bincount(ei, f, n) - np.bincount(ej, f, n)

    rhs = np.zeros(n)
    rhs[a], rhs[b] = 1.0, -1.0
    x = np.zeros(n)
    r = rhs.copy()
    z = r / deg
    p = z.copy()
    rz = r @ z
    nb = math.sqrt(rhs @ rhs)
    for _ in range(40000):
        Ap = mul(p)
        al = rz / (p @ Ap)
        x += al * p
        r -= al * Ap
        if math.sqrt(r @ r) < TOL * nb:
            break
        z = r / deg
        rz2 = r @ z
        p = z + (rz2 / rz) * p
        rz = rz2
    return float(x[a] - x[b])


def shortest_mm(n: int, ei, ej, elen, a: int, b: int) -> float:
    """Shortest geometric path (mm) between two nodes (Dijkstra over the same edges)."""
    adj: dict[int, list] = {}
    for i, j, d in zip(ei.tolist(), ej.tolist(), elen.tolist()):
        adj.setdefault(i, []).append((j, d))
        adj.setdefault(j, []).append((i, d))
    dist = {a: 0.0}
    q = [(0.0, a)]
    while q:
        d, u = heapq.heappop(q)
        if u == b:
            return d
        if d > dist.get(u, 1e300):
            continue
        for v, w in adj.get(u, ()):
            nd = d + w
            if nd < dist.get(v, 1e300):
                dist[v] = nd
                heapq.heappush(q, (nd, v))
    return math.inf


# ---------------------------------------------------------------- raster of a fill
def inside(polys: list[list[tuple[float, float]]], X: np.ndarray, Y: np.ndarray) -> np.ndarray:
    """True where (X, Y) lies in any polygon (crossing number, per polygon)."""
    out = np.zeros(X.shape, bool)
    for poly in polys:
        px = np.array([p[0] for p in poly])
        py = np.array([p[1] for p in poly])
        sel = (X >= px.min()) & (X <= px.max()) & (Y >= py.min()) & (Y <= py.max())
        if not sel.any():
            continue
        x, y = X[sel], Y[sel]
        c = np.zeros(x.shape, bool)
        x2, y2 = np.roll(px, -1), np.roll(py, -1)
        for x1, y1, xb, yb in zip(px, py, x2, y2):
            if y1 == yb:
                continue
            m = (y1 > y) != (yb > y)
            xc = x1 + (y - y1) * (xb - x1) / (yb - y1)
            c ^= m & (x < xc)
        out[sel] |= c
    return out


def raster(polys, cell: float):
    """(x0, y0, mask): the cells of side `cell` whose centre lies in the fill. Row index is y, column x."""
    xs = [p[0] for q in polys for p in q]
    ys = [p[1] for q in polys for p in q]
    x0, y0 = min(xs), min(ys)
    nx = int(math.ceil((max(xs) - x0) / cell)) + 1
    ny = int(math.ceil((max(ys) - y0) / cell)) + 1
    X, Y = np.meshgrid(x0 + (np.arange(nx) + 0.5) * cell, y0 + (np.arange(ny) + 0.5) * cell)
    return x0, y0, inside(polys, X, Y)


def grid_links(mask: np.ndarray, ids: np.ndarray):
    """(id, id) of every pair of 4-neighbour cells that are both in the fill: one square of sheet each."""
    for di, dj in ((0, 1), (1, 0)):
        a = mask[:mask.shape[0] - di, :mask.shape[1] - dj] & mask[di:, dj:]
        for i, j in zip(*np.nonzero(a)):
            yield ids[i, j], ids[i + di, j + dj]


# ---------------------------------------------------------------- the network of the 12 V net
class Net:
    """Nodes and inductive edges of `/power/12V`. `term[name]` is the node set of a terminal."""

    def __init__(self, board: EX.Board, cell: float, heights: dict[str, float], net: str = NET):
        self.board, self.cell, self.h, self.netname = board, cell, heights, net
        self.parent: list[int] = []
        self.edges: list[tuple[int, int, float, float]] = []      # (node, node, nH, mm)
        self.kinds = {"strip": 0.0, "sheet": 0.0, "via": 0.0}     # sum of edge values by kind, for the report
        self.cells: dict[str, tuple] = {}
        self.stats = {"tracks": 0, "vias": 0, "cells": {}, "cell_area_mm2": {}}
        self._build()

    # union-find
    def new(self) -> int:
        self.parent.append(len(self.parent))
        return len(self.parent) - 1

    def find(self, a: int) -> int:
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra

    def _cell_at(self, layer: str, x: float, y: float, reach: float = 0.0):
        """Node of the fill cell holding (x, y), or the nearest fill cell within `reach` mm; None if none."""
        if layer not in self.cells:
            return None
        x0, y0, mask, ids = self.cells[layer]
        c = self.cell
        i, j = int((y - y0) // c), int((x - x0) // c)
        r = int(math.ceil(reach / c))
        best, bd = None, 1e9
        for di in range(-r, r + 1):
            for dj in range(-r, r + 1):
                ii, jj = i + di, j + dj
                if 0 <= ii < mask.shape[0] and 0 <= jj < mask.shape[1] and mask[ii, jj]:
                    d = math.hypot(x0 + (jj + .5) * c - x, y0 + (ii + .5) * c - y)
                    if d < bd:
                        best, bd = ids[ii, jj], d
        return best if bd <= reach + c * 0.75 else None

    def _build(self) -> None:
        b, N = self.board, self.netname
        # fills on the net
        by_layer: dict[str, list] = {}
        for z in b.zones:
            if z.net != N or z.keepout:
                continue
            for layer, polys in z.filled.items():
                if polys and layer in self.h:
                    by_layer.setdefault(layer, []).extend(polys)
        for layer, polys in by_layer.items():
            x0, y0, mask = raster(polys, self.cell)
            ids = np.full(mask.shape, -1, int)
            for i, j in zip(*np.nonzero(mask)):
                ids[i, j] = self.new()
            lsq = sheet_l(self.h[layer])
            for a, b2 in grid_links(mask, ids):
                self.edges.append((a, b2, lsq, self.cell))
            self.kinds["sheet"] += lsq * int(mask.sum())
            self.cells[layer] = (x0, y0, mask, ids)
            self.stats["cells"][layer] = int(mask.sum())
            self.stats["cell_area_mm2"][layer] = float(mask.sum()) * self.cell ** 2
        # items: (layer, x, y, node, tag)
        pts: list[tuple[str, float, float, int]] = []
        pads = [p for p in b.pads if p.net == N]
        padnode: dict[tuple[str, str, float, float], int] = {}
        for p in pads:
            layer = p.layers[0]
            n = self.new()
            padnode[(p.ref, p.number, p.at[0], p.at[1])] = n
            pts.append((layer, p.at[0], p.at[1], n))
            if layer in self.cells:                                          # pad copper joins every cell it covers
                x0, y0, mask, ids = self.cells[layer]
                bx = p.bbox
                i0, i1 = int((bx[1] - y0) // self.cell), int((bx[3] - y0) // self.cell)
                j0, j1 = int((bx[0] - x0) // self.cell), int((bx[2] - x0) // self.cell)
                for i in range(max(i0, 0), min(i1, mask.shape[0] - 1) + 1):
                    for j in range(max(j0, 0), min(j1, mask.shape[1] - 1) + 1):
                        if mask[i, j]:
                            self.union(n, ids[i, j])
        vianode: dict[tuple[int, str], int] = {}
        for k, v in enumerate(b.vias):
            if v.net != N:
                continue
            self.stats["vias"] += 1
            nf, nb = self.new(), self.new()
            vianode[(k, "F.Cu")], vianode[(k, "B.Cu")] = nf, nb
            lv = via_l(b.thickness, v.drill)
            self.edges.append((nf, nb, lv, b.thickness))
            self.kinds["via"] += lv
            for layer, n in (("F.Cu", nf), ("B.Cu", nb)):
                pts.append((layer, v.at[0], v.at[1], n))
        # via lands in a pad's copper
        for k, v in enumerate(b.vias):
            if v.net != N:
                continue
            for p in pads:
                bx = p.bbox
                lay = p.layers[0]
                if (lay in ("F.Cu", "B.Cu") and bx[0] - PAD_GROW <= v.at[0] <= bx[2] + PAD_GROW
                        and bx[1] - PAD_GROW <= v.at[1] <= bx[3] + PAD_GROW):
                    self.union(vianode[(k, lay)], padnode[(p.ref, p.number, p.at[0], p.at[1])])
        # tracks
        for t in b.tracks:
            if t.net != N or t.layer not in self.h:
                continue
            self.stats["tracks"] += 1
            ns, ne = self.new(), self.new()
            lpm = strip_l_per_mm(t.width, self.h[t.layer])
            self.edges.append((ns, ne, lpm * t.length, t.length))
            self.kinds["strip"] += lpm * t.length
            for pt, n in ((t.start, ns), (t.end, ne)):
                pts.append((t.layer, pt[0], pt[1], n))
                for p in pads:
                    bx = p.bbox
                    if p.layers[0] == t.layer and (bx[0] - PAD_GROW <= pt[0] <= bx[2] + PAD_GROW
                                                   and bx[1] - PAD_GROW <= pt[1] <= bx[3] + PAD_GROW):
                        self.union(n, padnode[(p.ref, p.number, p.at[0], p.at[1])])
                for k, v in enumerate(b.vias):
                    if v.net == N and math.dist(pt, v.at) <= v.size / 2 + PAD_GROW:
                        self.union(n, vianode[(k, t.layer)])
        # touching points on one layer, and points in a fill
        for i in range(len(pts)):
            la, xa, ya, na = pts[i]
            for j in range(i + 1, len(pts)):
                lb, xb, yb, nb = pts[j]
                if la == lb and abs(xa - xb) < JOIN and abs(ya - yb) < JOIN:
                    self.union(na, nb)
        for layer, x, y, n in pts:
            c = self._cell_at(layer, x, y, 0.3)
            if c is not None:
                self.union(n, c)
        self.padnode = padnode

    # --- finished network
    def compile(self):
        roots: dict[int, int] = {}
        def rid(a):
            r = self.find(a)
            return roots.setdefault(r, len(roots))
        ei, ej, el, ed = [], [], [], []
        for a, b2, l, d in self.edges:
            i, j = rid(a), rid(b2)
            if i != j:
                ei.append(i); ej.append(j); el.append(l); ed.append(d)
        self.n = len(roots) + 1
        self.rid = rid
        return np.array(ei), np.array(ej), np.array(el), np.array(ed)

    def terminal(self, ref: str, nums: tuple[str, ...]) -> list[int]:
        out = [self.rid(n) for (r, num, *_), n in self.padnode.items() if r == ref and num in nums]
        if not out:
            raise KeyError(f"no pad of {ref} {nums} on {self.netname}")
        return out


def _pair(net: Net, comp, a: str, b: str) -> dict:
    ei, ej, el, ed = comp
    ta, tb = dict_term(net, a), dict_term(net, b)
    # several pads of one terminal are tied with a stiff edge in a copy of the network
    ei2, ej2, el2 = list(ei), list(ej), list(el)
    for ts in (ta, tb):
        for k in ts[1:]:
            ei2.append(ts[0]); ej2.append(k); el2.append(1e-4)
    L = solve_pair(net.n, np.array(ei2), np.array(ej2), np.array(el2), ta[0], tb[0])
    d = shortest_mm(net.n, ei, ej, ed, ta[0], tb[0])
    return {"from": a, "to": b, "l_nh": L, "path_mm": d, "nh_per_mm": (L / d) if d and math.isfinite(d) else None}


_TERM_CACHE: dict = {}


def dict_term(net: Net, name: str) -> list[int]:
    for n, ref, nums, _ in TERMINALS:
        if n == name:
            return net.terminal(ref, nums)
    raise KeyError(name)


# ---------------------------------------------------------------- coverage of the return plane
def coverage(board: EX.Board, net: Net, step: float = 0.5) -> dict:
    """Share of the net's fill, per layer, over GND fill on the reference layer (F.Cu over In1, B.Cu over In4)."""
    res = {}
    for layer, ref in (("B.Cu", "In4.Cu"), ("F.Cu", "In1.Cu")):
        if layer not in net.cells:
            continue
        x0, y0, mask, _ = net.cells[layer]
        ii, jj = np.nonzero(mask)
        sx = max(1, int(round(step / net.cell)))
        keep = (ii % sx == 0) & (jj % sx == 0)
        X = x0 + (jj[keep] + 0.5) * net.cell
        Y = y0 + (ii[keep] + 0.5) * net.cell
        polys = []
        for z in board.zones:
            if z.net == "GND" and not z.keepout:
                for poly in z.filled.get(ref, []):
                    px = [p[0] for p in poly]; py = [p[1] for p in poly]
                    if max(px) >= X.min() and min(px) <= X.max() and max(py) >= Y.min() and min(py) <= Y.max():
                        polys.append(poly)
        over = inside(polys, X, Y) if len(polys) else np.zeros(X.shape, bool)
        res[layer] = {"reference": ref, "samples": int(len(X)), "over_gnd_fraction": float(over.mean()) if len(X) else None,
                      "area_without_gnd_mm2": float((~over).sum()) * step * step}
    return res


# ---------------------------------------------------------------- the answer
@functools.lru_cache(maxsize=None)
def solve_variant(cell: float, stack: str) -> dict:
    board = EX.read_board()
    heights = {k: jlc_h(k) for k in ("F.Cu", "B.Cu")} if stack == "jlc" else board_h(board)
    net = Net(board, cell, heights)
    comp = net.compile()
    pairs = {(a, b): _pair(net, comp, a, b) for a, b in dict.fromkeys(SECTIONS + TO_U21)}
    return {"cell_mm": cell, "stack": stack, "h_mm": heights, "nodes": net.n, "edges": len(comp[0]),
            "pairs": {f"{a}-{b}": v for (a, b), v in pairs.items()}, "stats": net.stats,
            "sum_by_kind_nh": net.kinds, "coverage": coverage(board, net) if (cell == CELL and stack == "jlc") else None}


def analyse() -> dict:
    nom = solve_variant(CELL, "jlc")
    coarse = solve_variant(CELL_COARSE, "jlc")
    brd = solve_variant(CELL_COARSE, "board")
    board = EX.read_board()
    from analysis._shared import netlist as NL
    nog = EX.no_geometry(EX.compare(board, NL.read()))
    rows = []
    for a, b in dict.fromkeys(SECTIONS + TO_U21):
        k = f"{a}-{b}"
        n, c, bf = nom["pairs"][k], coarse["pairs"][k], brd["pairs"][k]
        mesh = abs(c["l_nh"] - n["l_nh"]) / n["l_nh"]
        rows.append({"id": k, "from": a, "to": b, "kind": "section" if (a, b) in SECTIONS else "to_u21",
                     "l_nh": n["l_nh"], "path_mm": n["path_mm"], "nh_per_mm": n["nh_per_mm"],
                     "l_coarse_nh": c["l_nh"], "mesh_change": mesh, "mesh_settled": mesh < MESH_TOL,
                     "l_board_stack_nh": bf["l_nh"], "board_stack_change": bf["l_nh"] / c["l_nh"] - 1.0,
                     "low_nh": min(n["l_nh"], c["l_nh"]), "high_nh": max(n["l_nh"], c["l_nh"], n["l_nh"] * bf["l_nh"] / c["l_nh"]),
                     "no_geometry": {r: nog[r] for r in ("U21",) if r in nog and b == "U21"}})
    return {"net": NET, "terminals": [{"name": n, "ref": r, "pads": list(p), "why": w} for n, r, p, w in TERMINALS],
            "rows": rows, "variants": {"nominal": nom, "coarse": coarse, "board_stackup": brd},
            "coverage": nom["coverage"], "no_geometry": {r: nog[r] for r in ("U21",) if r in nog},
            "limit": LIMIT_NOTE, "assumptions": [
                "copper over its adjacent plane only (F.Cu over In1, B.Cu over In4); the plane is taken as the return "
                "wherever it exists, and a cell without GND under it reads low (see coverage)",
                "no mutual inductance between parallel branches, so a parallel pair of strips reads low by tens of percent",
                "vias at their partial self-inductance with no help from the plane (an upper reading per via)",
                "edge fringing of the zone is not added (the fill's edge fields); the strips include theirs",
                "the pin of the LDO is the board's SOT-23-5 footprint, not the netlist's HVSSOP-8: no geometry yet for U21",
                "effective inductance of each pair with every other terminal left open (a ladder section is not additive)",
            ]}


def main() -> int:
    r = analyse()
    print(f"net {r['net']}: no geometry {r['no_geometry']}")
    for v in r["variants"].values():
        print(f"  variant cell {v['cell_mm']} mm stack {v['stack']} h {v['h_mm']}: {v['nodes']} nodes, {v['edges']} edges, "
              f"sums by kind {({k: round(x, 1) for k, x in v['sum_by_kind_nh'].items()})}, stats {v['stats']['cells']}")
    print(f"{'pair':10s} {'L nH':>7s} {'coarse':>7s} {'board':>7s} {'path mm':>8s} {'nH/mm':>6s}")
    for x in r["rows"]:
        print(f"{x['id']:10s} {x['l_nh']:7.2f} {x['l_coarse_nh']:7.2f} {x['l_board_stack_nh']:7.2f} "
              f"{x['path_mm']:8.2f} {x['nh_per_mm']:6.3f}  mesh {x['mesh_change']*100:4.1f} %")
    print("coverage:", r["coverage"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
