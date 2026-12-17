"""brd-02 step 3, THM-01: the board's heat balance and every part's local temperature on a copper plate.

The board is one plate cut to its Edge.Cuts outline (`analysis/_shared/board_geometry.py`), on a square grid of
`DX_MM`. Each cell loses heat from both faces to the air, and conducts to its four neighbours through the copper fills
of the six layers as saved in the board file. Each part's dissipation from `power.yaml` (read by `inputs.py`, never
recomputed) enters the cells under its pads. Solved for the temperature rise over ambient by preconditioned conjugate
gradients (the operator is symmetric positive definite). Pure functions; nothing is written.

  cell balance   q_i = sum_j g_ij (T_i - T_j) + 2 dA [h + h_rad,i] (T_i - T_a)
  copper         g_ij = k_cu * sum_l t_l [cell i and cell j both inside a fill of layer l]   (square cells: dy/dx = 1)
  radiation      h_rad = eps sigma (T^2 + T_a^2)(T + T_a), kelvin, surroundings at ambient, iterated to convergence
  local temp.    T_local = mean of T over the cells under the part's pads

Inputs and their sources:
  h              10 W/m2K still air (pessimistic) and 20 W/m2K vented (the likely drone case): corners.yaml (PLAN.md s7),
                 per face, convection only
  t_l            copper thickness per layer: stackup.yaml (L1..L6 = F.Cu, In1..In4, B.Cu)
  k_cu           Wiedemann-Franz, k = L0 sigma_e T with the Sommerfeld Lorenz number L0 = (pi^2/3)(k_B/e)^2 (exact SI
                 constants) and sigma_e = 5.8e7 S/m from stackup.yaml (itself an assumption: annealed copper), at 20 C
  eps            not sourced for this board's solder mask. The user's decision of 2026-12-16: no source on file gives
                 the emissivity; JLCPCB's colour guide (https://jlcpcb.com/blog/pcb-solder-mask-colors-performance,
                 updated 2026-11-20) says only "Heat Absorption: Low" for green, with no number. So eps = 0
                 (convection only, fully sourced, pessimistic) is the headline in every table, card, verdict and
                 hand-over value, and eps = 1 (a black body, the most radiation can add) is shown beside it as the
                 bracket; the true value lies between. h = 10 and 20 W/m2K of corners.yaml are read as convection only.
  sigma          Stefan-Boltzmann constant (exact from the SI-defined h, c, k_B)

Assumptions (each pessimistic unless noted, shown on the card):
  A1 FR-4 conducts nothing in the plane and traces and pads spread nothing: only the zone fills carry heat sideways.
  A2 The plate is isothermal through its thickness: both faces and all six layers sit at one temperature per cell
     (optimistic for a part on an outer face whose heat must cross FR-4 to reach the inner planes; not modelled).
  A3 The board edges, the part bodies and the connectors and cables lose nothing.
  A4 The air on both faces is at ambient: no enclosure, no air heated by the board itself.
  A5 A part's heat enters the plate uniformly over its pads' bounding box; parts not on the board file put their
     dissipation uniformly over the whole board so the balance still closes; parts with no published dissipation
     (inputs.py flagged rows) add nothing, and the rows near them read low (they are flagged).
  A6 The pad-to-plate drop (solder, thermal vias) is not modelled: T_local is the plate under the part (optimistic).

The theta JA split (stated here, applied by Step 4's junction model, `split()`): a datasheet's theta JA is measured on
the vendor's (JEDEC) board, so it holds a package term and that board's spreading term. This plate supplies the board
term for this board, so the junction adds only a package term on top of T_local:
  - theta_jc to a soldered pad, or theta_jb (JESD51-8: junction to the board next to the package) where the sheet gives
    one: package term = that number; Tj = T_local + P theta.
  - only theta_ja: the JEDEC board term cannot be separated without the JEDEC board's own model, so the junction is
    bracketed: Tj between T_local (package term 0) and T_local + P theta_ja (the whole JEDEC board counted again, an
    upper bound); the upper bound is used for the verdict.
  - a sheet that says Tj = TA for the part: package term 0.
  - no thermal resistance: no package term, flagged.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from matplotlib.path import Path as MPath

# Exact SI constants (2019 SI): Boltzmann, elementary charge, Planck, speed of light.
K_B = 1.380649e-23
Q_E = 1.602176634e-19
H_PL = 6.62607015e-34
C_0 = 299792458.0
SIGMA_SB = 2 * math.pi**5 * K_B**4 / (15 * H_PL**3 * C_0**2)      # 5.670374e-8 W/m2K4
LORENZ_L0 = (math.pi**2 / 3) * (K_B / Q_E) ** 2                   # 2.443e-8 W ohm/K2
T_REF_K = 293.15
KELVIN = 273.15

DX_MM = 0.5
LAYER_MAP = {"F.Cu": "L1", "In1.Cu": "L2", "In2.Cu": "L3", "In3.Cu": "L4", "In4.Cu": "L5", "B.Cu": "L6"}
EMISSIVITY = {"none": 0.0, "black": 1.0}
EMISSIVITY_DECISION = {
    "decided": "2026-12-16 (the user)",
    "headline": "emissivity 0: convection only, fully sourced, pessimistic",
    "bracket": "emissivity 1: black body, the most radiation can add",
    "finding": "no source on file gives the solder mask's emissivity; JLCPCB's colour guide gives only the qualitative "
               "'Heat Absorption: Low' for green, with no number",
    "reference": "JLCPCB, PCB solder mask colors and performance, https://jlcpcb.com/blog/pcb-solder-mask-colors-performance, "
                 "updated 2026-11-20",
    "film_coefficients": "h = 10 and 20 W/m2K of corners.yaml are read as convection only",
}

# Parts whose sheet gives only an operating or ambient range: the local temperature is held to it (constant names of
# `packages.TABLE`); used by `limits_for_h`.
AMBIENT_LIMITS = {"SKY65404-31": "sky65404_ta_max_c", "93LC46BT-I/OT": "93lc46b_ta_max_c",
                  "W25Q128JVPIQ": "w25q128jv_ta_max_c", "PL133-37TI-R": "pl133_ta_max_c",
                  "X1G0054210307": "tg2520_t_use_max_c"}


def copper_k(sigma_e_s_per_m: float, t_k: float = T_REF_K) -> float:
    """Thermal conductivity of copper from its electrical conductivity, Wiedemann-Franz (W/m K)."""
    return LORENZ_L0 * sigma_e_s_per_m * t_k


@dataclass
class Plate:
    dx_m: float
    x0_mm: float
    y0_mm: float
    mask: np.ndarray          # (ny, nx) cell inside the outline
    gx: np.ndarray            # (ny, nx-1) W/K between (i, j) and (i, j+1)
    gy: np.ndarray            # (ny-1, nx) W/K between (i, j) and (i+1, j)
    cover: dict               # layer -> fraction of board cells inside a fill

    @property
    def da_m2(self) -> float:
        return self.dx_m**2

    @property
    def area_m2(self) -> float:
        return float(self.mask.sum()) * self.da_m2

    def conductance(self) -> np.ndarray:
        """Sum of the copper conductances (W/K) from each cell to its neighbours."""
        g = np.zeros(self.mask.shape)
        g[:, :-1] += self.gx
        g[:, 1:] += self.gx
        g[:-1, :] += self.gy
        g[1:, :] += self.gy
        return g

    def centres(self):
        ny, nx = self.mask.shape
        d = self.dx_m * 1e3
        return self.x0_mm + (np.arange(nx) + 0.5) * d, self.y0_mm + (np.arange(ny) + 0.5) * d


def uniform_plate(nx: int, ny: int, dx_mm: float, sheet_w_per_k: float) -> Plate:
    """A rectangular plate of uniform sheet conductance (W/K per square): the closed-form test case."""
    mask = np.ones((ny, nx), bool)
    return Plate(dx_mm * 1e-3, 0.0, 0.0, mask, np.full((ny, nx - 1), sheet_w_per_k), np.full((ny - 1, nx), sheet_w_per_k), {})


def rasterize(outline, fills: dict, thickness_m: dict, k_cu: float, dx_mm: float = DX_MM) -> Plate:
    """Grid the outline; each cell carries copper on layer l when its centre lies inside a fill of that layer."""
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    x0, y0 = min(xs), min(ys)
    nx, ny = int(math.ceil((max(xs) - x0) / dx_mm)), int(math.ceil((max(ys) - y0) / dx_mm))
    cx = x0 + (np.arange(nx) + 0.5) * dx_mm
    cy = y0 + (np.arange(ny) + 0.5) * dx_mm
    X, Y = np.meshgrid(cx, cy)
    pts = np.column_stack([X.ravel(), Y.ravel()])
    mask = MPath(np.asarray(outline)).contains_points(pts).reshape(ny, nx)
    gx = np.zeros((ny, nx - 1))
    gy = np.zeros((ny - 1, nx))
    cover = {}
    for layer, t in thickness_m.items():
        cu = np.zeros(ny * nx, bool)
        for poly in fills.get(layer, []):
            a = np.asarray(poly)
            box = (pts[:, 0] >= a[:, 0].min()) & (pts[:, 0] <= a[:, 0].max()) & (pts[:, 1] >= a[:, 1].min()) & (pts[:, 1] <= a[:, 1].max())
            idx = np.flatnonzero(box & ~cu)
            if idx.size:
                cu[idx] |= MPath(a).contains_points(pts[idx])
        cu = cu.reshape(ny, nx) & mask
        cover[layer] = float(cu.sum() / mask.sum())
        gx += k_cu * t * (cu[:, 1:] & cu[:, :-1])
        gy += k_cu * t * (cu[1:, :] & cu[:-1, :])
    return Plate(dx_mm * 1e-3, x0, y0, mask, gx, gy, cover)


def _apply(p: Plate, H: np.ndarray, th: np.ndarray) -> np.ndarray:
    out = H * th
    fx = p.gx * (th[:, :-1] - th[:, 1:])
    out[:, :-1] += fx
    out[:, 1:] -= fx
    fy = p.gy * (th[:-1, :] - th[1:, :])
    out[:-1, :] += fy
    out[1:, :] -= fy
    return out


def _cg(p: Plate, H: np.ndarray, q: np.ndarray, x0: np.ndarray | None, tol: float = 1e-10, max_iter: int = 200000):
    diag = H.copy()
    diag[:, :-1] += p.gx
    diag[:, 1:] += p.gx
    diag[:-1, :] += p.gy
    diag[1:, :] += p.gy
    x = np.zeros_like(q) if x0 is None else x0.copy()
    r = q - _apply(p, H, x)
    z = r / diag
    d = z.copy()
    rz = float((r * z).sum())
    qn = float(np.sqrt((q * q).sum())) or 1.0
    for it in range(1, max_iter + 1):
        Ad = _apply(p, H, d)
        a = rz / float((d * Ad).sum())
        x += a * d
        r -= a * Ad
        if math.sqrt(float((r * r).sum())) <= tol * qn:
            return x, it
        z = r / diag
        rz_new = float((r * z).sum())
        d = z + (rz_new / rz) * d
        rz = rz_new
    raise RuntimeError(f"plate CG did not converge in {max_iter} iterations")


def solve(p: Plate, q_w: np.ndarray, h_w_m2k: float, t_amb_c: float, emissivity: float = 0.0, tol_k: float = 1e-4) -> dict:
    """Temperature (degC) of every cell for the heat map `q_w` (W per cell), film coefficient h per face, ambient.

    Radiation (both faces, to surroundings at ambient) is iterated until no cell moves more than `tol_k`. Returns the
    map, the rise statistics and the heat balance (in, convection out, radiation out)."""
    q = np.where(p.mask, q_w, 0.0)
    ta = t_amb_c + KELVIN
    th, it_total, sweeps = None, 0, 0
    h_tan = np.zeros_like(q)      # Newton: radiation linearised on its tangent at the last iterate
    rhs = q
    while True:
        H = np.where(p.mask, 2 * p.da_m2 * (h_w_m2k + h_tan), 1.0)
        th_new, it = _cg(p, H, rhs, th)
        it_total += it
        sweeps += 1
        moved = math.inf if th is None else float(np.abs(th_new - th).max())
        th = th_new
        if emissivity == 0.0 or moved < tol_k:
            break
        t = th + ta
        h_tan = np.where(p.mask, 4 * emissivity * SIGMA_SB * t**3, 0.0)
        q_rad = np.where(p.mask, emissivity * SIGMA_SB * (t**4 - ta**4), 0.0)
        rhs = q + 2 * p.da_m2 * (h_tan * th - q_rad)
        if sweeps > 50:
            raise RuntimeError("radiation iteration did not converge")
    t = th + ta
    conv = float((2 * p.da_m2 * h_w_m2k * th)[p.mask].sum())
    rad = float((2 * p.da_m2 * emissivity * SIGMA_SB * (t**4 - ta**4))[p.mask].sum())
    rise = th[p.mask]
    return {"T": np.where(p.mask, th + t_amb_c, np.nan), "t_amb_c": t_amb_c, "h_w_m2k": h_w_m2k, "emissivity": emissivity,
            "mean_rise_k": float(rise.mean()), "max_rise_k": float(rise.max()), "q_in_w": float(q.sum()),
            "conv_out_w": conv, "rad_out_w": rad, "cg_iterations": it_total, "sweeps": sweeps}


def footprint_cells(p: Plate, pads: dict, parts: dict) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Cells under each placed part's pad bounding box (the nearest board cell if the box holds no centre)."""
    cx, cy = p.centres()
    live = p.mask & (p.conductance() > 0)       # cells joined to a neighbour through copper on some layer
    out = {}
    for ref, r in parts.items():
        if not r["placed"] or r["heat"] == "non_part":
            continue
        box = pads.get(ref)
        if box is None:
            box = (r["x_mm"], r["y_mm"], r["x_mm"], r["y_mm"])
        jj = np.flatnonzero((cx >= box[0]) & (cx <= box[2]))
        ii = np.flatnonzero((cy >= box[1]) & (cy <= box[3]))
        I, J = np.meshgrid(ii, jj, indexing="ij")
        I, J = I.ravel(), J.ravel()
        keep = live[I, J] if I.size else np.array([], bool)
        I, J = I[keep], J[keep]
        if I.size == 0:
            mx, my = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            Iall, Jall = np.nonzero(live)
            k = int(np.argmin((cx[Jall] - mx) ** 2 + (cy[Iall] - my) ** 2))
            I, J = Iall[k:k + 1], Jall[k:k + 1]
        out[ref] = (I, J)
    return out


