"""The thinning and statistics of the stored transient results (`sim/tran.py`), on synthetic waveforms, and the size of the stored results."""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.sequencing.sim import tran as TRAN

SIM = pathlib.Path(__file__).resolve().parents[1] / "sim"


def test_thinned_waveform_stays_within_the_tolerance_at_every_grid_time():
    t = np.linspace(0, 0.1, 10001)
    v = 3.3 * (1 - np.exp(-t / 0.005)) + 0.3 * np.exp(-((t - 0.04) / 0.002) ** 2)          # a rise with a bump
    idx = TRAN.thin(t, [v])
    assert len(idx) < 300 and idx[0] == 0 and idx[-1] == len(t) - 1
    assert np.max(np.abs(np.interp(t, t[idx], v[idx]) - v)) <= TRAN.EPS_V
    assert int(np.argmax(v)) in idx                                                       # the maximum itself is kept


def test_statistics_come_from_the_full_run():
    t = np.linspace(0, 1, 1001)
    v = np.where(t < 0.5, 0.0, 1.0) + 0.002 * np.sin(2000 * t)                           # settled to 1 V with 2 mV of ripple in the last 5 %
    a, b = v, 0.5 * np.ones_like(t)
    s = TRAN.stats_of(t, {"a": a, "b": b}, [("a", "b", 0.2)])
    assert abs(s["probes"]["a"]["final"] - 1.0) < 1e-3 and abs(s["probes"]["a"]["dev"] - 0.002) < 3e-4
    assert abs(s["pairs"]["a-b"]["t_over"] - 0.5) < 2e-3 and abs(s["pairs"]["a-b"]["max"] - 0.502) < 1e-3


def test_stored_results_are_small():
    size = {d.name: sum(f.stat().st_size for f in d.glob("*.json")) for d in SIM.iterdir() if d.is_dir() and d.name != "__pycache__"}
    assert size["powerup"] < 1_000_000, size                       # the power-up results were 6.3 MB before the thinning
    n = {d.name: len(list(d.glob("*.json"))) for d in SIM.iterdir() if d.is_dir() and d.name != "__pycache__"}
    # the removal runs were 22 (about 96 kB each, 2.1 MB); each corner is now run with the PA on and with the PA off (44), so the total scales with the number of runs, not with a fixed 3 MB
    assert all(size[k] / n[k] < 110_000 for k in size), (size, n)
    assert sum(size.values()) < 5_500_000, size
    for d in SIM.iterdir():
        if d.is_dir() and d.name != "__pycache__":
            for f in d.glob("*.json"):
                r = json.loads(f.read_text())
                assert "stats" in r and r["eps_v"] in (TRAN.EPS_V, 0.008, 0.01) and len(r["t_s"]) < r["n_grid"]
