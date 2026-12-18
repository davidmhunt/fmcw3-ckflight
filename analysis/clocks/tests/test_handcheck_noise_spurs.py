"""brd-08 step 5, hand checks of CLK-04 (intrinsic phase noise) and CLK-07 (PLL spur positions), no model calls.

CLK-04 by hand, inside the loop bandwidth (offsets 1 to 100 kHz, where the closed loop passes the synthesiser's own noise as it is): the
ADF4158 sheet (p5) gives a normalised floor of -216 dBc/Hz and a 1/f figure of -110 dBc/Hz at 10 kHz and 1 GHz, with
    PN_floor = -216 + 10 log fPFD + 20 log N,    PN_1/f = -110 + 10 log (10 kHz / f) + 20 log (fRF / 1 GHz).
The two add as powers. The model also adds Y2, U6, R4/U7 and the VCO, so it must lie at or above the hand sum, by at most the stated margin.
CLK-07 by hand: integer-boundary crossings are the multiples of fPFD inside the sweep; sidebands sit at fRF +- k fPFD; a crossing lasts about
2 fc / slope (the carrier is within a loop bandwidth of the boundary), fc from the closed-form loop of the CLK-01 hand check (0.83 MHz at 40 MHz).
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

from analysis.clocks.models import phase_noise as PN  # noqa: E402
from analysis.clocks.models import pll_spurs as SP  # noqa: E402


def _hand_pn(f_rf_hz: float, pfd_hz: float, off_hz: float) -> float:
    n = f_rf_hz / pfd_hz
    floor = -216 + 10 * math.log10(pfd_hz) + 20 * math.log10(n)
    flick = -110 + 10 * math.log10(10e3 / off_hz) + 20 * math.log10(f_rf_hz / 1e9)
    return 10 * math.log10(10 ** (floor / 10) + 10 ** (flick / 10))


def _crossings(f_lo: float, f_hi: float, pfd: float) -> int:
    return math.floor(f_hi / pfd + 1e-9) - math.ceil(f_lo / pfd - 1e-9) + 1


@pytest.mark.handcheck("CLK-04")
def test_hand_inband_phase_noise_of_the_synthesiser():
    # floor at 5.75 GHz: 40 MHz -> N = 143.75, -216 + 76.02 + 43.15 = -96.83; 20 MHz -> N = 287.5, -216 + 73.01 + 49.17 = -93.82
    assert math.isclose(-216 + 10 * math.log10(40e6) + 20 * math.log10(143.75), -96.83, abs_tol=0.01)
    assert math.isclose(-216 + 10 * math.log10(20e6) + 20 * math.log10(287.5), -93.82, abs_tol=0.01)
    # a lower PFD costs 3 dB of floor (N doubles: +6 dB, PFD halves: -3 dB); the 1/f term does not depend on it
    assert math.isclose(_hand_pn(5.75e9, 20e6, 1e5) - _hand_pn(5.75e9, 40e6, 1e5), 2.7, abs_tol=0.1)   # the floor alone moves 3.0 dB, diluted by the 1/f term
    assert math.isclose(_hand_pn(5.75e9, 40e6, 1e3), -84.5, abs_tol=0.1)
    assert math.isclose(_hand_pn(5.75e9, 40e6, 1e4), -92.7, abs_tol=0.1)
    # noise falls with offset in the 1/f region, and flattens to the floor above about 30 kHz
    assert _hand_pn(5.75e9, 40e6, 1e3) > _hand_pn(5.75e9, 40e6, 1e4) > _hand_pn(5.75e9, 40e6, 1e5)
    assert abs(_hand_pn(5.75e9, 40e6, 1e6) - (-96.83)) < 0.1
    # the free-running VCO at 100 kHz is -102 dBc/Hz (HMC431LP4 p1); the loop suppresses it where it is above the synthesiser floor,
    # so at 100 kHz the output is within 1.5 dB of the synthesiser alone, which is some 5 dB above the VCO's own noise
    assert _hand_pn(5.75e9, 40e6, 1e5) > -102 + 4


def test_hand_phase_noise_agrees_with_the_model():
    res = PN.analyse()
    rows = {(r["case"], r["id"]): r["value"] for r in res["rows"]}
    for case, pfd in (("main", 40e6), ("special", 20e6)):
        for off in (1000, 10000, 100000):
            hand = _hand_pn(5.75e9, pfd, off)
            model = rows[(f"band5.75@{case}", f"pn_{off}")]
            # the model also has the reference (Y2, U6), R4/U7 and the VCO: it is never below the synthesiser alone, and within 1.5 dB of it
            assert hand - 0.2 < model < hand + 1.5, (case, off, hand, model)


@pytest.mark.handcheck("CLK-07")
def test_hand_spur_positions_and_boundary_crossings():
    # integer-boundary crossings: multiples of fPFD between start and stop
    assert _crossings(5.60e9, 5.90e9, 40e6) == 8            # 140 ... 147 (5.88 GHz)
    assert _crossings(5.60e9, 5.90e9, 20e6) == 16           # 280 ... 295
    assert _crossings(5.20e9, 6.00e9, 40e6) == 21           # 130 ... 150
    assert _crossings(5.20e9, 6.00e9, 20e6) == 41           # 260 ... 300
    # the sidebands at fRF +- k fPFD for the band edges: at 40 MHz the first pair of the planning chirp spans 5.56 to 5.94 GHz
    assert math.isclose(5.60 - 0.040, 5.560) and math.isclose(5.90 + 0.040, 5.940) and math.isclose(5.90 + 2 * 0.020, 5.940)
    # reference spur: 40 MHz is one multiple of the PFD at 40 MHz and two of 20 MHz (R = 2)
    assert 40 / 40 == 1 and 40 / 20 == 2
    # dwell at a crossing, 2 fc / slope: planning 3e11 Hz/s with fc = 0.83 MHz at 40 MHz, 0.51 MHz at 20 MHz (CLK-01 hand check)
    slope = 300e6 / 1e-3
    assert math.isclose(2 * 0.83e6 / slope * 1e6, 5.53, abs_tol=0.05)
    assert math.isclose(2 * 0.51e6 / slope * 1e6, 3.40, abs_tol=0.05)


def test_hand_spur_values_agree_with_the_model():
    res = SP.analyse()
    for chirp, (lo, hi) in (("planning", (5.60e9, 5.90e9)), ("asbuilt", (5.20e9, 6.00e9))):
        for case, pfd in (("main", 40e6), ("special", 20e6)):
            c = res["cases"][f"{chirp}@{case}"]
            assert c["boundary"]["n_cross"] == _crossings(lo, hi, pfd)
            assert math.isclose(c["positions"]["sidebands_ghz"]["+-1fPFD"][0], (lo - pfd) / 1e9, abs_tol=1e-3)
    c = res["cases"]["planning@main"]
    assert abs(c["boundary"]["dwell_us"] / 5.53 - 1) < 0.05
    assert abs(res["cases"]["planning@special"]["boundary"]["dwell_us"] / 3.40 - 1) < 0.12
