"""brd-08 step 4, hand check of CLK-03 (VCO tuning, chirp tracking, repetition) from the sheets and the netlist, no model calls.

Hand method. Tuning voltage: the HMC431LP4 25 C tuning curve read at its band edges (5.60 GHz at 2.15 V, 5.90 GHz at 4.88 V, sheet p2),
moved by the 0.8 MHz/C drift (p1) over -40 to +85 C divided by the local gain (about 134 MHz/V near 2.2 V, 100 MHz/V near 4.9 V off the
sensitivity chart); the charge pump sees VTUNE / G with G = 1 + R6 / R5 = 2. Tracking: for a frequency ramp rho = BW / T the loop of C1 + C2
must hold an average charge-pump current I = (C1 + C2) d(VTUNE / G)/dt = (C1 + C2) rho / (Kv G), i.e. a phase error I / ICP of a cycle of the PFD.
Repetition: 1 / (ramp + delay) against 4 v / lambda at v = 15 m/s, 5.75 GHz (limits.yaml prf_min_any_beam_hz).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.clocks.models import chirp as CH  # noqa: E402

ICP = 15 / 16 * 25.5 / 5490.0
CTOT = 220e-12 + 2.2e-9
G = 1 + 4700.0 / 4700.0
C_LIGHT = 299792458.0
PRF_MIN = 4 * 15.0 / (C_LIGHT / 5.75e9)
CHIRPS = {"asbuilt": (800e6, 100e-6, 10e-6), "host250": (800e6, 250e-6, 10e-6), "planning": (300e6, 1000e-6, 10e-6)}
# 25 C tuning curve at the band edges (sheet p2) and the gain there (sensitivity chart)
V56, V59, KV56, KV59 = 2.15, 4.88, 134e6, 100e6
DRIFT = 0.8e6


def _hand_phase_time(chirp: str, pfd_hz: float, kv: float = 134e6) -> float:
    bw, ramp, _ = CHIRPS[chirp]
    rho = bw / ramp
    i_avg = CTOT * rho / (kv * G)
    return i_avg / ICP / pfd_hz        # seconds of PFD timing error: (I / ICP) of one PFD period


@pytest.mark.handcheck("CLK-03")
def test_hand_tuning_range_tracking_and_repetition():
    # (1) planning chirp tuning voltage over temperature: cold the VCO is faster (lower V), hot slower
    v_lo = V56 - (65 * DRIFT) / 160e6        # gain rises to 160 MHz/V as VTUNE falls to 1.8 V
    v_hi = V59 + (60 * DRIFT) / KV59
    assert abs(v_lo - 1.82) < 0.05 and abs(v_hi - 5.41) < 0.1
    # inside U7's output range (0.095 to 9.46 V on a 10 V rail) and the VCO's 0 to 10 V; the charge pump sees half of it
    assert 0.095 < v_lo and v_hi < 9.46
    assert 0.5 < v_lo / G and v_hi / G < 4.27           # inside the ADF4158's specified compliance window (p4)
    # (2) tracking: a phase error, in time, far under one PFD period for every chirp at both PFDs; the 40 MHz value is half the 20 MHz one
    for chirp in CHIRPS:
        t40, t20 = _hand_phase_time(chirp, 40e6), _hand_phase_time(chirp, 20e6)
        assert math.isclose(t20, 2 * t40, rel_tol=1e-9) and t40 < 25e-9
    assert math.isclose(_hand_phase_time("asbuilt", 40e6) * 1e9, 0.41, abs_tol=0.01)
    assert math.isclose(_hand_phase_time("planning", 40e6) * 1e9, 0.0155, abs_tol=0.001)
    # (3) repetition: the as-built 9091 Hz and the 250 us chirp pass the Doppler need, the 1 ms planning chirp is 990 Hz and does not
    assert math.isclose(PRF_MIN, 1150.8, abs_tol=0.1)
    rep = {k: 1 / (v[1] + v[2]) for k, v in CHIRPS.items()}
    assert math.isclose(rep["asbuilt"], 9090.9, abs_tol=0.1) and math.isclose(rep["host250"], 3846.2, abs_tol=0.1)
    assert math.isclose(rep["planning"], 990.1, abs_tol=0.1) and rep["planning"] < PRF_MIN < rep["host250"]


def test_hand_values_agree_with_the_model():
    res = CH.analyse()
    rows = {(r["case"], r["id"]): r for r in res["rows"]}
    assert math.isclose(res["prf_min_hz"], PRF_MIN, rel_tol=1e-4)
    for chirp in CHIRPS:
        assert math.isclose(rows[(f"{chirp}@main", "repetition")]["value"], 1 / (CHIRPS[chirp][1] + CHIRPS[chirp][2]), rel_tol=1e-4)
        for case, pfd in ((f"{chirp}@main", 40e6), (f"{chirp}@special", 20e6)):
            model_ns = rows[(case, "ramp_phase")]["value"]
            hand_ns = _hand_phase_time(chirp, pfd) * 1e9
            # the model's worst corner takes the lowest gain along the sweep and ICP -7.5 %, so it sits above the 134 MHz/V hand value, by at most 1.5x
            assert hand_ns * 0.95 < model_ns < hand_ns * 1.5, (case, hand_ns, model_ns)
    t = rows[("planning@main", "vtune")]["note"]
    assert "1.82 V at 5.600 GHz" in t and "5.41 V at 5.900 GHz" in t
