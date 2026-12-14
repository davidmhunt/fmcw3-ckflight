#!/usr/bin/env python3
"""ana-03 audit survey: the coupler Z1 by a second method beside the openEMS run (coupler_sim.py).

Two parts, numpy only:

1. A 2D quasi-static field solve of the coupled section's cross-section (finite differences by box integration on a
   graded grid, solved by preconditioned conjugate gradients): two 0.17 mm strips 0.14 mm apart on 0.0994 mm of prepreg
   (Er 4.1, JLC06161H-3313, the constants of coupler_sim.py) over the L2 plane, inside a grounded box. The even- and
   odd-mode capacitances with and without the dielectric give Z0e, Z0o and the two effective permittivities. Variants:
   copper 0 (one grid cell, 2.5 um) or 35 um thick, and the F.Cu ground pour absent or at 0.16 mm from the outer edge of
   each strip (the nearest pour of data/coupler_geometry.json, taken along the whole length: a bound, the board has it at
   one end only). The anchor: one 0.17 mm strip alone, against analysis 18's 47.14 ohm (JLC calculator, 35 um copper).
2. A coupled-line circuit model of the 8.17 mm section (even/odd mode lines in 50 ohm ports, both mode velocities, the
   line loss of analysis 18): (a) with the 2D values, the independent second method; (b) with Z0e, Z0o, Ere, Ero fitted
   to the openEMS magnitudes of the `bare` case over 5.0 to 6.5 GHz (Nelder-Mead), the 4-port with phases that the
   survey's network cascade (survey_cascade.py) uses for Z1. openEMS gives only |S| of column 1; the fit restores phases.

    ./run uv run python analysis/33_rf_chain/coupler_lines.py [--check] [--show] [--set NAME=VALUE]

Writes sim/coupler_lines.json. `--check` recomputes and compares with the committed file, writing nothing; `--show`
prints the result table without writing. `--set` moves an input for one run, written to build/whatif/ (tools/whatif.py):
a row of data/corners.yaml (`z1_copper_mm`, `z1_mesh_db`; `ROW.lo=` / `ROW.hi=` its ends) or the cross-section's
`gap_mm`, `w_mm`, `h_mm`, `er`. The survey cascade reads the committed file, so a what-if here reaches it only
when this file is rewritten.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__, extra=(("ROW", "a row of data/corners.yaml (z1_copper_mm, z1_mesh_db)"),
                             ("gap_mm, w_mm, h_mm, er", "the cross-section")))

import numpy as np  # noqa: E402
import yaml  # noqa: E402

OUT = whatif.data_dir(HERE) / "sim" / "coupler_lines.json"
CORNERS = yaml.safe_load((HERE / "data" / "corners.yaml").read_text())["factors"]
USED = set()


def K(name: str, end: str = "typ") -> float:
    """A value of the corner table; `--set name=V` (typ) or `name.lo=V` moves it."""
    USED.add(name)
    v = whatif.get(name if end == "typ" else f"{name}.{end}")
    return float(v) if v is not None else float(CORNERS[name][end])


SIM = HERE / "data" / "coupler_sim.json"
GEOM = HERE / "data" / "coupler_geometry.json"
C0 = 299792458.0
EPS0 = 8.8541878128e-12

H_MM = whatif.number("h_mm", 0.0994)     # prepreg 3313 of JLC06161H-3313 (coupler_sim.py, analysis/18_impedance/sim_common.py)
ER = whatif.number("er", 4.1)
W_MM = whatif.number("w_mm", 0.17)       # strip width: the through line 0.169 mm and the coupled strip 0.17 mm (data/coupler_geometry.json polys_fcu)
GAP_MM = whatif.number("gap_mm", 0.14)   # edge to edge over the coupled length (y -0.2 to -0.06)
LEN_MM = 8.17            # coupled length (README, coupler_sim.py)
POUR_MM = 0.16           # nearest F.Cu ground to the coupler copper (data/coupler_geometry.json fcu_ground_nearest_mm)
CU_MM = K("z1_copper_mm", "hi")          # 1 oz outer copper of JLC06161H-3313 (corner row z1_copper_mm; lo 0 the thin variants)
CU_THIN_MM = K("z1_copper_mm", "lo")
LOSS_DB_PER_MM = 0.0274  # coupler.json line_loss.db_per_mm (analysis 18, 0.17 mm F.Cu microstrip)
Z0 = 50.0
FIT_BAND_HZ = (5.0e9, 6.5e9)
SWEEP_HZ = [5.4e9 + k * 0.05e9 for k in range(13)]     # 5.40 to 6.00 GHz, the survey band
ANCHOR_SINGLE_OHM = 47.14  # analysis/18_impedance/data/impedance_2rx.csv z_jlc_ohm of the 0.17 mm F.Cu microstrip rows
RECORD = "cu35"           # the openEMS case of record (coupler_sim.py, 35 um copper; controller decision of the audit)
POUR_CASE = "cu35_pour"   # the same with the F.Cu pour and vias as drawn (reported, not taken: see record_5p8)
MESH_DB = K("z1_mesh_db", "hi")   # coupler.json uncertainty.mesh_spread_coupling_db_5p8 (corner row z1_mesh_db)


# ---------------------------------------------------------------------------------------------- 2D quasi-static solve
def _axis(breaks, fine):
    """Grid lines through every break point, each interval cut into equal steps no longer than fine(a, b)."""
    pts = sorted(set(round(b, 7) for b in breaks))
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        step = fine(a, b)
        n = max(1, int(math.ceil((b - a) / step - 1e-9)))
        out += [a + (b - a) * k / n for k in range(1, n + 1)]
    return np.array(out)


def cross_section(n_strips: int, t_mm: float, pour: bool):
    """Grid, permittivity per cell and the conductor masks (strip ids 1, 2; ground 0 at the walls, the plane and the pour)."""
    t = max(t_mm, 0.0025)
    X, Y = 2.0, 1.4
    if n_strips == 2:
        strips = [(-GAP_MM / 2 - W_MM, -GAP_MM / 2), (GAP_MM / 2, GAP_MM / 2 + W_MM)]
    else:
        strips = [(-W_MM / 2, W_MM / 2)]
    xb = [-X, X, -0.9, 0.9] + [e for s in strips for e in s]
    pours = []
    if pour:
        pours = [(-X, strips[0][0] - POUR_MM), (strips[-1][1] + POUR_MM, X)]
        xb += [p[1] for p in pours[:1]] + [p[0] for p in pours[1:]]
    xs = _axis(xb, lambda a, b: 0.005 if max(abs(a), abs(b)) <= 0.9 + 1e-9 else 0.05)
    yb = [0.0, H_MM, H_MM + t, H_MM + t + 0.15, Y]
    ys = _axis(yb, lambda a, b: 0.0025 if b <= H_MM + t + 1e-9 else (0.005 if b <= H_MM + t + 0.15 + 1e-9 else 0.05))
    nx, ny = len(xs), len(ys)
    eps = np.ones((nx - 1, ny - 1))
    yc = (ys[:-1] + ys[1:]) / 2
    eps[:, yc < H_MM] = ER
    cond = np.full((nx, ny), -1, dtype=int)          # -1 free, 0 ground, k strip k
    cond[0, :] = cond[-1, :] = 0
    cond[:, 0] = cond[:, -1] = 0
    iy = (ys >= H_MM - 1e-9) & (ys <= H_MM + t + 1e-9)
    for k, (a, b) in enumerate(strips, start=1):
        ix = (xs >= a - 1e-9) & (xs <= b + 1e-9)
        cond[np.ix_(ix, iy)] = k
    for a, b in pours:
        ix = (xs >= a - 1e-9) & (xs <= b + 1e-9)
        cond[np.ix_(ix, iy)] = 0
    return xs, ys, eps, cond


def _coeffs(xs, ys, eps):
    hx, hy = np.diff(xs), np.diff(ys)
    nx, ny = len(xs), len(ys)
    gx = np.zeros((nx - 1, ny))      # edge (i,j)-(i+1,j)
    e_lo = np.zeros((nx - 1, ny)); e_lo[:, 1:] = eps * hy[None, :] / 2      # cell below the edge
    e_hi = np.zeros((nx - 1, ny)); e_hi[:, :-1] = eps * hy[None, :] / 2     # cell above
    gx = (e_lo + e_hi) / hx[:, None]
    gy = np.zeros((nx, ny - 1))
    e_l = np.zeros((nx, ny - 1)); e_l[1:, :] = eps * hx[:, None] / 2
    e_r = np.zeros((nx, ny - 1)); e_r[:-1, :] = eps * hx[:, None] / 2
    gy = (e_l + e_r) / hy[None, :]
    return gx, gy


def _lap(phi, gx, gy):
    out = np.zeros_like(phi)
    fx = gx * (phi[1:, :] - phi[:-1, :])
    fy = gy * (phi[:, 1:] - phi[:, :-1])
    out[:-1, :] -= fx; out[1:, :] += fx
    out[:, :-1] -= fy; out[:, 1:] += fy
    return -out      # positive definite on the free nodes


def solve_energy(xs, ys, eps, cond, volts: dict, tol=1e-10, maxit=20000) -> float:
    """Electrostatic energy per unit length / eps0 with strip k at volts[k] (ground 0)."""
    gx, gy = _coeffs(xs, ys, eps)
    free = cond < 0
    fixed = np.zeros(cond.shape)
    for k, v in volts.items():
        fixed[cond == k] = v
    b = -_lap(fixed, gx, gy)
    b[~free] = 0.0
    diag = np.zeros(cond.shape)
    diag[:-1, :] += gx; diag[1:, :] += gx; diag[:, :-1] += gy; diag[:, 1:] += gy
    diag[~free] = 1.0
    x = np.zeros(cond.shape)
    r = b.copy()
    z = r / diag
    p = z.copy()
    rz = float((r * z).sum())
    nb = math.sqrt(float((b * b).sum()))
    for _ in range(maxit):
        ap = _lap(p, gx, gy); ap[~free] = 0.0
        a = rz / float((p * ap).sum())
        x += a * p
        r -= a * ap
        if math.sqrt(float((r * r).sum())) < tol * nb:
            break
        z = r / diag
        rz2 = float((r * z).sum())
        p = z + (rz2 / rz) * p
        rz = rz2
    phi = x + fixed
    w = 0.5 * (float((gx * np.diff(phi, axis=0) ** 2).sum()) + float((gy * np.diff(phi, axis=1) ** 2).sum()))
    return w


def modes(t_mm: float, pour: bool) -> dict:
    """Z0e, Z0o, Ere, Ero of the coupled pair (per line) from four solves (even/odd, dielectric/air)."""
    xs, ys, eps, cond = cross_section(2, t_mm, pour)
    air = np.ones_like(eps)
    out = {}
    for name, v in (("even", {1: 1.0, 2: 1.0}), ("odd", {1: 1.0, 2: -1.0})):
        c = solve_energy(xs, ys, eps, cond, v) * EPS0          # C per line = W / V^2 (two lines at |V| = 1)
        ca = solve_energy(xs, ys, air, cond, v) * EPS0
        out[name] = {"z_ohm": 1.0 / (C0 * math.sqrt(c * ca)), "er_eff": c / ca}
    return {"z0e_ohm": out["even"]["z_ohm"], "z0o_ohm": out["odd"]["z_ohm"], "ere": out["even"]["er_eff"],
            "ero": out["odd"]["er_eff"], "grid_nodes": int(cond.size)}


def single(t_mm: float) -> dict:
    xs, ys, eps, cond = cross_section(1, t_mm, False)
    c = 2 * solve_energy(xs, ys, eps, cond, {1: 1.0}) * EPS0       # W = C V^2 / 2
    ca = 2 * solve_energy(xs, ys, np.ones_like(eps), cond, {1: 1.0}) * EPS0
    return {"z_ohm": 1.0 / (C0 * math.sqrt(c * ca)), "er_eff": c / ca}


# ---------------------------------------------------------------------------------------------- coupled-line circuit
def line_s(z, er, f, length_m=LEN_MM * 1e-3, loss_db_per_mm=LOSS_DB_PER_MM, z0=Z0):
    a = loss_db_per_mm * 1e3 / (20 / math.log(10))
    g = (a + 1j * 2 * math.pi * f * math.sqrt(er) / C0) * length_m
    d = 2 * z * z0 * np.cosh(g) + (z * z + z0 * z0) * np.sinh(g)
    return (z * z - z0 * z0) * np.sinh(g) / d, 2 * z * z0 / d


def coupler_s(p: dict, f: float, loss=True) -> np.ndarray:
    """4-port S (ports 1 input, 2 through, 3 coupled, 4 isolated; 1 and 3 at the same end) of the symmetric coupled
    section from its even and odd mode lines."""
    lpm = LOSS_DB_PER_MM if loss else 0.0
    s11e, s21e = line_s(p["z0e_ohm"], p["ere"], f, loss_db_per_mm=lpm)
    s11o, s21o = line_s(p["z0o_ohm"], p["ero"], f, loss_db_per_mm=lpm)
    a, t, c, i = (s11e + s11o) / 2, (s21e + s21o) / 2, (s11e - s11o) / 2, (s21e - s21o) / 2
    return np.array([[a, t, c, i], [t, a, i, c], [c, i, a, t], [i, c, t, a]], dtype=complex)


def figures(p: dict, f: float, loss=True) -> dict:
    s = coupler_s(p, f, loss)
    db = lambda x: -20 * math.log10(max(abs(x), 1e-12))   # noqa: E731
    return {"coupling_db": db(s[2, 0]), "isolation_db": db(s[3, 0]), "directivity_db": db(s[3, 0]) - db(s[2, 0]),
            "through_loss_db": db(s[1, 0]), "return_loss_db": db(s[0, 0])}


def _nelder_mead(fun, x0, step, iters=600):
    n = len(x0)
    pts = [np.array(x0, float)] + [np.array(x0, float) + np.eye(n)[k] * step[k] for k in range(n)]
    vals = [fun(x) for x in pts]
    for _ in range(iters):
        order = np.argsort(vals); pts = [pts[k] for k in order]; vals = [vals[k] for k in order]
        c = sum(pts[:-1]) / n
        xr = c + (c - pts[-1]); fr = fun(xr)
        if fr < vals[0]:
            xe = c + 2 * (c - pts[-1]); fe = fun(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c); fc = fun(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0]] + [pts[0] + 0.5 * (q - pts[0]) for q in pts[1:]]
                vals = [vals[0]] + [fun(q) for q in pts[1:]]
    k = int(np.argmin(vals))
    return pts[k], vals[k]


def fit_openems(start: dict, case: str = "bare") -> dict:
    d = json.loads(SIM.read_text())["cases"][case]
    fs = [f for f in d["f_hz"] if FIT_BAND_HZ[0] - 1 <= f <= FIT_BAND_HZ[1] + 1]
    idx = [d["f_hz"].index(f) for f in fs]
    tgt = {k: [d["db"][k][i] for i in idx] for k in ("s11", "s21", "s31", "s41")}
    w = {"s11": 0.1, "s21": 10.0, "s31": 1.0, "s41": 1.0}

    def unpack(x):
        return {"z0e_ohm": x[0], "z0o_ohm": x[1], "ere": x[2], "ero": x[3]}

    def cost(x):
        if x[1] <= 5 or x[0] <= x[1] or x[2] < 1 or x[3] < 1:
            return 1e9
        p = unpack(x)
        e = 0.0
        for j, f in enumerate(fs):
            s = coupler_s(p, f, loss=False)
            for k, (r, c) in (("s11", (0, 0)), ("s21", (1, 0)), ("s31", (2, 0)), ("s41", (3, 0))):
                e += w[k] * (20 * math.log10(max(abs(s[r, c]), 1e-12)) - tgt[k][j]) ** 2
        return e / len(fs)
    x0 = [start["z0e_ohm"], start["z0o_ohm"], start["ere"], start["ero"]]
    x, v = _nelder_mead(cost, x0, [3.0, 3.0, 0.2, 0.2])
    x, v = _nelder_mead(cost, x, [1.0, 1.0, 0.05, 0.05])
    p = unpack([float(round(y, 4)) for y in x])
    worst = {}
    for k, row in (("s21", 1), ("s31", 2), ("s41", 3)):
        worst[k] = max(abs(20 * math.log10(abs(coupler_s(p, f, loss=False)[row, 0])) - tgt[k][j]) for j, f in enumerate(fs))
    return {**p, "rms_cost": float(v), "worst_residual_db": {k: round(x, 3) for k, x in worst.items()},
            "band_hz": list(FIT_BAND_HZ), "points": len(fs)}


def openems_spot(f: float, case: str = "bare") -> dict:
    d = json.loads(SIM.read_text())["cases"][case]
    fh = d["f_hz"]
    g = lambda k: float(np.interp(f, fh, d["db"][k]))      # noqa: E731
    return {"coupling_db": -g("s31"), "isolation_db": -g("s41"), "directivity_db": g("s31") - g("s41"),
            "through_loss_lossless_db": -g("s21"), "return_loss_db": -g("s11")}


def compute() -> dict:
    geom = json.loads(GEOM.read_text())
    assert abs(geom["fcu_ground_nearest_mm"] - POUR_MM) < 1e-9, "the pour distance of the board changed"
    variants = {}
    for name, t, pour in (("thin_nopour", CU_THIN_MM, False), ("cu35_nopour", CU_MM, False),
                          ("thin_pour", CU_THIN_MM, True), ("cu35_pour", CU_MM, True)):
        m = modes(t, pour)
        m = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}
        spots = {f"{f / 1e9:.2f}": {k: round(v, 3) for k, v in figures(m, f).items()} for f in SWEEP_HZ}
        variants[name] = {"copper_mm": t, "pour_at_mm": POUR_MM if pour else None, **m, "sweep": spots}
    single_ = {"thin": {k: round(v, 3) for k, v in single(CU_THIN_MM).items()},
               "cu35": {k: round(v, 3) for k, v in single(CU_MM).items()}}
    fit = fit_openems(variants["thin_nopour"])
    fit_sweep = {f"{f / 1e9:.2f}": {k: round(v, 3) for k, v in figures(fit, f).items()} for f in SWEEP_HZ}
    ems = {f"{f / 1e9:.2f}": {k: round(v, 3) for k, v in openems_spot(f).items()} for f in SWEEP_HZ}
    # the openEMS run of record (ana-03 audit): 35 um copper; the fit gives the cascade its 4-port with phases
    rec = fit_openems(variants["cu35_nopour"], RECORD)
    rec_sweep = {f"{f / 1e9:.2f}": {k: round(v, 3) for k, v in figures(rec, f).items()} for f in SWEEP_HZ}
    ems_rec = {c: {f"{f / 1e9:.2f}": {k: round(v, 3) for k, v in openems_spot(f, c).items()} for f in SWEEP_HZ}
               for c in (RECORD, POUR_CASE)}
    c58 = lambda v: v["sweep"]["5.80"]["coupling_db"]       # noqa: E731
    base = variants["thin_nopour"]
    sens = {
        "pour_coupling_db": round(c58(variants["thin_pour"]) - c58(base), 3),
        "copper_coupling_db": round(c58(variants["cu35_nopour"]) - c58(base), 3),
        "both_coupling_db": round(c58(variants["cu35_pour"]) - c58(base), 3),
        "pour_directivity_db": round(variants["thin_pour"]["sweep"]["5.80"]["directivity_db"] - base["sweep"]["5.80"]["directivity_db"], 3),
        "copper_directivity_db": round(variants["cu35_nopour"]["sweep"]["5.80"]["directivity_db"] - base["sweep"]["5.80"]["directivity_db"], 3),
    }
    cpl_2d = c58(base) - LOSS_DB_PER_MM * 0   # the circuit figures include the line loss of both modes
    return {
        "what": "Z1 by a second method: 2D quasi-static even/odd solve of the cross-section and a coupled-line circuit model; "
                "the openEMS-fitted model is the 4-port the survey cascade uses",
        "geometry": {"h_mm": H_MM, "er": ER, "w_mm": W_MM, "gap_mm": GAP_MM, "length_mm": LEN_MM, "pour_mm": POUR_MM,
                     "copper_mm": CU_MM, "loss_db_per_mm": LOSS_DB_PER_MM},
        "anchor_single_line": {"model": single_, "analysis18_ohm": ANCHOR_SINGLE_OHM},
        "variants": variants,
        "openems_bare": ems,
        "fit_openems": {**fit, "sweep": fit_sweep},
        "openems_record_case": RECORD,
        "openems_cu35": ems_rec[RECORD], "openems_cu35_pour": ems_rec[POUR_CASE],
        "fit_record": {**rec, "sweep": rec_sweep},
        "record_5p8": {
            "coupling_db": ems_rec[RECORD]["5.80"]["coupling_db"],
            "coupling_band_db": [min(v["coupling_db"] for k, v in ems_rec[RECORD].items() if 5.6 <= float(k) <= 5.9),
                                 max(v["coupling_db"] for k, v in ems_rec[RECORD].items() if 5.6 <= float(k) <= 5.9)],
            "directivity_db": ems_rec[RECORD]["5.80"]["directivity_db"],
            "through_loss_lossless_db": ems_rec[RECORD]["5.80"]["through_loss_lossless_db"],
            "second_method_coupling_db": variants["cu35_nopour"]["sweep"]["5.80"]["coupling_db"],
            "second_method_minus_openems_db": round(variants["cu35_nopour"]["sweep"]["5.80"]["coupling_db"]
                                                    - ems_rec[RECORD]["5.80"]["coupling_db"], 3),
            "copper_effect_openems_db": round(ems_rec[RECORD]["5.80"]["coupling_db"] - ems["5.80"]["coupling_db"], 3),
            "copper_effect_2d_db": sens["copper_coupling_db"],
            "pour_as_drawn_coupling_db": ems_rec[POUR_CASE]["5.80"]["coupling_db"],
            "pour_as_drawn_note": "openEMS with the F.Cu pour and its GND vias as drawn in the domain: the coupled port falls "
                                  "steeply with frequency (a resonance; the pour pieces are cut open at the domain wall, one "
                                  "held by a single via) while the through and isolated ports do not move; not taken as the "
                                  "coupling. The 2D solve with the pour along the whole length moves the coupling by "
                                  "pour_coupling_db. A network analyser on Z1 settles it",
            "uncertainty_db": {"mesh": MESH_DB, "pour_one_sided": sens["pour_coupling_db"]},
        },
        "sensitivity_5p8": sens,
        "factors_used": sorted(USED),
        "compare_5p8": {
            "openems_coupling_db": ems["5.80"]["coupling_db"],
            "second_method_coupling_db": base["sweep"]["5.80"]["coupling_db"],
            "second_method_minus_openems_db": round(base["sweep"]["5.80"]["coupling_db"] - ems["5.80"]["coupling_db"], 3),
            "openems_directivity_db": ems["5.80"]["directivity_db"],
            "second_method_directivity_db": base["sweep"]["5.80"]["directivity_db"],
            "note": "the second method includes the line loss (0.0274 dB/mm on both modes); openEMS is lossless: the loss "
                    "moves the coupling by under 0.1 dB",
        },
    }


def headlines(snap: dict) -> list:
    """(label, value, unit): the record at 5.8 GHz, the 2D solve of each variant and the openEMS fit."""
    r = snap["record_5p8"]
    rows = [("record_5p8.coupling_db (openEMS cu35)", r["coupling_db"], "dB"),
            ("record_5p8.second_method_coupling_db (2D, 35 um)", r["second_method_coupling_db"], "dB"),
            ("record_5p8.second_method_minus_openems_db", r["second_method_minus_openems_db"], "dB"),
            ("record_5p8.directivity_db (openEMS cu35)", r["directivity_db"], "dB"),
            ("record_5p8.uncertainty_db.mesh", r["uncertainty_db"]["mesh"], "dB"),
            ("record_5p8.uncertainty_db.pour_one_sided", r["uncertainty_db"]["pour_one_sided"], "dB"),
            ("anchor_single_line.model.cu35.z_ohm (analysis 18: 47.14)", snap["anchor_single_line"]["model"]["cu35"]["z_ohm"], "ohm")]
    for k, v in snap["variants"].items():
        rows += [(f"variants.{k}.z0e_ohm", v["z0e_ohm"], "ohm"), (f"variants.{k}.z0o_ohm", v["z0o_ohm"], "ohm"),
                 (f"variants.{k}.coupling_db at 5.8 GHz", v["sweep"]["5.80"]["coupling_db"], "dB"),
                 (f"variants.{k}.directivity_db at 5.8 GHz", v["sweep"]["5.80"]["directivity_db"], "dB")]
    rows += [(f"fit_record.{x}", snap["fit_record"][x], "ohm" if x.startswith("z0") else "") for x in ("z0e_ohm", "z0o_ohm", "ere", "ero")]
    return rows


def check(d: dict) -> None:
    assert set(d["factors_used"]) <= set(CORNERS), "a factor that is not a row of data/corners.yaml"
    assert d["record_5p8"]["coupling_db"] == d["openems_cu35"]["5.80"]["coupling_db"], "the record is not the openEMS run"


def main(argv=None) -> int:
    a = whatif.parser(__doc__, extra=(("ROW", "a row of data/corners.yaml (z1_copper_mm, z1_mesh_db)"),
                                      ("gap_mm, w_mm, h_mm, er", "the cross-section"))).parse_args(argv)
    return whatif.run(a, name="coupler_lines", here=HERE, build=compute, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)})


if __name__ == "__main__":
    raise SystemExit(main())
