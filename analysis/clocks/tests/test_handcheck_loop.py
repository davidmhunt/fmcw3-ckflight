"""brd-08 step 3, hand check of CLK-01 (PLL loop stability), a second method that does not call the model.

Method: the classic third-order charge-pump loop in closed form. With the netlist parts C14 = 220 pF (C1), C10 = 2.2 nF (C2), R4 = 1 k (R), the
U7 gain G = 1 + R6 / R5 = 1 + 4.7 k / 4.7 k = 2 (R7 = 0, C29 not fitted), and K = ICP Kv / N (ICP = 15/16 x 25.5 / 5.49 k = 4.355 mA at code 14,
Kv in Hz/V read off the HMC431LP4 sensitivity chart, N = f / fPFD):
    |T(jw)| = K G sqrt(1 + (w T1)^2) / (w^2 Ctot sqrt(1 + (w T2)^2)),  T1 = R C2,  T2 = R C1 C2 / (C1 + C2),  PM = 180 - 180 + atan(w T1) - atan(w T2)
The crossover is found by bisection. The lags the closed form leaves out are added by hand: U7 (TLV172, GBW 10 MHz, closed-loop pole at
GBW / G = 5 MHz), the half-period delay of the PFD/charge pump (half of each case's PFD period: 12.5 ns at 40 MHz, 25 ns at 20 MHz) and the 4 pF the VTUNE port adds to C14. Kv values are the
sensitivity chart readings (about 134 MHz/V at 5.60 GHz, 25 C; 160 MHz/V at 5.60 GHz and -40 C where the VCO sits lower on the curve).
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

from analysis.clocks.models import loop as LOOP  # noqa: E402

ICP = 15 / 16 * 25.5 / 5490.0
C1, C2, R, R5, R6 = 220e-12, 2.2e-9, 1000.0, 4700.0, 4700.0
PORT_C, GBW = 4e-12, 10e6


def _closed_form(k: float, c1: float = C1, c2: float = C2, r: float = R, g: float = 2.0) -> tuple[float, float]:
    t1, t2, ct = r * c2, r * c1 * c2 / (c1 + c2), c1 + c2

    def mag(w):
        return k * g * math.sqrt(1 + (w * t1) ** 2) / (w * w * ct * math.sqrt(1 + (w * t2) ** 2))

    lo, hi = 2 * math.pi * 1e3, 2 * math.pi * 1e9
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if mag(mid) > 1 else (lo, mid)
    w = math.sqrt(lo * hi)
    return w / (2 * math.pi), math.degrees(math.atan(w * t1) - math.atan(w * t2))


def _hand_margin(f_ghz: float, kv: float, pfd_hz: float, c1: float = C1 + PORT_C, c2: float = C2, r: float = R, g: float = 2.0, icp: float = ICP):
    n = f_ghz * 1e9 / pfd_hz
    k = icp * kv / n
    fc, pm = _closed_form(k, c1, c2, r, g)
    extra = math.degrees(math.atan(fc / (GBW / g))) + 360 * fc * 0.5 / pfd_hz        # the PFD samples: a delay of half its own period (12.5 ns at 40 MHz, 25 ns at 20 MHz)
    return fc, pm - extra, k


@pytest.mark.handcheck("CLK-01")
def test_hand_loop_margin_at_40_and_20_mhz():
    assert math.isclose(g := 1 + R6 / R5, 2.0)
    assert math.isclose(ICP * 1e3, 4.3545, abs_tol=1e-3)
    # typical, 5.60 GHz at 25 C, Kv = 134 MHz/V
    fc40, pm40, k40 = _hand_margin(5.60, 134.1e6, 40e6)
    fc20, pm20, k20 = _hand_margin(5.60, 134.1e6, 20e6)
    assert math.isclose(k40, 4172, rel_tol=2e-3) and math.isclose(k20, k40 / 2, rel_tol=1e-9)    # N doubles, the gain halves
    assert 700e3 < fc40 < 950e3 and 20 < pm40 < 30          # positive but under the 45 degree reference at 40 MHz
    assert fc20 < fc40 and pm20 > pm40 and pm20 > 33        # halving the gain moves the crossover down and gives more margin
    # worst corner of the band: -40 C, Kv 160 MHz/V, ICP +7.5 %, C14 +5 %, C10 -2 %, R4 +1 %, R6 +1 %
    g_w = 1 + R6 * 1.01 / R5
    wfc40, wpm40, _ = _hand_margin(5.60, 159.9e6, 40e6, (C1 * 1.05) + PORT_C, C2 * 0.98, R * 1.01, g_w, ICP * 1.075)
    wfc20, wpm20, _ = _hand_margin(5.60, 159.9e6, 20e6, (C1 * 1.05) + PORT_C, C2 * 0.98, R * 1.01, g_w, ICP * 1.075)
    assert 0 < wpm40 < pm40 and wpm20 > wpm40 and wpm40 < 45
    # as built the sweep starts at 5.20 GHz, Kv 378 MHz/V: the loop has no margin at 40 MHz (and little at 20 MHz)
    _, pm_ab40, _ = _hand_margin(5.20, 378.4e6, 40e6)
    _, pm_ab20, _ = _hand_margin(5.20, 378.4e6, 20e6)
    assert pm_ab40 < 5 and pm_ab20 < 20


def test_hand_loop_margin_agrees_with_the_model():
    res = LOOP.analyse()
    c = res["cases"]
    for key, pfd, f_ghz, kv in (("band@main", 40e6, 5.60, 134.1379e6), ("band@special", 20e6, 5.60, 134.1379e6),
                                ("asbuilt@main", 40e6, 5.20, 378.3766e6), ("asbuilt@special", 20e6, 5.20, 378.3766e6)):
        fc, pm, _ = _hand_margin(f_ghz, kv, pfd)
        t = c[key]["typ"]
        # with the PFD delay as half of each case's own period (the model's A-PFD) the two methods agree within 0.6 degrees; 2 degrees allows
        # for what the hand method lumps (U7's second pole, the tune-port inductance)
        tol = 2.0
        assert abs(pm - t["pm"]) < tol, (key, pm, t["pm"])
        assert abs(fc / t["fc"] - 1) < 0.03, (key, fc, t["fc"])
    # worst corner, band: the model's worst sits at -40 C, 5.60 GHz
    g_w = 1 + R6 * 1.01 / R5
    for key, pfd in (("band@main", 40e6), ("band@special", 20e6)):
        fc, pm, _ = _hand_margin(5.60, 159.9048e6, pfd, C1 * 1.05 + PORT_C, C2 * 0.98, R * 1.01, g_w, ICP * 1.075)
        w = c[key]["worst"]
        assert abs(pm - w["pm"]) < 2.0, (key, pm, w["pm"])      # the model's worst also has Cj 18 pF and A0 115 dB, which the hand method omits
        assert abs(fc / w["fc"] - 1) < 0.03
