"""ana-05 step 4: the LTspice stage of the PA load step. Runs the netlists of sim/loadstep_cases.json (the typical corner and the worst corners of
the regulated and the dropout state, written by loadstep.py) as a transient over twelve chirp periods and writes sim/loadstep_sim.json: the last
period of the five rail voltages on a uniform grid, and the hash of each netlist run. A test compares them with the frequency-domain solution of
loadstep.py (a second method) and fails when the hashes differ from the netlists loadstep.py writes now.

    ./run --sim-batch python3 -u analysis/35_supply_noise/loadstep_sim.py [--cold] [--jobs N]
    ./run --sim-gui ltspice analysis/35_supply_noise/sim/loadstep_typ.asc        (open the typical corner to probe it)

Every distinct netlist runs once and is cached by its hash in build/cache/sim/ (--cold empties it); at most 4 jobs at a time.
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import paths_sim as PS  # noqa: E402  (the LTspice backend, the cache and the runner of the AC stage)

SIM = HERE / "sim"


def run_cases(meta, cases, jobs=3, cold=False):
    nodes = meta["nodes"]
    if cold and PS.CACHE.exists():
        shutil.rmtree(PS.CACHE)
    R = PS.make_runner()
    keys = list(cases)
    texts = {k: (SIM / f"loadstep_{k}.cir").read_text() for k in keys}
    R.run(texts[keys[0]], [f"v({n})" for n in nodes])      # the first alone: a cold Wine prefix races when several start at once
    outs = R.pmap(lambda k: R.run(texts[k], [f"v({n})" for n in nodes]), keys, jobs=jobs, label="tran", est_s=60)
    period = meta["period_s"]
    grid = np.arange(meta["samples"]) * period / meta["samples"]
    res = {"cases": {}}
    for k, r in zip(keys, outs):
        t = np.asarray(r["t"], float)
        t0 = float(t[0])        # the saved window (the last period): its first time, absolute or relative to the start of the save
        res["cases"][k] = dict(sha=hashlib.sha256(texts[k].encode()).hexdigest()[:16], log_warn=bool(r["log_warn"]), period_s=period,
                               nodes={n: np.interp(t0 + grid, t, np.asarray(r[f"v({n})"], float)).tolist() for n in nodes})
    res["ltspice_runs"], res["cache_hits"] = R.stats["runs"], R.stats["hits"]
    (SIM / "loadstep_sim.json").write_text(json.dumps(res) + "\n")
    print("wrote sim/loadstep_sim.json; %s" % R.summary())
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cold", action="store_true", help="empty the run cache first")
    ap.add_argument("--jobs", type=int, default=3, help="parallel LTspice jobs, at most 4")
    a = ap.parse_args(argv)
    d = json.loads((SIM / "loadstep_cases.json").read_text())
    return run_cases(d["meta"], d["cases"], a.jobs, a.cold)


if __name__ == "__main__":
    sys.exit(main())
