#!/usr/bin/env python3
"""ana-03 step 2 (finding R5): bound the resistive splitter for the unterminated ADF4158 input.

The VCO (U10) drives a star of three resistors (R9 input, R11 to the TX pad U12, R12 to the ADF4158 RFINA through
C11). The star is matched only when all three ports see 50 ohm. The ADF4158 RFIN is not 50 ohm and its datasheet
publishes no input impedance (Figure 17 shows only the bias network, 2 kohm to AVDD and 2 kohm to ground), so the PLL
arm ends in an unknown passive load. What it does to the board:

  - the wave the PLL pin reflects returns through the star: part of it goes to the TX arm (and so to the PA and, through
    the coupler, to the LO), part to the VCO. With a lossless reflection of unknown phase the TX arm gain moves between
    20 log10(1 - S23 S31 ...) and 20 log10(1 + ...) of its matched value: -6.0 and +3.5 dB for an ideal star;
  - the level the PLL sees is a generator level (the datasheet's -10 to 0 dBm is "referred to 50 ohm", the available power
    of a 50 ohm generator), so the pin's own impedance does not change it; the TX arm's and the VCO's reflections do.

The bound holds every reflection at once, each of any phase: the PLL load (any passive load, |Gamma| up to 1), the TX arm
(pad U12 VSWR and the PA input behind it), the VCO output (return loss) and the three resistors at their tolerance.

Run (one evaluation, alone; prints its table):

    ./run uv run python analysis/33_rf_chain/splitter.py [--show] [--check] [--set NAME=VALUE ...]

NAME is a refdes of the splitter (R9, R11, R12: a value like 18 or +10%), `term_ohm` (the shunt termination of the
option; default from TERM_OHM), `gamma_load` (the largest PLL-load reflection, default 1 = any passive load), `gamma_vco`,
`gamma_tx`. The run prints what changed against the committed `splitter.json`; `--check` compares and never writes.
Without --show or --check the run writes `splitter.json` and `splitter_cases.csv`.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
JSON_OUT = HERE / "splitter.json"
CSV_OUT = HERE / "splitter_cases.csv"
Z0 = 50.0
PHASE_STEP_DEG = 15

# ---- constants of this model, each with its source (written once, imported by the tests) -----------------------------
VCO_RL_DB = 6.0           # adi-hmc431lp4-datasheet p1 Electrical Specifications: Output Return Loss typ 6 dB (no min or max: the typical is used as the bound)
PAD_VSWR_MAX = 1.7        # minicircuits-yat-3a-datasheet p2 Electrical Specifications, 5-15 GHz: VSWR typ 1.20, max 1.7
PAD_LOSS_MIN_DB = 2.5     # minicircuits-yat-3a-datasheet p2: attenuation 5-15 GHz min 2.5 dB (the least loss returns the most reflection)
GAMMA_LOAD_MAX = 1.0      # a passive load reflects at most all of the wave (the ADF4158 publishes no RFIN impedance: adi-adf4158-datasheet p11 Figure 17)
PIN_BIAS_OHM = 1000.0     # adi-adf4158-datasheet p11 Figure 17: 2 kohm to AVDD in parallel with 2 kohm to ground = 1 kohm (the only impedance the sheet shows)
TERM_OHM = 51.0           # the register's option (finding R5): a shunt resistor at the pin, 51 ohm (E24)
PIN_ZMIN_OHM = (0.0, 10.0, 25.0, 50.0, 100.0, 200.0, 500.0)   # lowest pin |Z| assumed in the termination table (0 = any passive load)
SOURCES = {
    "vco_return_loss": "adi-hmc431lp4-datasheet p1: Output Return Loss 6 dB typ",
    "pad_vswr": "minicircuits-yat-3a-datasheet p2: VSWR 5-15 GHz typ 1.20, max 1.7; attenuation min 2.5 dB",
    "pa_s11": "datasheets/files/qorvo/qpa9501.s2p (qorvo-qpa9501-sparams), |S11| at 5.8 GHz",
    "load": "any passive load: |Gamma| <= 1 (the ADF4158 datasheet gives no RFIN impedance; p11 Figure 17 is the bias network only)",
    "tolerance": "0402WGF169JTCE: F = 1 % (dk-0402wgf169jtce)",
}


# ---- the star ---------------------------------------------------------------------------------------------------------
def star_s(ra: float, rb: float, rc: float, z0: float = Z0) -> np.ndarray:
    """Scattering matrix of three resistors from the ports (1 VCO, 2 TX, 3 PLL) to a floating centre node, reference z0.
    Nodal analysis: the admittance matrix of the star, S = (I - z0 Y)(I + z0 Y)^-1."""
    g = np.array([1 / ra, 1 / rb, 1 / rc])
    y = np.diag(g) - np.outer(g, g) / g.sum()
    eye = np.eye(3)
    return (eye - z0 * y) @ np.linalg.inv(eye + z0 * y)


def solve(s: np.ndarray, g1, g2, g3):
    """Incident power toward arm 2 (|b2|^2) and available power at port 3, per unit of the VCO's power into a 50 ohm load.

    The VCO is a source of wave b_s = 1 with reflection g1; ports 2 and 3 end in g2 and g3 (arrays of one shape).
    (I - S diag(g)) b = S e1 b_s  (b the waves leaving the star toward the ports).

    The TX arm is carried as the incident wave |b2|^2, not as the power delivered |b2|^2 (1 - |g2|^2): the stages after
    it (the pad U12 and the PA U14) enter the cascade as 50 ohm S21 figures, which already include their own input
    mismatch. Their output is |S21|^2 |b2|^2; multiplying the delivered power by |S21|^2 would count the TX arm's
    reflection twice (the "TX arm reflection only" case would drop the TX arm by 10 log10(1 - |g2|^2) with no change in
    the wave toward the pad). The TX arm's reflection still enters through the star: the wave it returns is split again
    toward the VCO and the PLL arm and comes back, which is what moves |b2|."""
    g1, g2, g3 = np.broadcast_arrays(np.asarray(g1, complex), np.asarray(g2, complex), np.asarray(g3, complex))
    shape = g1.shape
    g = np.stack([g1.ravel(), g2.ravel(), g3.ravel()], axis=-1)              # (N, 3)
    n = g.shape[0]
    a = np.broadcast_to(np.eye(3), (n, 3, 3)) - s[None, :, :] * g[:, None, :]
    rhs = np.broadcast_to(s[:, 0], (n, 3))[..., None]
    b = np.linalg.solve(a, rhs)[..., 0]
    tx = np.abs(b[:, 1]) ** 2                    # incident wave toward the TX arm (the pad and PA S21 carry their own mismatch)
    # port 3 as a generator: open-circuit wave b3m (load matched) and its source reflection (wave a3 injected, b_s = 0)
    g_m = g.copy()
    g_m[:, 2] = 0
    am = np.broadcast_to(np.eye(3), (n, 3, 3)) - s[None, :, :] * g_m[:, None, :]
    b3m = np.linalg.solve(am, rhs)[..., 0][:, 2]
    inj = np.broadcast_to(s[:, 2], (n, 3))[..., None]
    gs3 = np.linalg.solve(am, inj)[..., 0][:, 2]
    pll = np.abs(b3m) ** 2 / (1 - np.abs(gs3) ** 2)
    return tx.reshape(shape), pll.reshape(shape)


def db(x):
    return 10 * np.log10(x)


def ring(max_mag: float, mags=None, step: int = PHASE_STEP_DEG) -> np.ndarray:
    """Reflection coefficients: 0, and the circle(s) of `mags` (default the maximum) every `step` degrees."""
    if max_mag <= 0:
        return np.array([0j])
    mags = [max_mag] if mags is None else mags
    ph = np.deg2rad(np.arange(0, 360, step))
    return np.concatenate([[0j]] + [m * np.exp(1j * ph) for m in mags])


# ---- terminations -------------------------------------------------------------------------------------------------------
def gamma_tx_max(pa_s11_db: float, vswr: float = PAD_VSWR_MAX, loss_db: float = PAD_LOSS_MIN_DB) -> float:
    """Largest reflection the TX arm presents at the star: the pad's own (VSWR) plus the PA's behind the pad, twice through it.
    C300 and the line are taken lossless (the larger bound)."""
    g_pad = (vswr - 1) / (vswr + 1)
    return g_pad + 10 ** (-loss_db / 10) * 10 ** (pa_s11_db / 20)


def vco_gamma(rl_db: float = VCO_RL_DB) -> float:
    return 10 ** (-rl_db / 20)


def pin_gammas(z_min: float, r_term: float | None, z0: float = Z0) -> np.ndarray:
    """Reflection coefficients (at the star's port 3, 50 ohm) of every passive pin with |Z| >= z_min (any phase, up to an open
    circuit), alone or in parallel with the shunt termination r_term."""
    zm = max(z_min, 1e-3)
    mags = np.concatenate([np.geomspace(zm, 1e6, 24), [np.inf]])
    ph = np.deg2rad(np.linspace(-90, 90, 13))
    y = np.concatenate([[0j] if np.isinf(m) else [np.exp(-1j * p) / m for p in ph] for m in mags])
    y = np.asarray(y, complex)
    if r_term:
        y = y + 1 / r_term
    return (1 - z0 * y) / (1 + z0 * y)


def pin_drive_db(r_term: float, z_pin: float | None, z0: float = Z0) -> float:
    """Voltage at the pin with the shunt termination relative to the pin driven directly by the 50 ohm generator of the
    datasheet's RFIN specification (the pin is a high impedance; z_pin None = open circuit)."""
    if z_pin is None:
        zl, ratio_direct = r_term, 1.0
    else:
        zl = r_term * z_pin / (r_term + z_pin)
        ratio_direct = z_pin / (z_pin + z0)
    ratio = zl / (zl + z0)
    return 20 * math.log10(ratio / ratio_direct)


