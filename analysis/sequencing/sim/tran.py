#!/usr/bin/env python3
"""ngspice transient runner shared by the sequencing decks (`sim/powerup.py` SEQ-01, `sim/removal.py` SEQ-03): a deck in, the thinned waveform of each probe and the statistics of the full run out, cached by content hash.

A deck has `.tran` and no control block (this runner adds `run`, `linearize` and `wrdata`). Every run starts from the deck's own `.op` (no `uic`). A stored result keeps:

  t_s, v       the waveform of every probe on the grid of the run, thinned: per probe the Ramer-Douglas-Peucker points of tolerance `EPS_V` (a straight line between two kept points of that probe is within `EPS_V` of the
               full run at every grid time), the union over the probes, the first and last point, and the instant and value of each probe's maximum and minimum; 5 significant digits, compact JSON
  stats        computed on the FULL run before thinning, never on the thinned one: per probe the mean and the largest deviation over the last 5 % of the run (the settling check), the maximum and the minimum;
               per probe pair of the job `pairs` (a, b, threshold) the largest a - b and the time a - b is above the threshold; per job `windows` the mean and deviation of every probe in a window; per job `over` the time a probe is beyond a threshold

So the rows and charts read the thinned waveform and the settling and extremes are the full run's. The domain build only reads `sim/<name>/<hash>.json`.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
from analysis._shared.sim import cache as CACHE  # noqa: E402

LIB_FILES = [ROOT / "analysis/_shared/sim/spice/regulators_seq.lib"]
EPS_V = 0.004               # V: the largest departure of the thinned waveform from the run, at any grid time
SETTLE_FRAC = 0.05          # the last 5 % of the run is the settling window


def key_of(deck: str, meta: str = "") -> str:
    return CACHE.content_hash(deck + "\n" + meta, extra_files=LIB_FILES)


def cached(out_dir: pathlib.Path, job: dict) -> dict | None:
    return CACHE.read_json(out_dir, f"{key_of(job['deck'], job['meta'])}.json")


def load(out_dir: pathlib.Path, job: dict, script: str) -> dict:
    r = cached(out_dir, job)
    if r is None:
        raise FileNotFoundError(f"transient run not cached ({job['name']}): ./run uv run python analysis/sequencing/sim/{script} --run")
    return r


def _ngspice() -> list[str]:
    exe = shutil.which("ngspice")
    return [exe] if exe else [str(ROOT / "run"), "--docker", "ngspice"]


def rdp_keep(t: np.ndarray, v: np.ndarray, eps: float) -> np.ndarray:
    """Boolean mask of the points a polyline of tolerance `eps` (vertical distance at each grid time) needs."""
    keep = np.zeros(len(t), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(t) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        tt, vv = t[a + 1:b], v[a + 1:b]
        chord = v[a] + (v[b] - v[a]) * (tt - t[a]) / (t[b] - t[a])
        d = np.abs(vv - chord)
        i = int(np.argmax(d))
        if d[i] > eps:
            m = a + 1 + i
            keep[m] = True
            stack += [(a, m), (m, b)]
    return keep


def thin(t: np.ndarray, cols: list[np.ndarray], eps: float = EPS_V) -> np.ndarray:
    keep = np.zeros(len(t), bool)
    for c in cols:
        keep |= rdp_keep(t, c, eps)
        keep[int(np.argmax(c))] = keep[int(np.argmin(c))] = True
    return np.flatnonzero(keep)


def stats_of(t: np.ndarray, cols: dict[str, np.ndarray], pairs: list, windows: list | None = None, over: list | None = None, t_from: float = 0.0, gated: list | None = None, both: list | None = None) -> dict:
    """`pairs` (a, b, thr): the largest a - b and the time a - b is above thr. `windows` (name, t0, t1): per probe the mean and largest deviation in that window. `over` (probe, thr, 'above'|'below'): the time the probe is beyond thr. `gated` (a, b, gate, level, thr): the largest a - b and the time a - b is above thr over the instants where the probe `gate` is at or above `level` (the specified input range of the regulators in the check), with the gate probe's value at that maximum.
    `both` (pa, thra, 'above'|'below', pb, thrb, 'above'|'below'): the time pa and pb are beyond their thresholds at once. Maxima, minima, pairs, `gated`, `both` and `over` use the run from `t_from` on (the removal decks start counting at the removal, not at the power-up); the settling window and `windows` are the run's own."""
    full_t, full_cols = t, cols
    k0 = t >= t_from
    t, cols = t[k0], {p: v[k0] for p, v in cols.items()}
    m = t >= full_t[-1] * (1 - SETTLE_FRAC)
    out = {"probes": {}, "pairs": {}, "windows": {}, "over": {}, "gated": {}, "both": {}}
    for name, t0, t1 in windows or []:
        w = (full_t >= t0) & (full_t < t1)
        out["windows"][name] = {p: {"mean": float(np.mean(v[w])), "dev": float(np.max(np.abs(v[w] - np.mean(v[w]))))} for p, v in full_cols.items()}
    for p, thr, side in over or []:
        v = cols[p]
        out["over"][f"{p}|{thr}|{side}"] = float(np.sum(np.diff(t, prepend=t[0])[(v > thr) if side == "above" else (v < thr)]))
    for p, v in cols.items():
        f = float(np.mean(v[m]))
        out["probes"][p] = {"final": f, "dev": float(np.max(np.abs(v[m] - f))), "max": float(np.max(v)), "min": float(np.min(v)), "t_max": float(t[int(np.argmax(v))]), "t_min": float(t[int(np.argmin(v))])}
    for a, b, thr in pairs:
        d = cols[a] - cols[b]
        out["pairs"][f"{a}-{b}"] = {"max": float(np.max(d)), "min": float(np.min(d)), "t_max": float(t[int(np.argmax(d))]), "t_over": float(np.sum(np.diff(t, prepend=t[0])[d > thr])), "thr": thr}
    dt = np.diff(t, prepend=t[0])
    for a, b, g, lvl, thr in gated or []:
        m = cols[g] >= lvl
        d = cols[a] - cols[b]
        if m.any():
            i = int(np.flatnonzero(m)[int(np.argmax(d[m]))])
            out["gated"][f"{a}-{b}|{g}>={lvl}"] = {"max": float(d[i]), "t_max": float(t[i]), "gate_v_at_max": float(cols[g][i]), "t_over": float(np.sum(dt[m & (d > thr)])), "n": int(m.sum()), "thr": thr}
        else:
            out["gated"][f"{a}-{b}|{g}>={lvl}"] = {"max": None, "t_max": None, "gate_v_at_max": None, "t_over": 0.0, "n": 0, "thr": thr}
    for pa, ta, sa, pb, tb, sb in both or []:
        ma = (cols[pa] > ta) if sa == "above" else (cols[pa] < ta)
        mb = (cols[pb] > tb) if sb == "above" else (cols[pb] < tb)
        out["both"][f"{pa}|{ta}|{sa}&{pb}|{tb}|{sb}"] = float(np.sum(dt[ma & mb]))
    return out