def heat_map(p: Plate, parts: dict, cells: dict, case: str) -> tuple[np.ndarray, dict]:
    """Watts per cell for dissipation case `typ` or `max`, with the bookkeeping of what was placed where."""
    q = np.zeros(p.mask.shape)
    key = {"typ": "typ_w", "max": "max_w"}[case]
    placed_w, spread_w, spread, missing = 0.0, 0.0, [], []
    for ref, r in parts.items():
        w = r.get(key)
        if w is None:
            if r["heat"] in ("flagged_no_row", "flagged_unknown"):
                missing.append(ref)
            continue
        if ref in cells:
            I, J = cells[ref]
            np.add.at(q, (I, J), w / I.size)
            placed_w += w
        elif w:
            spread_w += w
            spread.append(ref)
    live = p.mask & (p.conductance() > 0)
    q += np.where(live, spread_w / live.sum(), 0.0)
    return q, {"placed_w": placed_w, "spread_w": spread_w, "spread_refs": sorted(spread), "no_dissipation_refs": sorted(missing),
               "total_w": placed_w + spread_w}


def local_temperatures(sol: dict, cells: dict) -> dict[str, float]:
    T = sol["T"]
    return {ref: float(T[I, J].mean()) for ref, (I, J) in cells.items()}


def case_key(cooling: str, diss: str, amb: str, rad: str) -> str:
    return f"{cooling}/{diss}/{amb}/{rad}"