# ---- the bound ------------------------------------------------------------------------------------------------------------
def arm_corners(ra: float, rb: float, rc: float, tol: float):
    for sa, sb, sc in itertools.product((1 - tol, 1 + tol), repeat=3):
        yield ra * sa, rb * sb, rc * sc


def bounds(ra, rb, rc, tol, g_vco, g_tx, g_load, gamma_load_set=None, step: int = PHASE_STEP_DEG) -> dict:
    """Range in dB of the TX-arm gain and of the PLL generator level over the 2^3 resistor corners and every phase of the
    three reflections at their largest magnitude. `gamma_load_set` replaces the PLL-load grid (a pin impedance set)."""
    gv = ring(g_vco, step=step)
    gt = ring(g_tx, step=step)
    gl = ring(g_load, mags=[g_load / 2, g_load] if g_load > 0 else None, step=step) if gamma_load_set is None else gamma_load_set
    v, t, l_ = np.meshgrid(gv, gt, gl, indexing="ij")
    tx_all, pll_all = [], []
    for a, b, c in arm_corners(ra, rb, rc, tol):
        tx, pll = solve(star_s(a, b, c), v, t, l_)
        tx_all.append(tx)
        pll_all.append(pll)
    tx_all, pll_all = np.array(tx_all), np.array(pll_all)
    return dict(tx_min_db=float(db(tx_all.min())), tx_max_db=float(db(tx_all.max())),
                pll_min_db=float(db(pll_all.min())), pll_max_db=float(db(pll_all.max())))


