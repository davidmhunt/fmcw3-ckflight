"""rx1-05 step 4: a SPICE diode model of the Nexperia BAT54C fitted to its data sheet (nexperia-bat54-datasheet).

The sheet gives no SPICE model (p.1 to p.9). The points are in bat54c_curves.csv (Table 7 limits, and Figures 1
to 3 read at 400 dpi from the PDF); this module fits Is, N, Rs to a forward curve and Cjo, Vj, M to Figure 3 and
states the fit error. Three models, the ends of the spread the simulation runs:
  typ    Fig. 1 curve (3), 25 C typical; capacitance Fig. 3
  weak   Table 7 VF max at 25 C (the highest forward voltage the sheet allows); capacitance scaled to the
         Table 7 Cd max (10 pF at VR 1 V)
  strong Fig. 1 curve (1), 125 C typical (the lowest forward voltage the sheet shows); capacitance Fig. 3
  t85    Fig. 1 curve (2), 85 C typical (4 points; used for the PDWN low level with the reverse current only)
The fitted diode runs at the simulator's 27 C: each curve is fitted as it is, with N absorbing the temperature
(an effective model of the diode at that curve's temperature). A SPICE diode's reverse current is about Is; it is
compared with Figure 2 (rev_*) as a check, not fitted.
Run as a script to print the fits: ./run --native python3 analysis/15_rx1_powerup/bat54c.py
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CURVES = HERE / "bat54c_curves.csv"
VT27 = 8.617333e-5 * 300.15          # thermal voltage at LTspice's default 27 C, V
CD_MAX_PF_1V = 10.0                  # Table 7 Cd max at VR 1 V (nexperia-bat54-datasheet p.3)
CAP_FIT_VMAX = 5.0                   # the pins sit between 0 V and 3V0: fit Figure 3 over VR 0 to 5 V


def read_curves(path: Path = CURVES) -> dict:
    """set name -> (x array, y array) from bat54c_curves.csv."""
    out: dict = {}
    for r in csv.DictReader(open(path)):
        out.setdefault(r["set"], ([], []))
        out[r["set"]][0].append(float(r["x"]))
        out[r["set"]][1].append(float(r["y"]))
    return {k: (np.array(x), np.array(y)) for k, (x, y) in out.items()}


def vf_model(i_a, is_a, n, rs):
    """Forward voltage of a SPICE diode at current i_a (A): N Vt ln(I/Is + 1) + I Rs."""
    i_a = np.asarray(i_a, float)
    return n * VT27 * np.log(i_a / is_a + 1.0) + i_a * rs


def fit_forward(v, i_ma):
    """Is, N, Rs that minimise the rms forward-voltage error over the points (v in V, i in mA). For each Is on a
    log grid, N Vt and Rs follow from linear least squares; the best Is is refined on a finer grid.
    Returns dict(Is, N, Rs, rms_mv, max_mv)."""
    v, i = np.asarray(v, float), np.asarray(i_ma, float) * 1e-3

    def solve(is_):
        a = np.column_stack([np.log(i / is_ + 1.0), i])
        coef, *_ = np.linalg.lstsq(a, v, rcond=None)
        nvt, rs = float(coef[0]), max(float(coef[1]), 0.0)
        if rs == 0.0:
            nvt = float(np.dot(a[:, 0], v) / np.dot(a[:, 0], a[:, 0]))
        e = a[:, 0] * nvt + i * rs - v
        return float(np.sqrt(np.mean(e ** 2))), nvt, rs, float(np.max(np.abs(e)))

    best = None
    for grid in (np.logspace(-12, -2, 401), None):
        if grid is None:
            c = math.log10(best[0])
            grid = np.logspace(c - 0.05, c + 0.05, 201)
        for is_ in grid:
            r = solve(is_)
            if best is None or r[0] < best[1][0]:
                best = (float(is_), r)
    is_, (rms, nvt, rs, mx) = best
    return {"Is": is_, "N": nvt / VT27, "Rs": rs, "rms_mv": rms * 1e3, "max_mv": mx * 1e3}


def cj_model(vr, cjo, vj, m):
    return cjo / (1.0 + np.asarray(vr, float) / vj) ** m


def fit_cap(vr, c_pf, vmax=CAP_FIT_VMAX):
    """Cjo (pF), Vj, M of C = Cjo / (1 + VR/Vj)^M fitted to the points with VR <= vmax (Cjo by least squares for
    each Vj, M on a grid). Returns dict(Cjo_pf, Vj, M, rms_pf, max_pf, max_pf_to_30v)."""
    vr, c = np.asarray(vr, float), np.asarray(c_pf, float)
    m_ = vr <= vmax
    best = None
    for vj in np.arange(0.05, 2.0001, 0.01):
        for mm in np.arange(0.1, 1.0001, 0.005):
            s = 1.0 / (1.0 + vr[m_] / vj) ** mm
            cjo = float(np.dot(s, c[m_]) / np.dot(s, s))
            e = cjo * s - c[m_]
            r = float(np.sqrt(np.mean(e ** 2)))
            if best is None or r < best[0]:
                best = (r, cjo, float(vj), float(mm), float(np.max(np.abs(e))))
    r, cjo, vj, mm, mx = best
    return {"Cjo_pf": cjo, "Vj": vj, "M": mm, "rms_pf": r, "max_pf": mx,
            "max_pf_to_30v": float(np.max(np.abs(cj_model(vr, cjo, vj, mm) - c)))}


def models(path: Path = CURVES) -> dict:
    """name -> dict(Is, N, Rs, Cjo_pf, Vj, M, fit errors, the data set used, checks)."""
    d = read_curves(path)
    cap = fit_cap(*d["cap_typ_25c"])
    out = {}
    for name, fset, rset in (("typ", "fwd_typ_25c", "rev_typ_25c"), ("weak", "fwd_max_25c", "rev_max_25c"),
                             ("strong", "fwd_typ_125c", "rev_typ_125c"), ("t85", "fwd_typ_85c", "rev_typ_85c")):
        f = fit_forward(*d[fset])
        cjo = cap["Cjo_pf"]
        if name == "weak":
            cjo = CD_MAX_PF_1V * (1.0 + 1.0 / cap["Vj"]) ** cap["M"]       # C(1 V) = 10 pF (Table 7 max)
        vr, ir = d[rset]
        out[name] = {**f, "Cjo_pf": cjo, "Vj": cap["Vj"], "M": cap["M"], "forward_set": fset,
                     "cap_rms_pf": cap["rms_pf"], "cap_max_pf": cap["max_pf"],
                     "reverse_check": {"set": rset, "vr_v": vr.tolist(), "ir_sheet_ua": ir.tolist(),
                                       "ir_model_ua": f["Is"] * 1e6}}
    return out


def spice_model(name: str, m: dict) -> str:
    return ".model %s D(Is=%.4g N=%.4g Rs=%.4g Cjo=%.4gp Vj=%.3g M=%.3g Tt=0)" % (
        name, m["Is"], m["N"], m["Rs"], m["Cjo_pf"], m["Vj"], m["M"])


if __name__ == "__main__":
    d = read_curves()
    for k, m in models().items():
        print("%-6s Is %.3g A N %.3f Rs %.2f ohm (fit to %s: rms %.1f mV, max %.1f mV) Cjo %.2f pF Vj %.2f M %.3f "
              "(Fig. 3 rms %.2f pF, max %.2f pF to %g V) | reverse: model %.3g uA, sheet %s uA"
              % (k, m["Is"], m["N"], m["Rs"], m["forward_set"], m["rms_mv"], m["max_mv"], m["Cjo_pf"], m["Vj"], m["M"],
                 m["cap_rms_pf"], m["cap_max_pf"], CAP_FIT_VMAX, m["reverse_check"]["ir_model_ua"],
                 m["reverse_check"]["ir_sheet_ua"]))
        for tset in ("fwd_max_25c", "fwd_typ_25c", "fwd_typ_85c", "fwd_typ_125c"):
            v, i = d[tset]
            print("    VF model at the %s currents (mA %s): %s V, sheet %s" % (
                tset, i.tolist(), np.round(vf_model(i * 1e-3, m["Is"], m["N"], m["Rs"]), 3).tolist(), v.tolist()))