def run(inp: dict, plate: Plate, pads: dict) -> dict:
    """Every case: cooling (still, vented) x dissipation (typ, max) x the five ambients x radiation (none, black).

    Returns the case table (heat balance and rises), the local temperature of every placed part per case, the hot-spot
    maps of the 70 C cases for the cards, and the excluded parts with their reason."""
    parts = inp["parts"]
    cells = footprint_cells(plate, pads, parts)
    cases, local, maps, books = [], {ref: {} for ref in cells}, {}, {}
    for diss in ("typ", "max"):
        q, book = heat_map(plate, parts, cells, diss)
        books[diss] = book
        for cooling in ("still", "vented"):
            h = inp["film"][cooling]["h_w_m2k"]
            base = None
            for rad, eps in EMISSIVITY.items():
                for amb, a in inp["ambient"].items():
                    if eps == 0.0 and base is not None:     # convection only is linear: the rise does not move with ambient
                        sol = {**base, "T": base["T"] - base["t_amb_c"] + a["t_c"], "t_amb_c": a["t_c"]}
                    else:
                        sol = solve(plate, q, h, a["t_c"], eps)
                        if eps == 0.0:
                            base = sol
                    k = case_key(cooling, diss, amb, rad)
                    t_loc = local_temperatures(sol, cells)
                    for ref, t in t_loc.items():
                        local[ref][k] = t
                    cases.append({"key": k, "cooling": cooling, "h_w_m2k": h, "dissipation": diss, "ambient": amb,
                                  "t_amb_c": a["t_c"], "radiation": rad, "emissivity": eps,
                                  "q_in_w": sol["q_in_w"], "conv_out_w": sol["conv_out_w"], "rad_out_w": sol["rad_out_w"],
                                  "mean_rise_k": sol["mean_rise_k"], "max_rise_k": sol["max_rise_k"],
                                  "hottest_part": max(t_loc, key=t_loc.get), "hottest_local_c": max(t_loc.values())})
                    if amb == "req_max":
                        maps[k] = sol["T"]
    excluded = {ref: ("layout object, not a component" if r["heat"] == "non_part" else r["position_flag"])
                for ref, r in parts.items() if ref not in cells}
    return {"cases": cases, "local": local, "maps": maps, "balance": books, "excluded": excluded,
            "area_m2": plate.area_m2, "cover": plate.cover, "cells": {r: int(c[0].size) for r, c in cells.items()}}


