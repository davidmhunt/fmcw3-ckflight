"""LAY-08: the buck switch nodes, their distance to RF and IF copper, and breaks in the ground plane under RF and IF lines.

Inputs
  - the board file through `extract.read_board()`, read-only: tracks, vias, pads and filled zones;
  - the netlist, for the switch pin of each buck (SW is pin 2 of the LMR51420, ti-lmr51420-datasheet p3 Table 6-1;
    U17, U18, U19) and to find the IF nets;
  - `lines.rf_nets()` for the RF nets (the owner of that list; nothing about the line impedance is recomputed here).

Switch node size
  The copper of each SW net: track area (length x width, overlaps not removed), pad area, filled zone area per layer,
  the number of vias, and the reach: the farthest copper vertex from the SW pin of the buck, straight line. The least
  copper a switch node can have is the buck's SW pad plus the inductor's pad on the net; the ratio of the node to that
  is reported. The datasheet states no number (ti-lmr51420-datasheet p21, 9.4.1.1: "the SW pin connected to the
  inductor must be as short as possible, and just wide enough to carry the load current without excessive heating";
  p21 9.4.1 also asks the SW plane area as large as possible for heat), so there is no pass or fail on size, only the
  value, its rank among the three and the page.

Distance to RF and IF copper
  Smallest edge-to-edge gap (mm) from the SW node copper to the copper of each RF net and each IF net: track edges
  (width included), pad outlines, via lands and filled zones, exact to the polygon edges, never to a bounding box.
  Reported twice: on one layer (the field has no plane between), and in plan view over any pair of layers (a plane
  or more lies between layers; the layer pair is named). No datasheet gives a keep-out between a buck and an RF
  or IF line, so the distance is ranked, not judged.

IF nets
  The nets of the mixer's IF pins (U29 pins 3, 4, 15, 16) and of the ADC's analog inputs (U8 AIN pins), and every
  net a series R, C or solder jumper away, never through an IC, GND, a net with an inductor or ferrite on it (a bias
  node) or a net on a power pin. The 0 ohm links and the 49.9 ohm isolation resistors are inside the chain.

Ground under the line
  Each track of each RF and IF net is sampled along its centreline (`STEP_MM`). The reference plane is the plane next to
  the track's layer (In1.Cu under F.Cu, In4.Cu over B.Cu; `lines.PLANES_BELOW`). A sample is
    ok       the centre has GND fill on that plane and so have the two probes at one half-width plus the dielectric
             height to each side (the same test `lines.py` uses for "reference certain");
    partial  centre over GND, a probe not;
    void     the centre has no GND fill on the adjacent plane (a break). The plane below the void is named.
  A run of void samples is one break. A break is "explained" when it lies in the plane void of an SMA launch or an RF
  via (`lines.TRANSITIONS`, `lines.TRANSITION_MM`, the EM runs of LAY-03 treat it) or within a via land plus
  `ANTIPAD_MM` of a through via of the same net (a signal via must pass the plane). Any other break is flagged. Tracks
  on an inner layer have no adjacent-plane rule here and are listed as not screened.
  The break length is as sampled: the step is `STEP_MM`, so the length is good to that.

Run `./run uv run python analysis/layout/models/placement.py` for the summary.
"""
from __future__ import annotations

import functools
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis.layout.models import lines as LN  # noqa: E402

BUCKS = ("U17", "U18", "U19")
SW_PIN = "2"
SW_SRC = "ti-lmr51420-datasheet"
SW_PAGE = 21
SW_SAYS = ("9.4.1.1: the SW pin connected to the inductor must be as short as possible, and just wide enough to carry "
           "the load current without excessive heating; 9.4.1: make the GND, VIN and SW plane area as large as possible "
           "(heat-sinking)")