def typical(ra, rb, rc) -> dict:
    tx, pll = solve(star_s(ra, rb, rc), 0, 0, 0)
    return dict(tx_db=float(db(tx)), pll_db=float(db(pll)))


def contributions(ra, rb, rc, tol, g_vco, g_tx, g_load) -> list[dict]:
    """The bound one cause at a time, then all together (the last row is the bound carried into the levels)."""
    rows = []
    for name, kw in (("resistor tolerance only", dict(g_vco=0, g_tx=0, g_load=0, tol=tol)),
                     ("PLL input reflection only", dict(g_vco=0, g_tx=0, g_load=g_load, tol=0)),
                     ("TX arm reflection only (pad U12, PA U14)", dict(g_vco=0, g_tx=g_tx, g_load=0, tol=0)),
                     ("VCO output reflection only", dict(g_vco=g_vco, g_tx=0, g_load=0, tol=0)),
                     ("all together", dict(g_vco=g_vco, g_tx=g_tx, g_load=g_load, tol=tol))):
        b = bounds(ra, rb, rc, kw.pop("tol"), **kw)
        rows.append(dict(case=name, **b))
    return rows


def termination_table(ra, rb, rc, tol, g_vco, g_tx, r_term) -> list[dict]:
    """TX-arm gain range for a pin whose |Z| is at least z_min (any phase), without and with the shunt termination, with
    the other reflections and the tolerance held at their bound; and the pin drive the termination costs."""
    rows = []
    for zmin in PIN_ZMIN_OHM:
        for label, rt in (("none", None), (f"{r_term:g} ohm shunt", r_term)):
            # nominal resistors (the tolerance moves the range by 0.04 dB) and a 30 degree grid keep this table to seconds
            b = bounds(ra, rb, rc, 0.0, g_vco, g_tx, 0.0, gamma_load_set=pin_gammas(zmin, rt), step=30)
            rows.append(dict(pin_min_ohm=zmin, termination=label, tx_min_db=b["tx_min_db"], tx_max_db=b["tx_max_db"],
                             spread_db=b["tx_max_db"] - b["tx_min_db"]))
    return rows