def closed_form_mean_rise(total_w: float, area_m2: float, h_w_m2k: float) -> float:
    """Board-average rise with convection only from both faces: the heat balance alone, P / (2 h A)."""
    return total_w / (2 * h_w_m2k * area_m2)


# ---- the theta JA split (applied by Step 4) and the film coefficient each limit needs ------------------------------

def split(pkg_row: dict) -> dict:
    """Package term to add on top of T_local, with its basis and the bracket when only theta JA is known."""
    if pkg_row.get("tj_equals_local_by_sheet"):
        return {"term": 0.0, "lower": 0.0, "basis": "sheet: Tj = TA (no package term)"}
    pt = pkg_row.get("package_term")
    if pt:
        return {"term": pt["c_per_w"], "lower": pt["c_per_w"], "basis": pt["basis"]}
    ja = pkg_row.get("theta_ja")
    if ja:
        return {"term": ja["c_per_w"], "lower": 0.0,
                "basis": "theta_ja upper bound (JEDEC board term counted again); lower bound 0"}
    return {"term": None, "lower": None, "basis": "no thermal resistance in the sheet: flagged"}


def limits_for_h(inp: dict, pk_rows: dict, table) -> list[dict]:
    """Each part limit a film coefficient can meet: junction limits (local + P * package term) and the operating or
    ambient range of sheets that give only that (local temperature). Rating limits of passives are Step 5's."""
    out = []
    for ref, row in sorted(pk_rows.items()):
        part = inp["parts"][ref]
        if not part["placed"]:
            continue
        sp = split(row)
        if row["tj_limit"] and sp["term"] is not None:
            out.append({"ref": ref, "limit_c": row["tj_limit"]["c"], "kind": f"junction ({row['tj_limit']['kind']})",
                        "term_c_per_w": sp["term"], "basis": sp["basis"]})
        elif row["mpn"] in AMBIENT_LIMITS:
            out.append({"ref": ref, "limit_c": table.lookup(AMBIENT_LIMITS[row["mpn"]]), "kind": "local (operating range)",
                        "term_c_per_w": 0.0, "basis": "sheet gives only an operating or ambient range"})
    return out


