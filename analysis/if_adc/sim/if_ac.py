#!/usr/bin/env python3
"""LTspice runs of the IF network (IFA-01), in the two halves the sim image needs (it has no yaml, so it cannot read the netlist itself).

    ./run uv run python analysis/if_adc/sim/if_ac.py --plan          # tools image: write build/if_ac_jobs.json and the committed sim/if_ac.cir
    ./run --sim-batch python3 analysis/if_adc/sim/if_ac.py --run     # sim image: run every job with no stored result, store sim/ltspice/<key>.json
    ./run --sim-batch python3 analysis/if_adc/sim/if_ac.py --run --only KEY ...

Each result file holds the frequency axis and the differential voltage at the converter pins (magnitude in dB and phase in degrees, per
1 V of differential open-circuit mixer voltage, per channel in the deck). `models/if_network.py` reads them; the build never runs LTspice.
The jobs are the typical case of both channels (`sim/if_ac.cir`), and per channel the typical case and the corners the nodal search found.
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
JOBS = ROOT / "analysis" / "if_adc" / "build" / "if_ac_jobs.json"
OUT = HERE / "ltspice"
COMMITTED_DECK = HERE / "if_ac.cir"


def plan() -> int:
    for p in (ROOT, ROOT / "tools"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from analysis.if_adc.models import if_network as N
    jobs = N.jobs(None)
    for ch in N.CHANNELS:
        jobs += N.jobs(ch, N.search(N.build(ch))["extremes"])
    seen, uniq = set(), []
    for j in jobs:
        if j["key"] not in seen:
            seen.add(j["key"])
            uniq.append(j)
    JOBS.parent.mkdir(parents=True, exist_ok=True)
    JOBS.write_text(json.dumps(uniq, indent=1))
    COMMITTED_DECK.write_text(uniq[0]["deck"])
    for old in OUT.glob("*.json"):                       # a result whose circuit no longer exists is dropped
        if old.stem not in seen:
            old.unlink()
    todo = [j["key"] for j in uniq if not (OUT / f"{j['key']}.json").is_file()]
    print(f"{len(uniq)} jobs, {len(todo)} with no stored result; wrote {JOBS.relative_to(ROOT)} and {COMMITTED_DECK.relative_to(ROOT)}")
    return 0


def run(only: list[str]) -> int:
    import numpy as np
    work = pathlib.Path(tempfile.mkdtemp(prefix="ifac_"))
    prefix = pathlib.Path(os.environ.get("LTSPICE_PREFIX", "/opt/wineprefix"))
    lt_dir = prefix / "drive_c/Program Files/ADI/LTspice"
    pre = work / "wineprefix"
    pre.mkdir(parents=True, exist_ok=True)
    for q in list(prefix.iterdir()):                      # the baked prefix belongs to root: link its top level into one this user owns
        link = pre / q.name
        if not link.exists() and not link.is_symlink():
            link.symlink_to(q)
    os.environ.update(WINEPREFIX=str(pre), WINEDEBUG="-all", USER="root", LTSPICEFOLDER=str(lt_dir), LTSPICEEXECUTABLE="LTspice.exe")
    from spicelib import RawRead, SimRunner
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
        rawf, logf = runner.run_now(str(net), run_filename=f"{key}.net", timeout=300)
        raw = d / f"{key}.raw"
        if not raw.exists():
            log = pathlib.Path(logf).read_text(errors="replace") if logf and pathlib.Path(logf).exists() else ""
            raise RuntimeError(f"no raw file for {key} ({j['names']}); log: {log[-1500:]}")
        rr = RawRead(str(raw))
        if not rr.get_trace_names():
            log = pathlib.Path(logf).read_text(errors="replace") if logf and pathlib.Path(logf).exists() else ""
            raise RuntimeError(f"LTspice aborted {key} ({j['names']}); log: {log[-2500:]}")
        names = {n.lower(): n for n in rr.get_trace_names()}
        f = np.abs(np.real(np.asarray(rr.get_trace(rr.get_trace_names()[0]).get_wave(0))))
        res = {"key": key, "names": j["names"], "channel": j["channel"], "freq_hz": [float(x) for x in f], "channels": []}
        for (a, b) in j["saves"]:
            va = np.asarray(rr.get_trace(names[f"v({a})".lower()]).get_wave(0))
            vb = np.asarray(rr.get_trace(names[f"v({b})".lower()]).get_wave(0))
            v = va - vb
            res["channels"].append({"nodes": [a, b], "mag_db": [float(x) for x in 20 * np.log10(np.abs(v))], "phase_deg": [float(x) for x in np.degrees(np.angle(v))]})
        dest.write_text(json.dumps(res))
        print(f"stored {dest.relative_to(ROOT)} ({j['names']}, {len(f)} points)")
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