def headline(ra, rb, rc, tol, pa_s11_db, g_load=GAMMA_LOAD_MAX) -> dict:
    """Typical and the bound of every cause together (what the stage table and the level model carry), without the
    termination table."""
    g_vco, g_tx = vco_gamma(), gamma_tx_max(pa_s11_db)
    typ = typical(ra, rb, rc)
    b = bounds(ra, rb, rc, tol, g_vco, g_tx, g_load)
    only = bounds(ra, rb, rc, 0.0, 0.0, 0.0, g_load)
    return dict(typ_tx_db=typ["tx_db"], typ_pll_db=typ["pll_db"], tx_min_db=b["tx_min_db"], tx_max_db=b["tx_max_db"],
                pll_min_db=b["pll_min_db"], pll_max_db=b["pll_max_db"], load_only_tx_min_db=only["tx_min_db"],
                load_only_tx_max_db=only["tx_max_db"], gamma_vco=g_vco, gamma_tx=g_tx, gamma_load=g_load)


def termination_penalty_db(r_term: float = TERM_OHM, z_pin: float | None = None) -> float:
    """The drop (positive dB) of the voltage at the pin that the shunt termination causes (see pin_drive_db)."""
    return -pin_drive_db(r_term, z_pin)


# ---- the whole evaluation ----------------------------------------------------------------------------------------------------
def evaluate(r_ra: float, r_rb: float, r_rc: float, tol: float, pa_s11_db: float, g_load: float = GAMMA_LOAD_MAX,
             r_term: float = TERM_OHM, g_vco: float | None = None, g_tx: float | None = None) -> dict:
    g_vco = vco_gamma() if g_vco is None else g_vco
    g_tx = gamma_tx_max(pa_s11_db) if g_tx is None else g_tx
    typ = typical(r_ra, r_rb, r_rc)
    contrib = contributions(r_ra, r_rb, r_rc, tol, g_vco, g_tx, g_load)
    head = contrib[-1]
    return dict(
        inputs=dict(arms_ohm=[r_ra, r_rb, r_rc], tolerance=tol, gamma_vco=g_vco, gamma_tx=g_tx, gamma_load=g_load,
                    pa_s11_db=pa_s11_db, term_ohm=r_term, phase_step_deg=PHASE_STEP_DEG, sources=SOURCES),
        typical=typ,
        tx=dict(typ_db=typ["tx_db"], min_db=head["tx_min_db"], max_db=head["tx_max_db"],
                down_db=head["tx_min_db"] - typ["tx_db"], up_db=head["tx_max_db"] - typ["tx_db"]),
        pll=dict(typ_db=typ["pll_db"], min_db=head["pll_min_db"], max_db=head["pll_max_db"]),
        contributions=contrib,
        termination=termination_table(r_ra, r_rb, r_rc, tol, g_vco, g_tx, r_term),
        pin_drive_db=dict(open=pin_drive_db(r_term, None), bias_1k=pin_drive_db(r_term, PIN_BIAS_OHM)),
    )


