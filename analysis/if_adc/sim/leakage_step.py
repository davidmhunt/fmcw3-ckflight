#!/usr/bin/env python3
"""LTspice runs of the TX leakage over several ramps (IFA-04), in the two halves the sim image needs (it has no yaml, so it cannot read the netlist itself).

    ./run uv run python analysis/if_adc/sim/leakage_step.py --plan          # tools image: write build/leakage_jobs.json and the committed sim/leakage_step.cir
    ./run --sim-batch python3 analysis/if_adc/sim/leakage_step.py --run     # sim image: run every job with no stored result, store sim/leakage/<key>.json
    ./run --sim-batch python3 analysis/if_adc/sim/leakage_step.py --run --only KEY ...

Each job is a transient run of N ramps from the DC operating point (the gate is 0 at t = 0). The stored result holds, per ramp, the extremes of the differential
pin voltage, of each pin and of each amplifier output, the mean of the differential pin voltage, the largest excursion in the first microsecond after the ramp
start (the step), and the largest difference of the differential pin voltage from the ramp before (the settling evidence); and the last ramp's waveform.
`models/headroom.py` reads them; the build never runs LTspice.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
JOBS = ROOT / "analysis" / "if_adc" / "build" / "leakage_jobs.json"
OUT = HERE / "leakage"
COMMITTED_DECK = HERE / "leakage_step.cir"
COMMITTED_NAME = "iso40"
WAVE_DT_S = 100e-9


def plan() -> int:
    for p in (ROOT, ROOT / "tools"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from analysis.if_adc.models import headroom as H
    jobs = H.jobs()
    JOBS.parent.mkdir(parents=True, exist_ok=True)
    JOBS.write_text(json.dumps(jobs, indent=1))
    COMMITTED_DECK.write_text(next(j for j in jobs if COMMITTED_NAME in j["names"])["deck"])
    OUT.mkdir(parents=True, exist_ok=True)
    keys = {j["key"] for j in jobs}
    for old in OUT.glob("*.json"):                       # a result whose circuit no longer exists is dropped
        if old.stem not in keys:
            old.unlink()
    todo = [j["key"] for j in jobs if not (OUT / f"{j['key']}.json").is_file()]
    print(f"{len(jobs)} jobs, {len(todo)} with no stored result; wrote {JOBS.relative_to(ROOT)} and {COMMITTED_DECK.relative_to(ROOT)}")
    return 0


def _interp(t, v, tq):
    """Cubic (4-point Lagrange) interpolation of the raw samples `v(t)` onto `tq`: the ramp-to-ramp differences must not carry the linear-interpolation error
    of a solver whose time points differ from ramp to ramp (0.1 mV on a 3 V, 1 MHz wave at 5 ns)."""
    import numpy as np
    i = np.clip(np.searchsorted(t, tq) - 2, 0, len(t) - 4)
    out = np.zeros_like(tq)
    for a in range(4):
        w = np.ones_like(tq)
        for b in range(4):
            if b != a:
                w *= (tq - t[i + b]) / (t[i + a] - t[i + b])
        out += w * v[i + a]
    return out


def _post(raw_path: str, job: dict) -> dict:
    """The per-ramp extremes, steps and ramp-to-ramp differences of one run, from its raw file (numpy only)."""
    import numpy as np
    from spicelib import RawRead
    rr = RawRead(raw_path)
    names = {n.lower(): n for n in rr.get_trace_names()}
    t = np.abs(np.asarray(rr.get_trace("time").get_wave(0), dtype=float))
    w = {k: np.asarray(rr.get_trace(names[f"v({n})".lower()]).get_wave(0), dtype=float) for k, n in job["saves"].items()}
    run = job["run"]
    tp, n, dt = run["period_s"], run["n_ramps"], run["dt_s"]
    if t[-1] < n * tp * (1 - 1e-9):
        raise RuntimeError(f"run ended at {t[-1]:.6g} s of {n * tp:.6g} s")
    d_raw = w["pin_p"] - w["pin_m"]
    grid = np.arange(0.0, n * tp, dt)
    d_grid = _interp(t, d_raw, grid)
    per = int(round(tp / dt))
    ramps, diffs = [], [None]
    for k in range(n):
        m = (t >= k * tp) & (t < (k + 1) * tp)
        g = slice(k * per, (k + 1) * per)
        start = d_grid[k * per - 1] if k else d_grid[0]
        first = d_grid[k * per:k * per + int(round(1e-6 / dt))]
        ramps.append({"diff_max": float(d_raw[m].max()), "diff_min": float(d_raw[m].min()), "diff_mean": float(d_grid[g].mean()),
                      "pin_p_max": float(w["pin_p"][m].max()), "pin_p_min": float(w["pin_p"][m].min()), "pin_m_max": float(w["pin_m"][m].max()), "pin_m_min": float(w["pin_m"][m].min()),
                      "out_p_max": float(w["out_p"][m].max()), "out_p_min": float(w["out_p"][m].min()), "out_m_max": float(w["out_m"][m].max()), "out_m_min": float(w["out_m"][m].min()),
                      "step_first_us_v": float(np.abs(first - start).max())})
        if k:
            diffs.append(float(np.abs(d_grid[g] - d_grid[(k - 1) * per:k * per]).max()))
    step = int(round(WAVE_DT_S / dt))
    sl = slice((n - 1) * per, n * per, step)
    tt = grid[sl] - (n - 1) * tp
    sg = {k: _interp(t, v, grid[sl]) for k, v in w.items()}
    wave = {"t_s": [round(float(x), 10) for x in tt], **{k: [round(float(x), 5) for x in v] for k, v in sg.items()},
            "diff": [round(float(x), 5) for x in sg["pin_p"] - sg["pin_m"]], "src_diff": [round(float(x), 5) for x in sg["src_p"] - sg["src_m"]]}
    return {"ramps": ramps, "ramp_diff_pin_v": diffs, "last_ramp": wave}


def run(only: list[str]) -> int:
    work = pathlib.Path(tempfile.mkdtemp(prefix="leak_"))
    prefix = pathlib.Path(os.environ.get("LTSPICE_PREFIX", "/opt/wineprefix"))
    lt_dir = prefix / "drive_c/Program Files/ADI/LTspice"
    pre = work / "wineprefix"
    pre.mkdir(parents=True, exist_ok=True)
    for q in list(prefix.iterdir()):                      # the baked prefix belongs to root: link its top level into one this user owns
        link = pre / q.name
        if not link.exists() and not link.is_symlink():
            link.symlink_to(q)
    os.environ.update(WINEPREFIX=str(pre), WINEDEBUG="-all", USER="root", LTSPICEFOLDER=str(lt_dir), LTSPICEEXECUTABLE="LTspice.exe")
    from spicelib import SimRunner
    from spicelib.simulators.ltspice_simulator import LTspice
    jobs = json.loads(JOBS.read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    for j in jobs:
        key = j["key"]
        if only and key not in only:
            continue
        dest = OUT / f"{key}.json"
        if dest.is_file() and not only:
            continue
        d = work / key
        d.mkdir(exist_ok=True)
        net = work / f"{key}.net"
        net.write_text(j["deck"])
        runner = SimRunner(output_folder=str(d), simulator=LTspice)
        rawf, logf = runner.run_now(str(net), run_filename=f"{key}.net", timeout=3000)
        raw = d / f"{key}.raw"
        if not raw.exists():
            log = pathlib.Path(logf).read_text(errors="replace") if logf and pathlib.Path(logf).exists() else ""
            raise RuntimeError(f"no raw file for {key} ({j['names']}); log: {log[-1500:]}")
        res = {"key": key, "names": j["names"], "spec": j["spec"], "run": j["run"], **_post(str(raw), j)}
        dest.write_text(json.dumps(res, separators=(",", ":")))
        print(f"stored {dest.relative_to(ROOT)} ({j['names']})", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--only", nargs="*", default=[])
    a = ap.parse_args()
    if a.plan:
        return plan()
    if a.run:
        return run(a.only)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
