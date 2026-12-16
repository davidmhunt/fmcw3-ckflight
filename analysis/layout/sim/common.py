"""LAY-03: shared pieces of the openEMS runs of `sma_launch.py` and `rf_via.py`.

Two halves, so each runs where it can:

  - geometry (`./run uv run python analysis/layout/sim/<script>.py --plan`, the tools image): reads the board
    file through `models/extract.py` (read-only), rasterises the copper of every layer around the structure on a
    `RASTER` mm grid, and writes the full parameter set of every run (geometry, stackup, ports, mesh,
    boundaries, excitation, frequencies) as a job file under the gitignored `build/em_jobs/`;
  - run (`./run --sim python3 analysis/layout/sim/<script>.py --run`, the `fmcw3-sim` image, which has openEMS
    but no yaml): builds the openEMS model from the job's parameters alone, runs it, and stores the result
    through `analysis/_shared/sim/rf/em.py` under `sim/em/<name>.json` (committed), keyed by a hash of the
    parameters and the stackup file.

The domain build recomputes the parameters and reads the stored result for exactly those parameters
(`em.read_cached`); a changed board, stackup, mesh or port is a miss and is reported as "EM run not cached",
never as a stale result.

Model, every run (stated again in each result's `model` list):
  - copper is a zero-thickness perfect conductor at each copper layer (the outer layers at the dielectric
    surface, the inner ones at mid-thickness); the dielectric between two sheets takes the permittivity of the
    laminate between them; dielectrics are lossless (the line loss is LAY-02's); no solder mask;
  - every copper layer inside the window is the board's own copper, rasterised at `RASTER` mm: GND zones, GND
    pads, GND tracks and GND vias, and zones of other nets (modelled as unconnected metal: they are tied to GND
    only through decoupling capacitors elsewhere). Pads and tracks of other nets are not modelled;
  - the signal path is idealised: its pad or via as drawn, and each track as a straight line of its own
    width leaving the pad or via in the direction the board's first segment leaves it, carried on to the port.
    Same-layer ground closer to that line than the gap measured beside the board's own track is cleared;
  - outside the window every layer continues as it is at the window's edge, out through the absorbing boundary;
  - ports: openEMS microstrip ports on the idealised lines, outside the window; S-parameters are given twice,
    against 50 ohm and against each port line's own impedance (which openEMS measures from the fields).
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time
from typing import Any

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared.sim.rf import em as EM  # noqa: E402
from analysis.layout.models import extract as EX  # noqa: E402

DOM = ROOT / "analysis" / "layout"
RESULTS = DOM / "sim" / "em"              # committed results (em-cache-1 records)
JOBS = DOM / "build" / "em_jobs"           # gitignored: the parameter sets the sim image reads
WORK = DOM / "build" / "em_work"           # gitignored: openEMS probe files while a run is going

RASTER = 0.05                 # mm, copper raster step (the fine mesh's cell inside the window)
FREQ = {"start_hz": 2.5e9, "stop_hz": 8.5e9, "points": 61}
F_SPOT = 5.8e9                # Hz, band centre
BAND = (5.725e9, 5.875e9)     # Hz, the 5.8 GHz ISM band the radar sweeps
# Gaussian pulse, 2.5 to 8.5 GHz at -20 dB. Its DC content is about 67 dB down: a wider pulse (fc 4.5 GHz, DC
# 30 dB down) left a static charge on the signal conductor (it touches ground nowhere) that held the field
# energy above the stop criterion for good.
EXCITE = {"f0_hz": 5.5e9, "fc_hz": 3.0e9}
END_CRITERIA = 1e-5           # stop when the field energy has fallen 50 dB
MAX_TIMESTEPS = 1_000_000
BOUNDARY = ["PML_8"] * 6      # absorbing on all six faces; lines and planes run out through it
# Ports. The measurement plane sits 3.2 mm from the excitation and 3.5 mm from the window edge: more than
# twice the 1.36 mm between the SMA pad and its plane, so neither the source's near field nor the structure's
# reaches the probes (with 1.2 mm a plain 1.52 mm line read 80 ohm against the formula's 67 and showed gain).
PORT_LEN = 5.0                # mm, length of each microstrip port
PORT_GAP = 2.0                # mm between the window edge and the port's inner end
FEED_SHIFT = 0.3              # mm, excitation plane from the port's outer end
MEAS_SHIFT = 3.5              # mm, measurement plane from the port's outer end
Z0 = 50.0
RUNNER = "lay03-runner-3"    # part of every parameter set: a change to how a run is made or read is a miss

COPPER = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]
JLC_NAME = {"F.Cu": "L1", "In1.Cu": "L2", "In2.Cu": "L3", "In3.Cu": "L4", "In4.Cu": "L5", "B.Cu": "L6"}

# The two meshes every structure is run with. `detail` is the cell inside the window; `axis_cap` the largest
# cell along the port lines (their PML is 8 of these); `cap` the largest cell elsewhere (em.mesh_pair: 20 and
# 10 cells per wavelength at 10 GHz in the densest laminate). The geometry is the same in both.
MESH_SPEC = {
    "finer": {"detail_mm": 0.035, "prepreg_cells": 6, "core_cells": 8, "axis_cap_mm": 0.15},
    "fine": {"detail_mm": 0.05, "prepreg_cells": 4, "core_cells": 6, "axis_cap_mm": 0.2},
    "coarse": {"detail_mm": 0.075, "prepreg_cells": 3, "core_cells": 4, "axis_cap_mm": 0.3},
}
CELLS_PER_WAVELENGTH = {"finer": 27}     # the others from em.mesh_pair (fine 20, coarse 10)
# Each kind is run on a pair of these: the answer, and one coarser mesh that shows it has settled. The RF via
# did not settle on fine/coarse (its port lines' impedance moved 4 to 5 % between them), so its pair is one
# step finer.
LEVELS_DEFAULT = ("fine", "coarse")
# The coarse mesh has settled the answer when it agrees with the fine one within these (at 5.8 GHz and over
# the band): |S11| as a linear magnitude (0.02 is -34 dB: a -20 dB answer moves by less than 2 dB) and |S21|.
SETTLE_TOL = {"s11_lin": 0.02, "s21_db": 0.1}


# ============================================================================ stackup
def stack(stackup: dict | None = None) -> dict:
    """Sheet height of every copper layer and the dielectric slabs between them (mm, L1's top at 0, down < 0)."""
    lays = EM.layer_z(stackup or EM.load_stackup())
    by = {l["name"]: l for l in lays}
    sheets = {}
    for b, j in JLC_NAME.items():
        l = by[j]
        sheets[b] = l["z_bot_mm"] if b == "F.Cu" else (l["z_top_mm"] if b == "B.Cu" else
                                                        0.5 * (l["z_top_mm"] + l["z_bot_mm"]))
    slabs = []
    for a, b in zip(COPPER, COPPER[1:]):
        ja, jb = JLC_NAME[a], JLC_NAME[b]
        names = [l["name"] for l in lays]
        between = lays[names.index(ja) + 1:names.index(jb)]
        diel = [l for l in between if l["kind"] == "dielectric"]
        slabs.append({"top": a, "bottom": b, "z_top": _r(sheets[a]), "z_bot": _r(sheets[b]),
                      "er": float(diel[0]["er"]), "material": diel[0]["material"],
                      "kind": "prepreg" if diel[0]["thickness_mm"] < 0.2 else "core"})
    er_max = max(s["er"] for s in slabs)
    return {"sheets": {k: _r(v) for k, v in sheets.items()}, "slabs": slabs, "er_max": er_max,
            "stackup_id": (stackup or EM.load_stackup())["stackup_id"]}


def mesh_settings(st: dict, which: str) -> dict:
    lam = 299792458.0 / FREQ["stop_hz"] / math.sqrt(st["er_max"]) * 1e3
    pair = EM.mesh_pair(lam)
    if which in CELLS_PER_WAVELENGTH:
        pair[which] = {"cells_per_wavelength": CELLS_PER_WAVELENGTH[which],
                       "max_cell_mm": lam / CELLS_PER_WAVELENGTH[which]}
    m = dict(MESH_SPEC[which])
    m["cap_mm"] = _r(pair[which]["max_cell_mm"])
    m["cells_per_wavelength"] = pair[which]["cells_per_wavelength"]
    m["lambda_min_mm"] = _r(lam)
    m["side_margin_mm"] = _r(8 * m["cap_mm"] + 2.0)
    m["axis_margin_mm"] = _r(PORT_GAP + PORT_LEN + 8 * m["axis_cap_mm"] + 1.0)
    m["air_mm"] = _r(8 * m["cap_mm"] + 2.5)
    m["port_feed_shift_mm"] = FEED_SHIFT
    m["port_meas_shift_mm"] = MEAS_SHIFT
    m["name"] = which
    return m


def _r(x: float, n: int = 4) -> float:
    return float(round(float(x), n))


# ============================================================================ local frame
class Frame:
    """Local frame (u, v) at board point `c`: u along the board axis `axis` ("+x", "-x", "+y", "-y"), v
    the board axis 90 degrees from it. Board y grows downward; only right angles are allowed."""

    AX = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}

    def __init__(self, c: tuple[float, float], axis: str):
        self.c = (float(c[0]), float(c[1]))
        self.eu = self.AX[axis]
        self.ev = (-self.eu[1], self.eu[0])
        self.axis = axis

    def local(self, p) -> tuple[float, float]:
        dx, dy = p[0] - self.c[0], p[1] - self.c[1]
        return dx * self.eu[0] + dy * self.eu[1], dx * self.ev[0] + dy * self.ev[1]

    def board(self, u: float, v: float) -> tuple[float, float]:
        return (self.c[0] + u * self.eu[0] + v * self.ev[0], self.c[1] + u * self.eu[1] + v * self.ev[1])

    def dir_local(self, d) -> tuple[float, float]:
        return d[0] * self.eu[0] + d[1] * self.eu[1], d[0] * self.ev[0] + d[1] * self.ev[1]