def read_board(overrides: dict | None = None):
    """Splitter resistors, tolerance and the PA input match from the 2-RX netlist and the vendor file (build_stages)."""
    sys.path.insert(0, str(HERE))
    import build_stages as bs
    overrides = overrides or {}
    nl = bs.N.read()
    val = {r: float(nl.r(r)) for r in ("R9", "R11", "R12")}
    for k, v in overrides.items():
        if k in val:
            val[k] = _relative(v, val[k])
    tol = bs.resistor_tol(nl.comps["R9"]["mpn"])
    f, d = bs.read_touchstone((bs.FILES / "qorvo" / "qpa9501.s2p").read_text(errors="ignore"), 2)
    return val, tol, bs.at(f, d[(0, 0)])


def _relative(text: str, base: float) -> float:
    t = str(text).strip()
    if t.startswith("*"):
        return base * float(t[1:])
    if t.endswith("%") and t[0] in "+-":
        return base * (1 + float(t[:-1]) / 100)
    if t[0] in "+-":
        return base + float(t)
    return float(t)


def run(sets: dict | None = None) -> dict:
    sets = dict(sets or {})
    known = {"R9", "R11", "R12", "term_ohm", "gamma_load", "gamma_vco", "gamma_tx"}
    bad = sorted(set(sets) - known)
    if bad:
        raise SystemExit(f"--set: {bad} is not an input of this evaluation (known: {', '.join(sorted(known))})")
    val, tol, pa_s11 = read_board(sets)
    return evaluate(val["R9"], val["R11"], val["R12"], tol, pa_s11,
                    g_load=float(sets.get("gamma_load", GAMMA_LOAD_MAX)), r_term=float(sets.get("term_ohm", TERM_OHM)),
                    g_vco=None if "gamma_vco" not in sets else float(sets["gamma_vco"]),
                    g_tx=None if "gamma_tx" not in sets else float(sets["gamma_tx"]))


def _round(o, n=3):
    if isinstance(o, dict):
        return {k: _round(v, n) for k, v in o.items()}
    if isinstance(o, list):
        return [_round(v, n) for v in o]
    if isinstance(o, (float, np.floating)):
        return round(float(o), n)
    return o


