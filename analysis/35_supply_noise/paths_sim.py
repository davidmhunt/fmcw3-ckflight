"""ana-05 step 2: the LTspice stage of the supply-noise paths. Runs every netlist of sim/paths_cases.json (the typical corner of each
path and the worst corner of each tap, written by paths.py) in LTspice and writes sim/paths_sim.json: the complex node voltages of the
taps at every frequency of the `.ac dec 40 1k 100Meg` sweep, and the hash of each netlist run. A test compares them with the nodal
solution of paths.py (a second method) and fails when the hashes differ from the netlists paths.py writes now.

    ./run --sim-batch python3 -u analysis/35_supply_noise/paths_sim.py [--cold] [--jobs N]
    ./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_3V0.asc        (open one path's typical corner to probe it)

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
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "analysis" / "34_if_adc"))
import adc_input_sim as A  # noqa: E402  (the LTspice backend and the AC raw splitter of ana-04)

SIM = HERE / "sim"
CACHE = HERE / "build" / "cache" / "sim"
VERSION = "supply-1"


def make_runner():
    import analysis_kit
    return analysis_kit.SimRunner(CACHE, VERSION, A.Backend())


def run_cases(cases, jobs=3, cold=False):
    if cold and CACHE.exists():
        shutil.rmtree(CACHE)
    R = make_runner()
    keys = list(cases)
    R.run(cases[keys[0]], None)          # the first run alone: several LTspice starts at once on a cold Wine prefix race to start the server
    outs = R.pmap(lambda k: R.run(cases[k], None), keys, jobs=jobs, label="ac", est_s=5)
    res = {"version": VERSION, "cases": {}}
    for k, r in zip(keys, outs):
        nodes = sorted({n[:-3] for n in r if n.startswith("v(") and n.endswith(".re")})
        res["cases"][k] = {"sha": hashlib.sha256(cases[k].encode()).hexdigest()[:16], "f_hz": np.asarray(r["t"]).round(3).tolist(),
                           "nodes": {n: {"re": r[n + ".re"].astype(float).tolist(), "im": r[n + ".im"].astype(float).tolist()}
                                     for n in nodes}, "log_warn": bool(r["log_warn"])}
    res["ltspice_runs"], res["cache_hits"] = R.stats["runs"], R.stats["hits"]
    (SIM / "paths_sim.json").write_text(json.dumps(res) + "\n")
    print("wrote sim/paths_sim.json; %s" % R.summary())
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cold", action="store_true", help="empty the run cache first")
    ap.add_argument("--jobs", type=int, default=3, help="parallel LTspice jobs, at most 4")
    a = ap.parse_args(argv)
    return run_cases(json.loads((SIM / "paths_cases.json").read_text()), a.jobs, a.cold)


if __name__ == "__main__":
    sys.exit(main())