IF_PINS = (("U29", ("3", "4", "15", "16")),)
ADC_REF, ADC_PREFIX = "U8", "AIN"
SERIES = ("R", "C", "JP")
STEP_MM = 0.05               # sample spacing along a track
MIN_BREAK_MM = 0.1           # a break is a run of at least this length (two samples)
ANTIPAD_MM = 0.6             # a break this close to the land of a same-net through via is the via's own antipad
GAP_FAR_MM = 1e3
LIMIT_NOTE = ("none for size or distance: the datasheet gives a direction, not a number (page 21), and no RF or IF "
              "part's datasheet gives a keep-out from a buck. A break in the reference plane is flagged by the "
              "screen's own rule (a continuous GND plane under the line, as `lines.py` assumes), which is the user's "
              "to relax")


# ---------------------------------------------------------------- net sets
def _is_rail(board: EX.Board, net: str, pads_of: dict[str, list[EX.Pad]]) -> bool:
    ps = pads_of.get(net, [])
    if net == "GND" or not ps:
        return True
    if any(p.ref.startswith(("L", "FB")) for p in ps):
        return True
    return any(p.ptype in ("power_in", "power_out") for p in ps)


def if_nets(board: EX.Board) -> dict[str, dict]:
    """{net: {"why": ...}} of the IF chain: see the module text."""
    pads_of: dict[str, list[EX.Pad]] = {}
    for p in board.pads:
        if p.net:
            pads_of.setdefault(p.net, []).append(p)
    nets: dict[str, dict] = {}
    for ref, nums in IF_PINS:
        for p in board.footprints[ref].pads:
            if p.number in nums and p.net:
                nets[p.net] = {"why": f"{ref} pin {p.number} ({p.function})"}
    for p in board.footprints[ADC_REF].pads:
        if p.function.startswith(ADC_PREFIX) and p.net:
            nets[p.net] = {"why": f"{ADC_REF} pin {p.number} ({p.function})"}
    frontier = list(nets)
    while frontier:
        net = frontier.pop()
        for p in pads_of.get(net, []):
            if not p.ref.startswith(SERIES):
                continue
            fp = board.footprints[p.ref]
            if len({q.number for q in fp.pads}) != 2:
                continue
            for q in fp.pads:
                other = q.net
                if q.number == p.number or not other or other in nets or _is_rail(board, other, pads_of):
                    continue
                nets[other] = {"why": f"one series part ({p.ref}) from {net}"}
                frontier.append(other)
    return nets


# ---------------------------------------------------------------- copper of one net, as edges
def _poly_edges(poly) -> list[tuple]:
    return [(poly[i][0], poly[i][1], poly[(i + 1) % len(poly)][0], poly[(i + 1) % len(poly)][1])
            for i in range(len(poly))]


def _track_pts(t: EX.Track) -> list[tuple[float, float]]:
    if t.kind == "segment":
        return [t.start, t.end]
    mids = LN._centreline(t, 0.2)[0]
    return [t.start] + list(mids) + [t.end]


