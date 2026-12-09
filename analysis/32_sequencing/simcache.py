"""One LTspice run cache for analysis/32_sequencing, keyed by the hash of the netlist (ana-02 audit, run time).

Every simulated case of startup.py, powerup.py, options.py and port.py goes through `run()`: the netlist text (with the
LP5907 turn-on time it includes and the version of this reader) is hashed, and a case whose hash is in the cache is read
from it instead of simulated. So the board as built is simulated once and shared by powerup.py, options.py and port.py, and
a rerun after an unrelated edit simulates nothing. The cache is `analysis/32_sequencing/build/cache/sim/` (gitignored); a
"cold" run is one with that folder empty (`--cold` on run.py clears it).

`pmap()` runs cases in parallel, at most 4 at a time (the goal's run-time rule; 3 by default), and prints an estimate.
LTspice runs in the fmcw3-sim image under Wine (`./run --sim-batch ...`); `setup_wine()` is done before spicelib is imported.
"""
from __future__ import annotations

import hashlib
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CACHE = HERE / "build" / "cache" / "sim"
VERSION = "seq-cache-3"          # bump when what is stored per case changes
MAX_JOBS = 4
STATS = {"runs": 0, "hits": 0, "sim_s": 0.0}
_LOCK = threading.Lock()
_WINE = {"done": False}


def _P():
    sys.path.insert(0, str(HERE))
    import powerup_sim as P
    return P


def ensure_wine():
    with _LOCK:
        if not _WINE["done"]:
            P = _P()
            P.setup_wine()
            P.WORK.mkdir(parents=True, exist_ok=True)
            _WINE["done"] = True


def key(text: str, ton_us: float = 80.0) -> str:
    h = hashlib.sha256()
    h.update(VERSION.encode())
    h.update(("ton=%g\n" % ton_us).encode() if ".include lp5907.lib" in text else b"")
    h.update(text.encode())
    return h.hexdigest()[:24]


def cached(text: str, ton_us: float = 80.0):
    p = CACHE / (key(text, ton_us) + ".npz")
    return p if p.exists() else None


def run(text: str, names=None, ton_us: float = 80.0, timeout: float = 300.0) -> dict:
    """{"t": [...], name: [...], "log_warn": bool} of one netlist; from the cache when the same netlist ran before.
    `names` are the traces to keep (None: every trace of the .save list)."""
    k = key(text, ton_us)
    p = CACHE / (k + ".npz")
    if p.exists():
        with _LOCK:
            STATS["hits"] += 1
        z = np.load(p, allow_pickle=False)
        out = {n: z[n] for n in z.files}
        out["log_warn"] = bool(out.pop("_log_warn", np.array(False)))
        return out
    ensure_wine()
    P = _P()
    t0 = time.time()
    raw, log = P.run(text, "c" + k[:16], ton_us=ton_us, timeout=timeout)
    t = P.time_axis(raw)
    have = {n.lower(): n for n in raw.get_trace_names()}
    want = names or [n for n in raw.get_trace_names()[1:]]
    out = {"t": t}
    for n in want:
        out[n] = np.real(np.asarray(raw.get_trace(have[n.lower()]).get_wave(0))).astype(np.float32)
    import re
    warn = bool(re.search(r"timestep too small|singular matrix", log, re.I))
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, _log_warn=np.array(warn), **out)
    os.replace(tmp, p)
    with _LOCK:
        STATS["runs"] += 1
        STATS["sim_s"] += time.time() - t0
    # the raw file is not kept: the cache holds the traces
    try:
        d = P.WORK / ("c" + k[:16])
        for f in d.glob("*.raw"):
            f.unlink()
    except OSError:
        pass
    out["log_warn"] = warn
    return out


class _Trace:
    def __init__(self, a):
        self.a = a

    def get_wave(self, i=0):
        return self.a


class Raw:
    """A cached run in the shape of a spicelib RawRead (get_trace_names, get_trace().get_wave()), for code written for P.run."""
    def __init__(self, d: dict):
        self.d = {("time" if k == "t" else k): np.asarray(v, dtype=float) for k, v in d.items() if k != "log_warn"}
        self.low = {k.lower(): k for k in self.d}

    def get_trace_names(self):
        return list(self.d)

    def get_trace(self, name):
        return _Trace(self.d[self.low[name.lower()]])


def run_raw(text: str, ton_us: float = 80.0, timeout: float = 300.0):
    """(Raw, log_warn) of one netlist through the cache."""
    r = run(text, None, ton_us=ton_us, timeout=timeout)
    return Raw(r), r["log_warn"]


def pmap(fn, items, jobs: int = 3, label: str = "", est_s: float = 0.0):
    """fn over items, `jobs` at a time (never above 4); prints how many are cached and an estimate for the rest."""
    items = list(items)
    jobs = max(1, min(MAX_JOBS, int(jobs)))
    if label:
        print("%s: %d cases, %d jobs%s" % (label, len(items), jobs,
              (", about %.0f s if none is cached" % (est_s * len(items) / jobs)) if est_s else ""), flush=True)
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        return list(ex.map(fn, items))


def summary() -> str:
    return "LTspice runs %d (%.0f s of simulator time), cache hits %d" % (STATS["runs"], STATS["sim_s"], STATS["hits"])