def h_grid(lo: float = 2.0, hi: float = 20000.0, per_decade: int = 12) -> np.ndarray:
    n = int(round(math.log10(hi / lo) * per_decade)) + 1
    return np.logspace(math.log10(lo), math.log10(hi), n)


def h_needed(inp: dict, plate: Plate, pads: dict, limits: list[dict], t_amb_c: float, diss: str,
             hs: np.ndarray | None = None) -> dict[str, dict]:
    """Smallest film coefficient per face (convection only) at which each limit holds at ambient `t_amb_c`.

    T_local - T_a does not depend on the ambient with convection only, so one solve per h serves every part. The
    crossing is interpolated in log h between grid points; `None` with a reason when no film coefficient can do it
    (the package term alone passes the limit) or the grid's top is not enough."""
    hs = h_grid() if hs is None else hs
    parts = inp["parts"]
    cells = footprint_cells(plate, pads, parts)
    q, _ = heat_map(plate, parts, cells, diss)
    key = {"typ": "typ_w", "max": "max_w"}[diss]
    rises = []
    for h in hs:
        sol = solve(plate, q, float(h), 0.0)
        rises.append(local_temperatures(sol, cells))
    out = {}
    for lim in limits:
        ref = lim["ref"]
        w = parts[ref].get(key) or 0.0
        room = lim["limit_c"] - t_amb_c - w * lim["term_c_per_w"]
        r = np.array([x[ref] for x in rises])
        res = {**lim, "p_w": w, "room_k": room, "h_w_m2k": None, "reason": None}
        if room <= 0:
            res["reason"] = "not reachable by air: the package term alone uses the limit's whole room"
        elif r[-1] > room:
            res["reason"] = f"not reached at h = {hs[-1]:.0f} W/m2K"
        elif r[0] <= room:
            res["h_w_m2k"] = float(hs[0])
            res["reason"] = f"met at the grid's lowest h ({hs[0]:.0f} W/m2K) or less"
        else:
            k = int(np.argmax(r <= room))
            f = (math.log(r[k - 1]) - math.log(room)) / (math.log(r[k - 1]) - math.log(r[k]))
            res["h_w_m2k"] = float(math.exp(math.log(hs[k - 1]) + f * (math.log(hs[k]) - math.log(hs[k - 1]))))
        out[ref] = res
    return out


def from_inputs(inp: dict, geom, stackup: dict, dx_mm: float = DX_MM) -> Plate:
    """The plate of this board: outline and fills from the board file, layer thickness and copper from the stackup."""
    by_name = {c["name"]: c["thickness_m"] for c in inp["copper"]}
    thickness = {layer: by_name[LAYER_MAP[layer]] for layer in geom.copper_layers}
    k = copper_k(float(stackup["copper"]["conductivity_s_per_m"]))
    return rasterize(geom.outline, geom.fills, thickness, k, dx_mm)