class Copper:
    """Edges per layer of one net: array rows (x1, y1, x2, y2, half-width) plus the area sums."""

    def __init__(self, board: EX.Board, net: str):
        self.net = net
        edges: dict[str, list] = {}
        self.area = {}              # layer -> {"track": mm2, "pad": mm2, "zone": mm2, "track_mm": mm}
        self.vias = 0
        self.pads: list[tuple[str, str]] = []
        self.points: list[tuple[float, float]] = []

        def a(layer):
            return self.area.setdefault(layer, {"track": 0.0, "pad": 0.0, "zone": 0.0, "track_mm": 0.0})

        copper = board.copper_layers
        for t in board.tracks:
            if t.net != net:
                continue
            pts = _track_pts(t)
            hw = t.width / 2
            for p, q in zip(pts[:-1], pts[1:]):
                edges.setdefault(t.layer, []).append((p[0], p[1], q[0], q[1], hw))
            a(t.layer)["track"] += t.length * t.width
            a(t.layer)["track_mm"] += t.length
            self.points += [t.start, t.end]
        for p in board.pads:
            if p.net != net:
                continue
            self.pads.append((p.ref, p.number))
            layers = [ly for ly in p.layers if ly in copper] or (copper if "*.Cu" in p.layers else [])
            poly = LN._pad_poly(p)
            ar = math.pi * max(p.size) ** 2 / 4 if p.shape == "circle" else p.size[0] * p.size[1]
            for ly in layers:
                edges.setdefault(ly, []).extend((*e, 0.0) for e in _poly_edges(poly))
                a(ly)["pad"] += ar
            self.points.append(p.at)
        for v in board.vias:
            if v.net != net:
                continue
            self.vias += 1
            ring = LN._poly_circle(v.at, v.size / 2, 12)
            i0, i1 = copper.index(v.layers[0]), copper.index(v.layers[1])
            for ly in copper[min(i0, i1):max(i0, i1) + 1]:
                edges.setdefault(ly, []).extend((*e, 0.0) for e in _poly_edges(ring))
            self.points.append(v.at)
        for z in board.zones:
            if z.net != net or z.keepout:
                continue
            for ly, polys in z.filled.items():
                for poly in polys:
                    if len(poly) < 3:
                        continue
                    edges.setdefault(ly, []).extend((*e, 0.0) for e in _poly_edges(poly))
                    self.points += poly[::max(1, len(poly) // 64)]
                a(ly)["zone"] += z.filled_area(ly)
        self.edges = {ly: np.asarray(e, float) for ly, e in edges.items()}

    @property
    def area_mm2(self) -> float:
        return sum(v["track"] + v["pad"] + v["zone"] for v in self.area.values())


# ---------------------------------------------------------------- gap between two sets of edges
def _pt_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = np.where(L2 > 0, ((px - x1) * dx + (py - y1) * dy) / np.where(L2 > 0, L2, 1.0), 0.0)
    t = np.clip(t, 0.0, 1.0)
    return np.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _cross(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def min_gap(A: np.ndarray, B: np.ndarray, chunk: int = 48) -> tuple[float, tuple[float, float] | None]:
    """Smallest edge-to-edge gap between two edge sets (width removed), and the point on A where it occurs."""
    if len(A) == 0 or len(B) == 0:
        return GAP_FAR_MM, None
    best, where = GAP_FAR_MM, None
    bx1, by1, bx2, by2, bh = (B[:, k][None, :] for k in range(5))
    for s in range(0, len(A), chunk):
        a = A[s:s + chunk]
        ax1, ay1, ax2, ay2, ah = (a[:, k][:, None] for k in range(5))
        d = np.minimum.reduce([_pt_seg(ax1, ay1, bx1, by1, bx2, by2), _pt_seg(ax2, ay2, bx1, by1, bx2, by2),
                               _pt_seg(bx1, by1, ax1, ay1, ax2, ay2), _pt_seg(bx2, by2, ax1, ay1, ax2, ay2)])
        c1, c2 = _cross(ax1, ay1, ax2, ay2, bx1, by1), _cross(ax1, ay1, ax2, ay2, bx2, by2)
        c3, c4 = _cross(bx1, by1, bx2, by2, ax1, ay1), _cross(bx1, by1, bx2, by2, ax2, ay2)
        d = np.where((c1 * c2 < 0) & (c3 * c4 < 0), 0.0, d)
        d = np.maximum(d - ah - bh, 0.0)
        i = np.unravel_index(np.argmin(d), d.shape)
        if d[i] < best:
            best = float(d[i])
            r = a[i[0]]
            where = (float((r[0] + r[2]) / 2), float((r[1] + r[3]) / 2))
    return best, where


def gap_between(a: Copper, b: Copper) -> dict:
    """Same-layer gap and plan-view gap (any layer pair) between two nets' copper."""
    same, same_at, same_ly = GAP_FAR_MM, None, None
    plan, plan_at, plan_pair = GAP_FAR_MM, None, None
    for la, ea in a.edges.items():
        for lb, eb in b.edges.items():
            g, at = min_gap(ea, eb)
            if la == lb and g < same:
                same, same_at, same_ly = g, at, la
            if g < plan:
                plan, plan_at, plan_pair = g, at, (la, lb)
    return {"same_layer_mm": same, "same_layer": same_ly, "same_at": same_at,
            "plan_mm": plan, "plan_layers": plan_pair, "plan_at": plan_at}


# ---------------------------------------------------------------- switch nodes
@functools.lru_cache(maxsize=None)
def _targets(which: str) -> dict:
    board = EX.read_board()
    names = list(LN.rf_nets(board)) if which == "RF" else list(if_nets(board))
    return {n: Copper(board, n) for n in names}


def switch_nodes() -> list[dict]:
    board = EX.read_board()
    out = []
    for ref in BUCKS:
        fp = board.footprints.get(ref)
        sw = next((p for p in fp.pads if p.number == SW_PIN), None) if fp else None
        if sw is None:
            out.append({"ref": ref, "verdict": "no_geometry", "reason": "no SW pad on the board"})
            continue
        cu = Copper(board, sw.net)
        near_pads = [p for p in board.pads if p.net == sw.net]
        minimum = sum((math.pi * max(p.size) ** 2 / 4 if p.shape == "circle" else p.size[0] * p.size[1])
                      for p in near_pads if p.ref == ref or p.ref.startswith("L"))
        reach = max(math.dist(sw.at, q) for q in cu.points)
        xs = [q[0] for q in cu.points]; ys = [q[1] for q in cu.points]
        row = {"ref": ref, "net": sw.net, "pad_at": sw.at, "area_mm2": cu.area_mm2, "by_layer": cu.area, "vias": cu.vias,
               "pads": cu.pads, "reach_mm": reach, "bbox": (min(xs), min(ys), max(xs), max(ys)),
               "minimum_area_mm2": minimum, "ratio_to_minimum": cu.area_mm2 / minimum if minimum else None,
               "track_mm": sum(v["track_mm"] for v in cu.area.values()),
               "src": SW_SRC, "page": SW_PAGE, "says": SW_SAYS, "verdict": "no_limit", "gaps": {}}
        for which in ("RF", "IF"):
            per = {}
            for n, tc in _targets(which).items():
                if n == sw.net:
                    continue
                per[n] = gap_between(cu, tc)
            near_same = min(per.items(), key=lambda kv: kv[1]["same_layer_mm"])
            near_plan = min(per.items(), key=lambda kv: kv[1]["plan_mm"])
            row["gaps"][which] = {"per_net": per, "nearest_same_layer": {"net": near_same[0], **near_same[1]},
                                  "nearest_plan": {"net": near_plan[0], **near_plan[1]}}
        out.append(row)
    for k, r in enumerate(sorted((r for r in out if "area_mm2" in r), key=lambda r: -r["area_mm2"])):
        r["rank_by_area"] = k + 1
    return out


# ---------------------------------------------------------------- ground under the line
def _gnd_fills(board: EX.Board) -> dict[str, list]:
    """layer -> [(net, [polygons])] of every filled zone, for the plane test."""
    out: dict[str, list] = {}
    for z in board.zones:
        if z.keepout:
            continue
        for ly, polys in z.filled.items():
            if polys:
                out.setdefault(ly, []).append((z.net, polys))
    return out


_EDGE_CACHE: dict[int, np.ndarray] = {}


def _poly_array(polys) -> np.ndarray:
    """(E, 4) edge array of polygons, cached by the identity of the list."""
    key = id(polys)
    if key not in _EDGE_CACHE:
        rows = []
        for poly in polys:
            P = np.asarray(poly, float)
            Q = np.roll(P, -1, axis=0)
            rows.append(np.column_stack([P, Q]))
        _EDGE_CACHE[key] = np.vstack(rows) if rows else np.zeros((0, 4))
    return _EDGE_CACHE[key]


def _inside_fill(polys, P: np.ndarray) -> np.ndarray:
    """Crossing-number test of points P against the edges of a fill (holes join the outline by slits, so the
    even-odd rule is right). Only the edges that reach the points' bounding band are used."""
    E = _poly_array(polys)
    if len(E) == 0 or len(P) == 0:
        return np.zeros(len(P), bool)
    ylo, yhi, xlo = P[:, 1].min(), P[:, 1].max(), P[:, 0].min()
    keep = (np.maximum(E[:, 1], E[:, 3]) >= ylo) & (np.minimum(E[:, 1], E[:, 3]) <= yhi) & (np.maximum(E[:, 0], E[:, 2]) >= xlo)
    E = E[keep]
    x, y = P[:, 0][:, None], P[:, 1][:, None]
    x1, y1, x2, y2 = (E[:, k][None, :] for k in range(4))
    straddle = (y1 > y) != (y2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
    return ((straddle & (x < xc)).sum(axis=1) % 2) == 1


def _over(fills: dict[str, list], layer: str, P: np.ndarray, only_gnd: bool) -> np.ndarray:
    res = np.zeros(len(P), bool)
    for net, polys in fills.get(layer, []):
        if only_gnd and net != "GND":
            continue
        res |= _inside_fill(polys, P)
    return res


def _track_samples(t: EX.Track):
    L = t.length
    n = max(1, math.ceil(L / STEP_MM))
    pts, tans, ds = LN._centreline(t, L / n)
    return np.asarray(pts, float), np.asarray(tans, float), ds


@functools.lru_cache(maxsize=None)
def ground() -> dict:
    board = EX.read_board()
    fills = _gnd_fills(board)
    rf = LN.rf_nets(board)
    ifn = if_nets(board)
    trans_pads = [p for ref in LN.TRANSITIONS if ref in board.footprints for p in board.footprints[ref].pads
                  if p.number == "1"]
    kinds = [(n, "RF") for n in sorted(rf)] + [(n, "IF") for n in sorted(ifn) if n not in rf]
    rows, breaks, skipped = [], [], []
    for net, kind in kinds:
        length = {"ok": 0.0, "partial": 0.0, "void": 0.0}
        n_break, tracks = 0, 0
        vias = [v for v in board.vias if v.net == net]
        for ti, t in enumerate(board.tracks):
            if t.net != net:
                continue
            if t.layer not in LN.PLANES_BELOW:
                skipped.append({"net": net, "kind": kind, "layer": t.layer, "length_mm": t.length,
                                "why": "inner-layer track: no adjacent-plane rule here"})
                continue
            tracks += 1
            P, T, ds = _track_samples(t)
            planes = LN.PLANES_BELOW[t.layer]
            ref_layer = planes[0]
            h1 = LN.dielectric(t.layer, ref_layer)[0]
            side = t.width / 2 + h1
            Nl = np.column_stack([-T[:, 1], T[:, 0]])
            c = _over(fills, ref_layer, P, True)
            l_ok = _over(fills, ref_layer, P + Nl * side, True) & _over(fills, ref_layer, P - Nl * side, True)
            state = np.where(~c, "void", np.where(l_ok, "ok", "partial"))
            for s in length:
                length[s] += float((state == s).sum()) * ds
            # runs of void
            i = 0
            while i < len(state):
                if state[i] != "void":
                    i += 1
                    continue
                j = i
                while j + 1 < len(state) and state[j + 1] == "void":
                    j += 1
                run = (j - i + 1) * ds
                if run >= MIN_BREAK_MM:
                    mid = P[(i + j) // 2]
                    seg = P[i:j + 1]
                    what = None
                    for p in trans_pads:
                        if p.net == net and any(math.dist(p.at, tuple(q)) <= LN.TRANSITION_MM for q in (P[i], P[j])):
                            what = f"plane void of {p.ref} (SMA launch or RF via); EM run of LAY-03"
                            break
                    if what is None:
                        for v in vias:
                            if min(math.dist(v.at, tuple(q)) for q in seg) <= v.size / 2 + ANTIPAD_MM:
                                what = f"antipad of the same-net through via at ({v.at[0]:.2f}, {v.at[1]:.2f})"
                                break
                    below = None
                    for ly in planes[1:]:
                        if _over(fills, ly, P[(i + j) // 2][None, :], True)[0]:
                            below = f"{ly}:GND"
                            break
                        other = [nn for nn, polys in fills.get(ly, []) if _over({ly: [(nn, polys)]}, ly, P[(i + j) // 2][None, :], False)[0]]
                        if other:
                            below = f"{ly}:{other[0] or 'no net'}"
                            break
                    breaks.append({"net": net, "kind": kind, "layer": t.layer, "reference": ref_layer,
                                   "start": (float(P[i][0]), float(P[i][1])), "end": (float(P[j][0]), float(P[j][1])),
                                   "at": (float(mid[0]), float(mid[1])), "length_mm": run, "explained": what,
                                   "plane_below": below, "width_mm": t.width,
                                   "verdict": "explained" if what else "flag"})
                    n_break += 1
                i = j + 1
        total = sum(length.values())
        rows.append({"net": net, "kind": kind, "tracks": tracks, "length_mm": total, "ok_mm": length["ok"],
                     "partial_mm": length["partial"], "void_mm": length["void"], "breaks": n_break,
                     "target": rf[net]["target"] if net in rf else None})
    flagged = [b for b in breaks if b["verdict"] == "flag"]
    return {"rows": rows, "breaks": breaks, "flagged": flagged, "skipped": skipped, "step_mm": STEP_MM,
            "min_break_mm": MIN_BREAK_MM, "antipad_mm": ANTIPAD_MM,
            "rf_nets": sorted(rf), "if_nets": {n: v["why"] for n, v in sorted(ifn.items())}}


# ---------------------------------------------------------------- the answer
def analyse() -> dict:
    from analysis._shared import netlist as NL
    board = EX.read_board()
    nog = EX.no_geometry(EX.compare(board, NL.read()))
    parts = set(BUCKS) | {"U29", "U8"}
    return {"switch_nodes": switch_nodes(), "ground": ground(), "limit": LIMIT_NOTE,
            "no_geometry": {r: nog[r] for r in sorted(parts) if r in nog},
            "assumptions": [
                "track area is length x width with overlaps and junction copper not removed; pad area is its nominal size; "
                "via lands are counted as vias, not area",
                "distances are copper to copper; the solder mask, the silk and the plane layers between are not part of them",
                "the IF chain is the nets reachable from the mixer's IF pins and the ADC's inputs through series R, C and "
                "jumpers (never an IC); the active IF amplifier's own nets are screened only where a series part leads to them",
                "the plane test is on the plane next to the track's layer; a track on an inner layer is not screened",
                "a void is judged from the board's filled zones as stored in the file; a plane refilled in the GUI can differ",
            ]}


def main() -> int:
    r = analyse()
    print("no geometry:", r["no_geometry"])
    for s in r["switch_nodes"]:
        if "area_mm2" not in s:
            print(s)
            continue
        print(f"{s['ref']} {s['net']}: {s['area_mm2']:.1f} mm2 (rank {s['rank_by_area']}), {s['track_mm']:.1f} mm of track, "
              f"{s['vias']} vias, reach {s['reach_mm']:.1f} mm, minimum {s['minimum_area_mm2']:.2f} mm2 "
              f"(x{s['ratio_to_minimum']:.1f}); layers {({k: {a: round(b, 2) for a, b in v.items()} for k, v in s['by_layer'].items()})}")
        for which, g in s["gaps"].items():
            a, b = g["nearest_same_layer"], g["nearest_plan"]
            print(f"   {which}: same layer {a['same_layer_mm']:.2f} mm to {a['net']} ({a['same_layer']}); "
                  f"plan {b['plan_mm']:.2f} mm to {b['net']} {b['plan_layers']}")
    g = r["ground"]
    print("IF nets:", g["if_nets"])
    for x in g["rows"]:
        print(f"  {x['kind']} {x['net']:28s} {x['length_mm']:7.2f} mm  ok {x['ok_mm']:7.2f}  partial {x['partial_mm']:6.2f}  "
              f"void {x['void_mm']:6.2f}  breaks {x['breaks']}")
    for b in g["breaks"]:
        print(f"  break {b['verdict']:9s} {b['net']} {b['layer']} {b['length_mm']:.2f} mm at {b['at'][0]:.2f},{b['at'][1]:.2f} "
              f"below {b['plane_below']} {b['explained'] or ''}")
    for s in g["skipped"]:
        print("  not screened:", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