def _g(x: float) -> float:
    return float(f"{x:.5g}")


def run(out_dir: pathlib.Path, job: dict) -> dict:
    k = key_of(job["deck"], job["meta"])
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{k}.dat"
    rel = out.relative_to(ROOT).as_posix()
    ex = lambda p: p if "(" in p else f"v({p})"      # noqa: E731  a probe is a node name (its voltage) or an expression such as i(vname)
    text = job["deck"] + "\n.control\nrun\nlinearize\nwrdata " + rel + " " + " ".join(ex(p) for p in job["probes"]) + "\n.endc\n.end\n"
    cir = out_dir / f"{k}.cir"
    cir.write_text(text)
    r = subprocess.run(_ngspice() + ["-b", cir.relative_to(ROOT).as_posix()], cwd=ROOT, capture_output=True, text=True, timeout=3600)
    if not out.is_file():
        raise RuntimeError(f"ngspice produced no output for {job['name']}: {r.stdout[-800:]} {r.stderr[-400:]}")
    n = len(job["probes"])
    a = np.loadtxt(out)
    if "aborted" in r.stdout + r.stderr or ("t_stop" in job and a[-1, 0] < 0.999 * job["t_stop"]):
        out.unlink()
        raise RuntimeError(f"ngspice aborted before the end of {job['name']} (t = {a[-1, 0]:.6g} s): {(r.stdout + r.stderr)[-600:]}")
    out.unlink()
    cir.unlink()
    t = a[:, 0]
    cols = {p: a[:, 2 * i + 1] for i, p in enumerate(job["probes"])}
    m = t >= job["t_from"]
    t, cols = t[m], {p: c[m] for p, c in cols.items()}
    st = stats_of(t, cols, job.get("pairs", []), job.get("windows"), job.get("over"), job.get("stats_from", 0.0), job.get("gated"), job.get("both"))
    eps = job.get("eps_v", EPS_V)
    keep = {p: cols[p] for p in job.get("keep", job["probes"])}          # the probes whose waveform is stored; the statistics above are of every probe
    idx = thin(t, list(keep.values()), eps)
    res = {"deck_hash": k, "name": job["name"], "eps_v": eps, "n_grid": int(len(t)), "t_s": [float(f"{t[i]:.7g}") for i in idx], "v": {p: [_g(c[i]) for i in idx] for p, c in keep.items()}, "stats": st}
    out_dir.mkdir(exist_ok=True)
    tmp = out_dir / f"{k}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(res, sort_keys=True, separators=(",", ":")) + "\n")
    os.replace(tmp, out_dir / f"{k}.json")
    return res
