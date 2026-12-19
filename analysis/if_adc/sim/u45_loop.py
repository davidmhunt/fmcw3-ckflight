#!/usr/bin/env python3
"""LTspice loop-gain runs of U45 into the converter's input (IFA-05), in the two halves the sim image needs (it has no yaml).

    ./run uv run python analysis/if_adc/sim/u45_loop.py --plan          # tools image: write build/u45_loop_jobs.json and the committed sim/u45_loop.cir
    ./run --sim-batch python3 analysis/if_adc/sim/u45_loop.py --run     # sim image: run every job with no stored result, store sim/u45_loop/<key>.json

Each result holds, per amplifier, the loop gain `T = -V(out) / V(fb)`: the unity-gain frequencies, the phase margin (180 degrees plus the unwrapped phase of T there; the least over
every downward crossing), the first frequency where the phase reaches -180 degrees and the gain margin there, and for the curve jobs the curve itself.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
JOBS = ROOT / "analysis" / "if_adc" / "build" / "u45_loop_jobs.json"
OUT = HERE / "u45_loop"
COMMITTED_DECK = HERE / "u45_loop.cir"


def plan() -> int:
    for p in (ROOT, ROOT / "tools"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from analysis.if_adc.models import u45_adc as U
    jobs = U.loop_jobs()
    JOBS.parent.mkdir(parents=True, exist_ok=True)
    JOBS.write_text(json.dumps(jobs, indent=1))
    COMMITTED_DECK.write_text(next(j for j in jobs if "typ" in j["names"])["deck"])
    OUT.mkdir(parents=True, exist_ok=True)
    keys = {j["key"] for j in jobs}
    for old in OUT.glob("*.json"):
        if old.stem not in keys:
            old.unlink()
    print(f"{len(jobs)} jobs, {sum(1 for j in jobs if not (OUT / (j['key'] + '.json')).is_file())} with no stored result; wrote {JOBS.relative_to(ROOT)} and {COMMITTED_DECK.relative_to(ROOT)}")
    return 0


def _post(raw_path: str, job: dict) -> dict:
    import numpy as np
    from spicelib import RawRead
    rr = RawRead(raw_path)
    names = {n.lower(): n for n in rr.get_trace_names()}
    f = np.abs(np.real(np.asarray(rr.get_trace("frequency").get_wave(0))))
    res: dict = {"amps": {}}
    for a in job["nodes"]["amps"]:
        out = np.asarray(rr.get_trace(names[f"v({a['out']})".lower()]).get_wave(0))
        fb = np.asarray(rr.get_trace(names[f"v({a['fb']})".lower()]).get_wave(0))
        T = -out / fb
        mag = np.abs(T)
        ph = np.degrees(np.unwrap(np.angle(T)))
        db = 20 * np.log10(mag)
        cross = [i for i in range(len(f) - 1) if mag[i] >= 1.0 > mag[i + 1]]

        def at(i, lvl, y):                                    # log-frequency interpolation of y where the level is crossed between i and i+1
            t = (lvl - (db[i] if y is None else y[i])) / ((db[i + 1] - db[i]) if y is None else (y[i + 1] - y[i]))
            return float(np.exp(np.log(f[i]) + t * (np.log(f[i + 1]) - np.log(f[i]))))
        pms, fcs = [], []
        for i in cross:
            fc = at(i, 0.0, None)
            phc = float(np.interp(np.log(fc), np.log(f), ph))
            pms.append(180.0 + phc)
            fcs.append(fc)
        k180 = [i for i in range(len(f) - 1) if ph[i] > -180.0 >= ph[i + 1]]
        if k180:
            i = k180[0]
            f180 = at(i, -180.0, ph)
            gm = -float(np.interp(np.log(f180), np.log(f), db))
        else:
            f180, gm = None, None
        r = {"dc_db": float(db[0]), "fc_hz": fcs[0] if fcs else None, "pm_deg": min(pms) if pms else None, "fc_all_hz": fcs, "pm_all_deg": pms, "f180_hz": f180, "gm_db": gm}
        if job.get("curve"):
            sl = slice(None, None, 2)
            r["curve"] = {"f_hz": [round(float(x), 3) for x in f[sl]], "mag_db": [round(float(x), 3) for x in db[sl]], "phase_deg": [round(float(x), 3) for x in ph[sl]]}
        res["amps"][a["name"]] = r
    return res


def run(only: list[str]) -> int:
    sys.path.insert(0, str(HERE))
    import _ltspice
    _ltspice.run_decks(json.loads(JOBS.read_text()), OUT, _post, only, ROOT)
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
