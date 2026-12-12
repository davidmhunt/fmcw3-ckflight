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

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import analysis_kit  # noqa: E402

CACHE = HERE / "build" / "cache" / "sim"
VERSION = "seq-cache-3"          # bump when what is stored per case changes
MAX_JOBS = analysis_kit.MAX_JOBS


class _Backend:
    """powerup_sim.py as the simulator of tools/analysis_kit.SimRunner (imported late: it needs spicelib and Wine)."""

    @property
    def _p(self):
        sys.path.insert(0, str(HERE))
        import powerup_sim as P
        return P

    @property
    def work(self):
        return self._p.WORK

    def setup(self):
        self._p.setup_wine()

    def run(self, text, label, timeout=300.0, ton_us=80.0):
        return self._p.run(text, label, ton_us=ton_us, timeout=timeout)

    def time_axis(self, raw):
        return self._p.time_axis(raw)


def _extra(text, ton_us=80.0):
    return ("ton=%g\n" % ton_us).encode() if ".include lp5907.lib" in text else b""


RUNNER = analysis_kit.SimRunner(CACHE, VERSION, _Backend(), key_extra=_extra)
STATS = RUNNER.stats
Raw = analysis_kit.Raw
ensure_wine, pmap, summary = RUNNER.ensure, RUNNER.pmap, RUNNER.summary


def key(text: str, ton_us: float = 80.0) -> str:
    return RUNNER.key(text, ton_us=ton_us)


def cached(text: str, ton_us: float = 80.0):
    return RUNNER.cached(text, ton_us=ton_us)


def run(text: str, names=None, ton_us: float = 80.0, timeout: float = 300.0) -> dict:
    return RUNNER.run(text, names, timeout=timeout, ton_us=ton_us)


def run_raw(text: str, ton_us: float = 80.0, timeout: float = 300.0):
    return RUNNER.run_raw(text, timeout=timeout, ton_us=ton_us)