# ============================================================================ raster
def _circle(c, r, n=24):
    return [(c[0] + r * math.cos(2 * math.pi * i / n), c[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _pad_poly(p: EX.Pad):
    w, h = p.size
    if p.shape == "circle":
        return _circle(p.at, max(w, h) / 2)
    out = []
    for lx, ly in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        dx, dy = EX._rot(lx, ly, p.angle)
        out.append((p.at[0] + dx, p.at[1] + dy))
    return out


def _track_poly(t: EX.Track):
    n = 1 if t.kind == "segment" else 12
    pts = []
    if t.kind == "arc" and t.mid is not None and EX._circle3(t.start, t.mid, t.end) is not None:
        (cx, cy), r = EX._circle3(t.start, t.mid, t.end)
        a1 = math.atan2(t.start[1] - cy, t.start[0] - cx)
        am = math.atan2(t.mid[1] - cy, t.mid[0] - cx)
        a3 = math.atan2(t.end[1] - cy, t.end[0] - cx)
        d13 = (a3 - a1) % (2 * math.pi)
        d1m = (am - a1) % (2 * math.pi)
        sweep = d13 if d1m <= d13 else d13 - 2 * math.pi
        pts = [(cx + r * math.cos(a1 + sweep * i / n), cy + r * math.sin(a1 + sweep * i / n)) for i in range(n + 1)]
    else:
        pts = [t.start, t.end]
    hw = t.width / 2
    polys = []
    for a, b in zip(pts, pts[1:]):           # one rectangle per piece plus round ends
        d = math.dist(a, b) or 1.0
        nx, ny = -(b[1] - a[1]) / d * hw, (b[0] - a[0]) / d * hw
        polys.append([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)])
    polys += [_circle(p, hw, 12) for p in pts]
    return polys


def _bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def layer_polygons(board: EX.Board, layer: str, box) -> dict[str, list]:
    """Copper polygons of `layer` that meet the board box (x0, y0, x1, y1): GND copper and other nets' zones."""
    x0, y0, x1, y1 = box

    def meets(poly):
        a = _bbox(poly)
        return a[2] >= x0 and a[0] <= x1 and a[3] >= y0 and a[1] <= y1

    gnd, other = [], []
    for z in board.zones:
        if z.keepout:
            continue
        for poly in z.filled.get(layer, []):
            if meets(poly):
                (gnd if z.net == "GND" else other).append(poly)
    for p in board.pads:
        if p.net == "GND" and (layer in p.layers or "*.Cu" in p.layers):
            poly = _pad_poly(p)
            if meets(poly):
                gnd.append(poly)
    for t in board.tracks:
        if t.net == "GND" and t.layer == layer:
            for poly in _track_poly(t):
                if meets(poly):
                    gnd.append(poly)
    for v in board.vias:
        if v.net == "GND" and v.kind == "through":
            poly = _circle(v.at, v.size / 2, 16)
            if meets(poly):
                gnd.append(poly)
    return {"gnd": gnd, "other": other}


def _scanfill(polys, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Cells (centres xs, ys) inside any polygon, each polygon by the even-odd rule: bool [len(ys), len(xs)]."""
    out = np.zeros((len(ys), len(xs)), bool)
    for poly in polys:
        a = np.asarray(poly, float)
        if len(a) < 3:
            continue
        b = np.roll(a, -1, axis=0)
        ax, ay, bx, by = a[:, 0], a[:, 1], b[:, 0], b[:, 1]
        rows = np.nonzero((ys >= ay.min()) & (ys <= ay.max()))[0]
        for j in rows:
            y = ys[j]
            span = (ay <= y) != (by <= y)
            if not span.any():
                continue
            xi = np.sort(ax[span] + (y - ay[span]) * (bx[span] - ax[span]) / (by[span] - ay[span]))
            d = np.zeros(len(xs) + 1, int)
            i0 = np.searchsorted(xs, xi[0::2])
            i1 = np.searchsorted(xs, xi[1::2], side="right")
            np.add.at(d, i0[:len(i1)], 1)
            np.add.at(d, i1, -1)
            out[j] |= np.cumsum(d)[:-1] > 0
    return out


def raster(board: EX.Board, fr: Frame, win: tuple[float, float, float, float], step: float = RASTER) -> dict:
    """Copper of every layer on the local grid of window win = (u0, u1, v0, v1): {layer: {"gnd", "other"}}
    as bool arrays [nu, nv] (cell centres u0 + (i + 0.5) step)."""
    u0, u1, v0, v1 = win
    nu, nv = int(round((u1 - u0) / step)), int(round((v1 - v0) / step))
    uc = u0 + (np.arange(nu) + 0.5) * step
    vc = v0 + (np.arange(nv) + 0.5) * step
    corners = [fr.board(u, v) for u in (u0, u1) for v in (v0, v1)]
    bx0, by0 = min(c[0] for c in corners), min(c[1] for c in corners)
    bx1, by1 = max(c[0] for c in corners), max(c[1] for c in corners)
    nx, ny = int(round((bx1 - bx0) / step)), int(round((by1 - by0) / step))
    xs = bx0 + (np.arange(nx) + 0.5) * step
    ys = by0 + (np.arange(ny) + 0.5) * step
    # local cell (i, k) -> board cell (iy, ix)
    U, V = np.meshgrid(uc, vc, indexing="ij")
    BX = fr.c[0] + U * fr.eu[0] + V * fr.ev[0]
    BY = fr.c[1] + U * fr.eu[1] + V * fr.ev[1]
    ix = np.clip(np.floor((BX - bx0) / step).astype(int), 0, nx - 1)
    iy = np.clip(np.floor((BY - by0) / step).astype(int), 0, ny - 1)
    out = {}
    for ly in COPPER:
        polys = layer_polygons(board, ly, (bx0, by0, bx1, by1))
        g = _scanfill(polys["gnd"], xs, ys)
        o = _scanfill(polys["other"], xs, ys) & ~g
        out[ly] = {"gnd": g[iy, ix], "other": o[iy, ix]}
    out["_grid"] = {"u": uc, "v": vc, "step": step, "win": win}
    return out


def rects(mask: np.ndarray, win, step: float = RASTER) -> list[list[float]]:
    """Merge the set cells of mask [nu, nv] into rectangles [u0, u1, v0, v1] (runs along v, then equal runs of
    neighbouring u columns joined)."""
    u0, _, v0, _ = win
    runs_prev: dict[tuple[int, int], int] = {}
    out = []
    nu, nv = mask.shape

    def col_runs(col):
        r, k = [], 0
        while k < nv:
            if col[k]:
                s = k
                while k < nv and col[k]:
                    k += 1
                r.append((s, k))
            else:
                k += 1
        return r

    for i in range(nu + 1):
        cur = set(col_runs(mask[i])) if i < nu else set()
        for run, start in list(runs_prev.items()):
            if run not in cur:
                out.append([_r(u0 + start * step), _r(u0 + i * step), _r(v0 + run[0] * step), _r(v0 + run[1] * step)])
                del runs_prev[run]
        for run in cur:
            runs_prev.setdefault(run, i)
    return sorted(out)


def free_run(mask_col: np.ndarray, vc: np.ndarray, v_centre: float, hw: float) -> tuple[float | None, float | None]:
    """Gap from a line of half-width hw centred at v_centre to the nearest set cell on each side (+v, -v), in
    one raster column; None if there is none in the column."""
    step = vc[1] - vc[0]
    up = [vc[k] - step / 2 for k in range(len(vc)) if mask_col[k] and vc[k] > v_centre]
    dn = [vc[k] + step / 2 for k in range(len(vc)) if mask_col[k] and vc[k] < v_centre]
    gp = (min(up) - v_centre - hw) if up else None
    gm = (v_centre - max(dn) - hw) if dn else None
    return gp, gm


def first_metal_below(rs: dict, layer: str, i: int, k: int) -> str | None:
    """The first layer below `layer` (F.Cu down, B.Cu up) with copper in raster cell (i, k)."""
    order = COPPER[COPPER.index(layer) + 1:] if layer == "F.Cu" else COPPER[:COPPER.index(layer)][::-1]
    for ly in order:
        if rs[ly]["gnd"][i, k] or rs[ly]["other"][i, k]:
            return ly
    return None


def ground_barrels(board: EX.Board, fr: Frame, win) -> list[dict]:
    """Through GND vias and GND plated holes inside the window: local centre and drill radius."""
    u0, u1, v0, v1 = win
    out = []
    for v in board.vias:
        if v.net == "GND" and v.kind == "through":
            u, w = fr.local(v.at)
            if u0 <= u <= u1 and v0 <= w <= v1:
                out.append({"u": _r(u), "v": _r(w), "r": _r(v.drill / 2), "what": "via"})
    for p in board.pads:
        if p.net == "GND" and p.kind == "thru_hole" and p.drill:
            u, w = fr.local(p.at)
            if u0 <= u <= u1 and v0 <= w <= v1:
                out.append({"u": _r(u), "v": _r(w), "r": _r(p.drill / 2), "what": f"{p.ref} pad {p.number}"})
    return sorted(out, key=lambda b: (b["u"], b["v"]))


def base_params(kind: str, geom: dict, ports: list[dict], which: str, st: dict) -> dict:
    """The full parameter set of one run: geometry, stackup, mesh, ports, domain, boundaries, excitation."""
    m = mesh_settings(st, which)
    wu0, wu1, wv0, wv1 = geom["window"]
    zs = st["sheets"]
    axes = {p["axis"] for p in ports}
    mu = m["axis_margin_mm"] if "u" in axes else m["side_margin_mm"]
    mv = m["axis_margin_mm"] if "v" in axes else m["side_margin_mm"]
    return {
        "kind": kind, "geometry": {k: v for k, v in geom.items() if not k.startswith("_") and k != "ports"},
        "stack": st, "mesh": m, "ports": ports,
        "domain": [_r(wu0 - mu), _r(wu1 + mu), _r(wv0 - mv), _r(wv1 + mv),
                   _r(zs["B.Cu"] - m["air_mm"]), _r(zs["F.Cu"] + m["air_mm"])],
        "excite": EXCITE, "boundary": BOUNDARY, "freq": FREQ,
        "end_criteria": END_CRITERIA, "max_timesteps": MAX_TIMESTEPS, "runner": RUNNER,
    }


def port_line_key(p: dict) -> str:
    return f"{p['layer'].split('.')[0]}_{p['width']:.2f}_over_{p['ref_layer'].split('.')[0]}"


def port_check_params(kind: str, port: dict, st: dict, which: str = "fine") -> dict:
    """A plain straight line of a port's width, layer and reference plane, between two ports set up exactly as
    in the structure runs: what it shows besides a perfect line (S11 below -40 dB, |S21| = 0 dB) is the
    error the ports themselves bring."""
    h = abs(st["sheets"][port["layer"]] - st["sheets"][port["ref_layer"]])
    half = math.ceil((port["width"] / 2 + max(1.5, 3 * h)) / RASTER) * RASTER
    win = [-1.0, 1.0, -_r(half), _r(half)]
    a, b = COPPER.index(port["layer"]), COPPER.index(port["ref_layer"])
    beyond = COPPER[b:] if a < b else COPPER[:b + 1]
    w = port["width"]
    geom = {
        "window": win,
        "layers": {ly: ([[win[0], win[1], win[2], win[3]]] if ly in beyond else []) for ly in COPPER},
        "ground_barrels": [],
        "signal": {"boxes": [{"layer": port["layer"], "u0": -1e3, "u1": 1e3, "v0": _r(-w / 2), "v1": _r(w / 2)}],
                   "discs": [], "barrels": []},
        "mesh_keys": {"u": [], "v": [_r(-w / 2), _r(w / 2)]},
    }
    ports = [{"layer": port["layer"], "ref_layer": port["ref_layer"], "axis": "u", "width": w, "centre": 0.0,
              "start": _r(win[0] - PORT_GAP - PORT_LEN), "stop": _r(win[0] - PORT_GAP)},
             {"layer": port["layer"], "ref_layer": port["ref_layer"], "axis": "u", "width": w, "centre": 0.0,
              "start": _r(win[1] + PORT_GAP + PORT_LEN), "stop": _r(win[1] + PORT_GAP)}]
    return base_params(f"{kind}_port_check", geom, ports, which, st)


def port_check_jobs(kind: str, groups_params: list[dict], st: dict, which: str = "fine") -> list[dict]:
    """One plain-line check (on the mesh of the answer) per distinct port line of a kind's structures."""
    seen: dict[str, dict] = {}
    for params in groups_params:
        for p in params["ports"]:
            seen.setdefault(port_line_key(p), p)
    return [{"name": f"{kind}_portcheck_{k}", "members": [k], "mesh": which,
             "params": port_check_params(kind, p, st, which)} for k, p in sorted(seen.items())]


def port_checks(kind: str, groups_params: list[dict], st: dict, which: str = "fine",
                raw: bool = False) -> dict:
    """For the domain build: each port line's plain-line check (its summary, or the stored result when `raw`),
    or None when not stored."""
    out = {}
    for job in port_check_jobs(kind, groups_params, st, which):
        res = lookup(job["name"], job["params"])
        out[job["members"][0]] = None if res is None else (res if raw else summarise(res))
    return out


def plan_jobs(kind: str, groups: list[dict], params_for, levels: tuple[str, str] = LEVELS_DEFAULT) -> list[dict]:
    """Every run of a kind: each distinct structure on its pair of meshes (the answer, then the coarser check),
    then one plain-line check per distinct port line on the answer's mesh."""
    st = stack()
    jobs = []
    for gr in groups:
        for which in levels:
            jobs.append({"name": f"{kind}_{gr['rep']}_{which}", "members": gr["members"], "mesh": which,
                         "params": params_for(gr["geometry"], which, st)})
    top = [j["params"] for j in jobs if j["mesh"] == levels[0]]
    return jobs + port_check_jobs(kind, top, st, levels[0])


def collect(kind: str, groups: list[dict], params_for, view: str,
            levels: tuple[str, str] = LEVELS_DEFAULT) -> dict:
    """For the domain build: every distinct structure with its two results and mesh check, and the plain-line
    check of each of its ports; a structure with a run missing carries a flag instead. `runs["fine"]` is the
    answer (mesh `levels[0]`), `runs["coarse"]` the coarser check (`levels[1]`). Both runs are also given in the
    `line` view, each port at its line's impedance from the plain-line check on the answer's mesh (the same
    reference for both meshes)."""
    st = stack()
    top = {gr["rep"]: params_for(gr["geometry"], levels[0], st) for gr in groups}
    raw = port_checks(kind, list(top.values()), st, levels[0], raw=True)
    checks = {k: (None if r is None else summarise(r)) for k, r in raw.items()}
    out = []
    for gr in groups:
        e = {"rep": gr["rep"], "members": gr["members"], "info": gr["infos"], "runs": {},
             "meshes": {"fine": levels[0], "coarse": levels[1]},
             "port_lines": [port_line_key(p) for p in top[gr["rep"]]["ports"]]}
        z_lines = None
        if all(raw.get(k) is not None for k in e["port_lines"]):
            z_lines = np.column_stack([check_z(raw[k]) for k in e["port_lines"]])
            e["z_lines_ohm_at_spot"] = [checks[k]["z_port1_ohm_at_spot"] for k in e["port_lines"]]
        for role, which in zip(("fine", "coarse"), levels):
            name = f"{kind}_{gr['rep']}_{which}"
            params = top[gr["rep"]] if role == "fine" else params_for(gr["geometry"], which, st)
            res = lookup(name, params)
            e["runs"][role] = None if res is None else {"name": name, "mesh": params["mesh"],
                                                         "summary": summarise(res, z_lines),
                                                         "cells_total": res["cells_total"], "wall_s": res["wall_s"],
                                                         "curves": res}
        if z_lines is None and view == "line":
            e["flag"] = "port check not cached: run --plan then --run"
        elif all(e["runs"].values()):
            e["mesh_check"] = settle(e["runs"]["fine"]["summary"], e["runs"]["coarse"]["summary"], view)
            e["mesh_check"]["meshes"] = list(levels)
        else:
            e["flag"] = "EM run not cached for the current geometry: run --plan then --run"
        out.append(e)
    for e in out:
        if any(checks.get(k) is None for k in e["port_lines"]):
            e.setdefault("flag", "port check not cached: run --plan then --run")
    return {"structures": out, "port_checks": checks, "band_hz": BAND, "spot_hz": F_SPOT, "view": view}


def model_notes() -> list[str]:
    return [
        "copper: zero-thickness perfect conductor at each copper layer; dielectrics lossless (line loss is LAY-02's)",
        "no solder mask",
        f"board copper inside the window rasterised at {RASTER} mm: GND zones, pads, tracks and vias; other nets' "
        "zones as unconnected metal; other nets' pads and tracks not modelled",
        "signal path idealised: pad or via as drawn, tracks straight at their own width in the direction the "
        "first board segment leaves; same-layer ground nearer than the measured gap is cleared",
        "outside the window every layer continues as it is at the window edge, out through the absorbing boundary",
        "ports: openEMS microstrip ports on the idealised lines outside the window; beyond the window on a "
        "port's side only the port line and the layers past its reference plane continue (same-layer ground and "
        "layers between line and plane stop at the window edge), and the reference plane is whole there",
        "one run per driven port gives the full 2 x 2 S-matrix, each port at its own line impedance (openEMS "
        "measures it from the fields), reference planes moved back to the window edges; other references by "
        "renormalisation",
        "zero-thickness copper makes a narrow line read a few ohm higher than the real 35 um copper; with each "
        "port at its own line impedance this bias stays out of the transition's own reflection",
    ]


# ============================================================================ jobs and results
def job_file(kind: str) -> pathlib.Path:
    return JOBS / f"{kind}.json"


def write_jobs(kind: str, jobs: list[dict]) -> pathlib.Path:
    JOBS.mkdir(parents=True, exist_ok=True)
    p = job_file(kind)
    p.write_text(json.dumps(jobs, indent=1, sort_keys=True) + "\n")
    return p


def read_jobs(kind: str) -> list[dict]:
    p = job_file(kind)
    if not p.is_file():
        raise SystemExit(f"no job file {p.relative_to(ROOT)}: run the --plan step first in the tools image")
    return json.loads(p.read_text())


def lookup(name: str, params: dict) -> dict | None:
    rec = EM.read_cached(RESULTS, name, params)
    return rec["result"] if rec else None


def s_matrix(res: dict) -> np.ndarray:
    """The stored S-matrix [f, 2, 2], each port normalised to its own line impedance (power waves)."""
    S = np.zeros((len(res["f_hz"]), 2, 2), complex)
    for i in range(2):
        for j in range(2):
            re, im = res["s_own"][f"s{i + 1}{j + 1}"]
            S[:, i, j] = np.asarray(re) + 1j * np.asarray(im)
    return S


def renormalise(S: np.ndarray, z_old: np.ndarray, z_new: np.ndarray) -> np.ndarray:
    """Change the (real) reference impedance of each port, power waves a = (V + zI)/(2 sqrt z), b = (V - zI)/
    (2 sqrt z). With G = diag((z' - z)/(z' + z)) and c = diag((z + z')/(2 sqrt(z z'))) the new waves are
    a' = c(a - G b), b' = c(b - G a), so S' = c (S - G)(I - G S)^-1 c^-1."""
    out = np.empty_like(S)
    for k in range(S.shape[0]):
        zo, zn = np.asarray(z_old[k], float), np.asarray(z_new[k], float)
        g = np.diag((zn - zo) / (zn + zo))
        c = np.diag((zo + zn) / (2 * np.sqrt(zo * zn)))
        out[k] = c @ (S[k] - g) @ np.linalg.inv(np.eye(2) - g @ S[k]) @ np.linalg.inv(c)
    return out


def views(res: dict, z_lines: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """The S-matrix three ways: `own` (each port at its own line impedance as measured in this run: the
    transition alone), `50` (both ports at 50 ohm) and `conn` (port 1 at its own line impedance, port 2 at 50 ohm:
    a matched feed line into a 50 ohm connector at port 2's reference plane). Given `z_lines` [f, 2], the
    impedance of each port line from its plain-line check, a fourth: `line` (each port at that impedance). The
    impedance a port measures next to a strong reflection moves with the mesh by a few per cent (2 % between the
    via's fine and finer meshes, where the plain lines agree to 0.1 %), and `own` moves with it; `line` is the
    same reference for every mesh."""
    S = s_matrix(res)
    z = np.asarray(res["z_line_ohm"]).T          # [f, 2]
    z50 = np.full_like(z, Z0)
    zc = np.column_stack([z[:, 0], np.full(len(z), Z0)])
    out = {"own": S, "50": renormalise(S, z, z50), "conn": renormalise(S, z, zc)}
    if z_lines is not None:
        out["line"] = renormalise(S, z, np.asarray(z_lines, float))
    return out


def check_z(check: dict) -> np.ndarray:
    """A plain-line check's line impedance [f] (the mean of its two ports)."""
    return np.mean(np.asarray(check["z_line_ohm"], float), axis=0)


def summarise(res: dict, z_lines: np.ndarray | None = None) -> dict:
    """Values at 5.8 GHz and the worst over the ISM band, for each view of the S-matrix."""
    f = np.asarray(res["f_hz"])
    band = (f >= BAND[0]) & (f <= BAND[1])
    fb = np.linspace(BAND[0], BAND[1], 7)
    db = lambda x: 20 * np.log10(np.abs(x) + 1e-15)
    out = {}
    for name, S in views(res, z_lines).items():
        for key, v in (("s11", db(S[:, 0, 0])), ("s21", db(S[:, 1, 0])), ("s22", db(S[:, 1, 1]))):
            out[f"{key}_{name}_db_at_spot"] = _r(np.interp(F_SPOT, f, v), 3)
            vb = np.interp(fb, f, v)
            if band.any():
                vb = np.concatenate([vb, v[band]])
            out[f"{key}_{name}_db_band_worst"] = _r(vb.min() if key == "s21" else vb.max(), 3)
        left = 100 * (1 - np.abs(S[:, 0, 0]) ** 2 - np.abs(S[:, 1, 0]) ** 2)
        out[f"power_left_{name}_pct_at_spot"] = _r(np.interp(F_SPOT, f, left), 3)
    for i, z in enumerate(res["z_line_ohm"], start=1):
        out[f"z_port{i}_ohm_at_spot"] = _r(np.interp(F_SPOT, f, np.asarray(z)), 2)
    out["reciprocity_db_at_spot"] = _r(abs(out["s21_own_db_at_spot"] - _r(
        np.interp(F_SPOT, f, db(s_matrix(res)[:, 0, 1])), 3)), 3)
    return out


def settle(fine: dict, coarse: dict, view: str) -> dict:
    """Does the coarse run agree with the fine one within SETTLE_TOL, in the view that decides?"""
    lin = lambda db: 10 ** (db / 20)
    k11 = (f"s11_{view}_db_at_spot", f"s11_{view}_db_band_worst")
    k21 = (f"s21_{view}_db_at_spot", f"s21_{view}_db_band_worst")
    d11 = max(abs(lin(fine[k]) - lin(coarse[k])) for k in k11)
    d21 = max(abs(fine[k] - coarse[k]) for k in k21)
    ok = EM.settled(0.0, d11, SETTLE_TOL["s11_lin"]) and EM.settled(0.0, d21, SETTLE_TOL["s21_db"])
    return {"settled": bool(ok), "view": view, "d_s11_lin": _r(d11, 4), "d_s21_db": _r(d21, 4),
            "tolerance": SETTLE_TOL}


# ============================================================================ openEMS model (sim image)
def _merge(groups, tol):
    kept: list[float] = []
    for grp in groups:
        for v in np.atleast_1d(np.asarray(grp, float)):
            if all(abs(v - k) >= tol for k in kept):
                kept.append(float(v))
    return sorted(kept)


def port_side(p: dict, win) -> str:
    """The window side ("u0", "u1", "v0", "v1") a port lies beyond."""
    lo = win[0] if p["axis"] == "u" else win[2]
    return p["axis"] + ("0" if p["start"] < lo else "1")


def cleaned_layers(p: dict) -> list[str]:
    """Layers left out beyond the window on a port's side: the strip's own layer (no same-layer ground beside
    the port line) and every layer between the strip and its reference plane. Kept, those pieces would be
    tied to ground only inside the window and carry a second mode along the port line."""
    a, b = COPPER.index(p["layer"]), COPPER.index(p["ref_layer"])
    return COPPER[a:b] if a < b else COPPER[b + 1:a + 1]


def mesh_key_lines(params: dict) -> tuple[dict, dict]:
    """The mesh lines the set-up places by rule, before the uniform fill and openEMS's smoothing: `keys` (the
    geometry's edges and the ports' ends) and `third` (a line det/3 inside and 2 det/3 outside each port strip's edge,
    so the edge field and the port's current loop are resolved), each {"u": [...], "v": [...]}. Geometry only."""
    g, m = params["geometry"], params["mesh"]
    det = m["detail_mm"]
    keys = {"u": list(g["mesh_keys"]["u"]), "v": list(g["mesh_keys"]["v"])}
    third: dict[str, list[float]] = {"u": [], "v": []}
    for p in params["ports"]:
        a = p["axis"]
        keys[a] += [p["start"], p["stop"]]
        t = "v" if a == "u" else "u"
        for s in (1, -1):
            e = p["centre"] + s * p["width"] / 2
            third[t] += [e - s * det / 3, e + s * 2 * det / 3]
    return keys, third


def build(params: dict, excite: int = 1):
    """CSXCAD model and openEMS set-up from the parameters alone, port `excite` driven. Returns
    (fdtd, csx, ports)."""
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS

    st, m, g = params["stack"], params["mesh"], params["geometry"]
    U0, U1, V0, V1, Z0_, Z1_ = params["domain"]
    wu0, wu1, wv0, wv1 = g["window"]
    zs = st["sheets"]
    fdtd = openEMS(NrTS=params["max_timesteps"], EndCriteria=params["end_criteria"])
    fdtd.SetGaussExcite(params["excite"]["f0_hz"], params["excite"]["fc_hz"])
    fdtd.SetBoundaryCond(params["boundary"])
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    grid = csx.GetGrid()
    grid.SetDeltaUnit(1e-3)

    for s in st["slabs"]:
        csx.AddMaterial(f"d_{s['top']}_{s['bottom']}", epsilon=s["er"]).AddBox(
            [U0, V0, s["z_bot"]], [U1, V1, s["z_top"]], priority=1)
    pec = csx.AddMetal("pec")
    eps = 1e-6
    clean: dict[str, set[str]] = {"u0": set(), "u1": set(), "v0": set(), "v1": set()}
    for p in params["ports"]:
        clean[port_side(p, g["window"])] |= set(cleaned_layers(p))
    for ly, rr in g["layers"].items():
        z = zs[ly]
        for a0, a1, b0, b1 in rr:
            a0 = U0 if a0 <= wu0 + eps and ly not in clean["u0"] else a0
            a1 = U1 if a1 >= wu1 - eps and ly not in clean["u1"] else a1
            b0 = V0 if b0 <= wv0 + eps and ly not in clean["v0"] else b0
            b1 = V1 if b1 >= wv1 - eps and ly not in clean["v1"] else b1
            pec.AddBox([a0, b0, z], [a1, b1, z], priority=5)
    # each port line's reference plane, whole, from the window edge out through the boundary
    for p in params["ports"]:
        side = port_side(p, g["window"])
        z = zs[p["ref_layer"]]
        if side == "u0":
            pec.AddBox([U0, V0, z], [wu0, V1, z], priority=5)
        elif side == "u1":
            pec.AddBox([wu1, V0, z], [U1, V1, z], priority=5)
        elif side == "v0":
            pec.AddBox([U0, V0, z], [U1, wv0, z], priority=5)
        else:
            pec.AddBox([U0, wv1, z], [U1, V1, z], priority=5)
    # exact circular holes in a plane (antipads): dielectric of higher priority than the plane, lower than pads
    for h in g.get("holes", []):
        z = zs[h["layer"]]
        er = np.mean([s["er"] for s in st["slabs"] if h["layer"] in (s["top"], s["bottom"])])
        csx.AddMaterial(f"hole_{h['layer']}_{h['u']}_{h['v']}", epsilon=float(er)).AddCylinder(
            [h["u"], h["v"], z - 1e-4], [h["u"], h["v"], z + 1e-4], h["r"], priority=7)
    for pt in g.get("patches", []):       # ground copper inside a hole (return pads), drawn over it
        pts = np.asarray(pt["points"], float).T
        pec.AddPolygon(pts, "z", zs[pt["layer"]], priority=10)
    zF, zB = zs["F.Cu"], zs["B.Cu"]
    for b in g["ground_barrels"]:
        pec.AddCylinder([b["u"], b["v"], zB], [b["u"], b["v"], zF], b["r"], priority=10)
    for box in g["signal"]["boxes"]:
        ly, a0, a1, b0, b1 = box["layer"], box["u0"], box["u1"], box["v0"], box["v1"]
        a0, a1 = max(a0, U0), min(a1, U1)
        b0, b1 = max(b0, V0), min(b1, V1)
        pec.AddBox([a0, b0, zs[ly]], [a1, b1, zs[ly]], priority=10)
    for d in g["signal"]["discs"]:
        t = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        pts = np.array([d["u"] + d["r"] * np.cos(t), d["v"] + d["r"] * np.sin(t)])
        pec.AddPolygon(pts, "z", zs[d["layer"]], priority=10)
    for c in g["signal"]["barrels"]:
        pec.AddCylinder([c["u"], c["v"], zB], [c["u"], c["v"], zF], c["r"], priority=10)

    # ---- mesh
    det = m["detail_mm"]
    tol = 0.4 * det
    keys, third = mesh_key_lines(params)
    uni = {"u": np.arange(wu0, wu1 + det / 2, det), "v": np.arange(wv0, wv1 + det / 2, det)}
    fine_box = {"u": [], "v": []}
    if g.get("mesh_refine"):
        rb, fct = g["mesh_refine"]["box"], g["mesh_refine"]["factor"]
        d2 = det * fct
        fine_box = {"u": np.arange(rb[0], rb[1] + d2 / 2, d2), "v": np.arange(rb[2], rb[3] + d2 / 2, d2)}
    port_axes = {p["axis"] for p in params["ports"]}
    for ax, name, lo, hi in (("u", "x", U0, U1), ("v", "y", V0, V1)):
        lines = _merge([[lo, hi], third[ax], keys[ax]], tol)
        if len(fine_box[ax]):
            lines = _merge([lines, fine_box[ax]], 0.4 * det * g["mesh_refine"]["factor"])
        lines = _merge([lines, uni[ax]], tol)
        grid.AddLine(name, lines)
        cap = m["axis_cap_mm"] if ax in port_axes else m["cap_mm"]
        grid.SmoothMeshLines(name, cap, 1.4)
    zl = [Z0_, Z1_]
    for s in st["slabs"]:
        n = m["prepreg_cells"] if s["kind"] == "prepreg" else m["core_cells"]
        zl += list(np.linspace(s["z_bot"], s["z_top"], n + 1))
    grid.AddLine("z", _merge([zl], 1e-4))
    grid.SmoothMeshLines("z", m["cap_mm"], 1.4)

    # ---- ports
    ports = []
    for n, p in enumerate(params["ports"], start=1):
        hw = p["width"] / 2
        c = p["centre"]
        zsig, zref = zs[p["layer"]], zs[p["ref_layer"]]
        if p["axis"] == "u":
            start, stop, prop = [p["start"], c - hw, zsig], [p["stop"], c + hw, zref], "x"
        else:
            start, stop, prop = [c - hw, p["start"], zsig], [c + hw, p["stop"], zref], "y"
        ports.append(fdtd.AddMSLPort(n, pec, start, stop, prop, "z", excite=1 if n == excite else 0,
                                     FeedShift=m["port_feed_shift_mm"], MeasPlaneShift=m["port_meas_shift_mm"],
                                     priority=20))
    return fdtd, csx, ports


def run(params: dict, work: pathlib.Path, threads: int = 0) -> dict:
    """Run one parameter set in openEMS and return the result record (curves and run statistics)."""
    import shutil

    if work.exists():
        shutil.rmtree(work)
    fq = params["freq"]
    f = np.linspace(fq["start_hz"], fq["stop_hz"], fq["points"])
    win = params["geometry"]["window"]
    edge = {"u0": win[0], "u1": win[1], "v0": win[2], "v1": win[3]}
    # reference planes moved back to the window edges: the distance from each port's outer end to its edge
    shifts = [abs(p["start"] - edge[port_side(p, win)]) for p in params["ports"]]
    waves: dict[int, list] = {}
    zline: dict[int, np.ndarray] = {}
    wall, n_cells = 0.0, []
    for exc in (1, 2):                   # one run per driven port: the full 2 x 2 matrix
        wd = work / f"port{exc}"
        wd.mkdir(parents=True)
        fdtd, csx, ports = build(params, excite=exc)
        grid = csx.GetGrid()
        n_cells = [len(grid.GetLines(a)) - 1 for a in "xyz"]
        if exc == 1:
            csx.Write2XML(str(work / "model.xml"))
        t0 = time.time()
        fdtd.Run(str(wd), cleanup=True, numThreads=threads)
        wall += time.time() - t0
        vi = []
        for p, shift in zip(ports, shifts):
            p.CalcPort(str(wd), f, ref_plane_shift=shift)
            vi.append((p.uf_tot.copy(), p.if_tot.copy(), np.real(p.Z_ref).copy()))
        zline[exc] = vi[exc - 1][2]       # each port's line impedance from the run that drives it
        waves[exc] = vi
    S = np.zeros((len(f), 2, 2), complex)
    for exc in (1, 2):
        ab = []
        for k, (V, I, _) in enumerate(waves[exc], start=1):
            z = zline[k]
            ab.append(((V + z * I) / (2 * np.sqrt(z)), (V - z * I) / (2 * np.sqrt(z))))
        a_drive = ab[exc - 1][0]
        for k in (1, 2):
            S[:, k - 1, exc - 1] = ab[k - 1][1] / a_drive
    res = {
        "f_hz": f.tolist(),
        "s_own": {f"s{i + 1}{j + 1}": [S[:, i, j].real.round(6).tolist(), S[:, i, j].imag.round(6).tolist()]
                  for i in range(2) for j in range(2)},
        "z_line_ohm": [zline[1].round(3).tolist(), zline[2].round(3).tolist()],
        "reference_planes": "both moved back to the window edges (ref_plane_shift with each line's own beta)",
        "cells": n_cells, "cells_total": int(np.prod(n_cells)), "wall_s": round(wall, 1),
    }
    return res


def run_jobs(kind: str, only: list[str] | None = None, threads: int = 0) -> int:
    """`--run`: every job of `kind` (or the named ones) through the cache; a stored result is not run again."""
    jobs = read_jobs(kind)
    # the cheap runs first: coarse meshes, then the port checks, then the fine meshes
    order = {"coarse": 0, "fine": 2, "finer": 3}
    jobs.sort(key=lambda j: (1 if "portcheck" in j["name"] else order[j["mesh"]], j["name"]))
    for job in jobs:
        if only and job["name"] not in only:
            continue
        name, params = job["name"], job["params"]
        hit = EM.read_cached(RESULTS, name, params)
        if hit:
            print(f"{name}: cached ({hit['result'].get('wall_s')} s when run)")
            continue
        print(f"{name}: running", flush=True)
        res = EM.cached_run(name, params, lambda: run(params, WORK / name, threads), RESULTS)
        s = summarise(res)
        print(f"{name}: {res['cells_total']} cells, {res['wall_s']} s; at 5.8 GHz S11 own "
              f"{s['s11_own_db_at_spot']} dB, conn {s['s11_conn_db_at_spot']} dB, 50 {s['s11_50_db_at_spot']} dB; "
              f"S21 own {s['s21_own_db_at_spot']} dB; left {s['power_left_own_pct_at_spot']} %; "
              f"Z ports {s['z_port1_ohm_at_spot']}, {s['z_port2_ohm_at_spot']}", flush=True)
    return 0


def cli(kind: str, plan_fn, argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=f"LAY-03 openEMS runs: {kind}")
    ap.add_argument("--plan", action="store_true", help="tools image: write the job file from the board")
    ap.add_argument("--run", action="store_true", help="sim image: run the jobs not yet stored")
    ap.add_argument("--only", nargs="*", help="run only these job names")
    ap.add_argument("--threads", type=int, default=0, help="openEMS threads (0: all)")
    a = ap.parse_args(argv)
    if a.plan:
        jobs = plan_fn()
        p = write_jobs(kind, jobs)
        for j in jobs:
            hit = "stored" if EM.read_cached(RESULTS, j["name"], j["params"]) else "to run"
            print(f"{j['name']}: members {j['members']}, {hit}")
        print(f"wrote {p.relative_to(ROOT)}")
        return 0
    if a.run:
        return run_jobs(kind, a.only, a.threads)
    ap.print_help()
    return 2
