#!/usr/bin/env python3
"""LTspice runs of the track-phase settling into the converter's sampling capacitors (IFA-05), in the two halves the sim image needs (it has no yaml).

    ./run uv run python analysis/if_adc/sim/adc_settle.py --plan          # tools image: write build/adc_settle_jobs.json and the committed sim/adc_settle.cir
    ./run --sim-batch python3 analysis/if_adc/sim/adc_settle.py --run     # sim image: run every job with no stored result, store sim/adc_settle/<key>.json

Each job is a transient run of 60 sampling periods from the DC operating point (CLK low at t = 0: tracked and settled). Per period the stored result holds the differential voltage of the two
sampling capacitors when the switch opens (the residual left of the previous sample's step `dv`, volts), the differential pin voltage and the pin common mode at that instant; and the last
period's waveforms. `models/u45_adc.py` reads them; the build never runs LTspice.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
JOBS = ROOT / "analysis" / "if_adc" / "build" / "adc_settle_jobs.json"
OUT = HERE / "adc_settle"
COMMITTED_DECK = HERE / "adc_settle.cir"


def plan() -> int:
    for p in (ROOT, ROOT / "tools"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from analysis.if_adc.models import u45_adc as U
    jobs = U.settle_jobs()
    JOBS.parent.mkdir(parents=True, exist_ok=True)
    JOBS.write_text(json.dumps(jobs, indent=1))
    COMMITTED_DECK.write_text(next(j for j in jobs if "typ_2m" in j["names"])["deck"])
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
    from _ltspice import interp3
    rr = RawRead(raw_path)
    names = {n.lower(): n for n in rr.get_trace_names()}
    t = np.abs(np.asarray(rr.get_trace("time").get_wave(0), dtype=float))
    nd = job["nodes"]
    w = {k: np.asarray(rr.get_trace(names[f"v({nd[k]})".lower()]).get_wave(0), dtype=float) for k in ("cap_p", "cap_m", "pin_p", "pin_m")}
    tp, tl = nd["period_ns"] * 1e-9, nd["tl_ns"] * 1e-9
    n = job["cycles"]
    if t[-1] < n * tp * (1 - 1e-9):
        raise RuntimeError(f"run ended at {t[-1]:.6g} s of {n * tp:.6g} s")
    tk = tl + tp * np.arange(n - 1)                                    # the instants the switch opens (CLK starts to rise), one per period after the first track phase
    cap = interp3(t, w["cap_p"], tk) - interp3(t, w["cap_m"], tk)
    pin = interp3(t, w["pin_p"], tk) - interp3(t, w["pin_m"], tk)
    cm = 0.5 * (interp3(t, w["pin_p"], tk) + interp3(t, w["pin_m"], tk))
    t0 = (n - 2) * tp + tl                                              # last full period: from the end of the previous track phase
    tq = t0 + np.arange(0.0, tp, 0.25e-9)
    wave = {"t_ns": [round(float(x * 1e9), 3) for x in tq - t0], "cap_diff_v": [round(float(x), 7) for x in interp3(t, w["cap_p"], tq) - interp3(t, w["cap_m"], tq)],
            "pin_diff_v": [round(float(x), 7) for x in interp3(t, w["pin_p"], tq) - interp3(t, w["pin_m"], tq)]}
    return {"residual_v": [float(x) for x in cap], "pin_diff_v": [float(x) for x in pin], "pin_cm_v": [float(x) for x in cm], "last_cycle": wave,
            "cm_min_v": float(np.min(0.5 * (w["pin_p"] + w["pin_m"]))), "cm_max_v": float(np.max(0.5 * (w["pin_p"] + w["pin_m"])))}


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