def format_table(res: dict) -> str:
    i, t = res["inputs"], res["tx"]
    out = [f"splitter bound (R5): arms {i['arms_ohm']} ohm +-{i['tolerance'] * 100:g} %; reflections: VCO {i['gamma_vco']:.3f} "
           f"(return loss {VCO_RL_DB:g} dB), TX arm {i['gamma_tx']:.3f}, PLL load {i['gamma_load']:g}",
           f"  TX arm gain typical {t['typ_db']:.2f} dB; bound {t['min_db']:.2f} to {t['max_db']:.2f} dB "
           f"({t['down_db']:+.2f} / {t['up_db']:+.2f})",
           f"  PLL level (generator) typical {res['pll']['typ_db']:.2f} dB; bound {res['pll']['min_db']:.2f} to {res['pll']['max_db']:.2f} dB",
           "  one cause at a time:"]
    for c in res["contributions"]:
        out.append(f"    {c['case']:<44} TX {c['tx_min_db']:7.2f} to {c['tx_max_db']:6.2f}   PLL {c['pll_min_db']:6.2f} to {c['pll_max_db']:6.2f} dB")
    out.append(f"  pin |Z| at least ... TX arm gain range (dB) without and with the {i['term_ohm']:g} ohm shunt termination:")
    rows = res["termination"]
    for k in range(0, len(rows), 2):
        a, b = rows[k], rows[k + 1]
        out.append(f"    {a['pin_min_ohm']:6g} ohm   none {a['tx_min_db']:7.2f} to {a['tx_max_db']:6.2f} (spread {a['spread_db']:5.2f})"
                   f"   terminated {b['tx_min_db']:7.2f} to {b['tx_max_db']:6.2f} (spread {b['spread_db']:5.2f})")
    d = res["pin_drive_db"]
    out.append(f"  the termination lowers the voltage at a high-impedance pin by {-d['open']:.1f} dB (open pin), {-d['bias_1k']:.1f} dB "
               f"(1 kohm bias network alone) against the datasheet's 50 ohm generator on the bare pin")
    return "\n".join(out)


def diff_text(new: dict, old: dict) -> str:
    lines = []
    for k in ("tx", "pll"):
        for f in ("min_db", "max_db"):
            a, b = new[k][f], old[k][f]
            if abs(a - b) > 5e-4:
                lines.append(f"  {k} {f}: {b:.3f} -> {a:.3f}")
    return "changed against the committed result:\n" + "\n".join(lines) if lines else "no change against the committed result"


CSV_COLUMNS = ["kind", "case", "pin_min_ohm", "termination", "tx_min_db", "tx_max_db", "pll_min_db", "pll_max_db"]


def csv_rows(res: dict) -> list[dict]:
    rows = [dict(kind="contribution", case=c["case"], tx_min_db=c["tx_min_db"], tx_max_db=c["tx_max_db"],
                 pll_min_db=c["pll_min_db"], pll_max_db=c["pll_max_db"]) for c in res["contributions"]]
    rows += [dict(kind="pin", pin_min_ohm=t["pin_min_ohm"], termination=t["termination"], tx_min_db=t["tx_min_db"],
                  tx_max_db=t["tx_max_db"]) for t in res["termination"]]
    return rows


def main(argv=None) -> int:
    import csv
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--show", action="store_true", help="print the table and write nothing")
    ap.add_argument("--check", action="store_true", help="compare with the committed files, write nothing, exit 1 when they differ")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="override one input for this run (repeatable); nothing is written")
    a = ap.parse_args(argv)
    sets = {}
    for item in a.set:
        if "=" not in item:
            raise SystemExit(f"--set needs NAME=VALUE, got {item!r}")
        k, v = item.split("=", 1)
        sets[k.strip()] = v.strip()
    res = _round(run(sets))
    print(format_table(res))
    committed = json.loads(JSON_OUT.read_text()) if JSON_OUT.exists() else None
    if sets:
        print(diff_text(res, committed) if committed else "no committed result to compare with")
        return 0
    if a.check:
        ok = committed == res and CSV_OUT.exists()
        print("splitter.json is current" if ok else "splitter.json is missing or stale: run splitter.py")
        return 0 if ok else 1
    if a.show:
        return 0
    JSON_OUT.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    with CSV_OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows([{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()} for r in csv_rows(res)])
    print(f"wrote {JSON_OUT.relative_to(ROOT)} and {CSV_OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
