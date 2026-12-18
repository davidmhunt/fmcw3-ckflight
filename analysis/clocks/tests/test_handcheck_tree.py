"""brd-08 step 6, hand checks of CLK-05 (clock tree levels and edges) and CLK-06 (clock jitter against the ADC SNR), no model calls.

CLK-05: each clock output is U6 (PL133-37) at its own 3V3D rail, 3.3 V +-2 % (3.29964 V typ read from power.yaml, 3.366 V maximum); the limit
at each load is its rail + a sheet allowance: ADC LTC2292 VDD + 0.3 V (p4) on ADC_3V0 (3.0 V, 2.94 V minimum), FPGA VCCO + 0.55 V (DS181 p9) on 3V3D
(3.234 V minimum), ADF4158 AVDD + 0.3 V (p4) on 3V3A (3.14 V minimum). Edges: 2.2 R C, R = the PL133-37 output impedance (61 ohm typ, 91 ohm max,
back-derived from the 2 / 3 ns edge at 15 pF in the sheet p3) + the series resistor (33 ohm), C = the input pin load.
CLK-06: SNR_jitter = -20 log10 (2 pi f t_j) (LTC2292 p15) with t_j the root sum of Y2's integrated jitter (its 40 MHz chart, TG2520SMN p11, by
log-log trapezoids from 1 kHz to 20 MHz, held flat above the chart's 5 MHz end) and U6's 80 fs.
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

from analysis.clocks.models import tree as T  # noqa: E402

U6_HIGH_TYP, U6_HIGH_MAX, U6_HIGH_MIN = 3.29964, 3.366, 3.232
CHART = ((1.0, -63.0), (10.0, -92.0), (100.0, -117.0), (1e3, -137.0), (1e4, -154.0), (1e5, -160.0), (1e6, -162.0))
LOADS = {"fpga": (8e-12, 2.18, 3.234 + 0.55), "adc": (9e-12, 2.45, 2.94 + 0.3), "refin": (10e-12, 2.73, 3.14 + 0.3)}


def _l_dbc(f: float) -> float:
    pts = CHART
    if f >= pts[-1][0]:
        return pts[-1][1]                    # held flat above the chart's end (assumption A-JBAND)
    for (f0, l0), (f1, l1) in zip(pts, pts[1:]):
        if f0 <= f <= f1:
            return l0 + (l1 - l0) * math.log10(f / f0) / math.log10(f1 / f0)
    raise ValueError(f)


def _hand_jitter_s(f_lo: float, f_hi: float, f0: float = 40e6) -> float:
    n = 20000
    s2, prev = 0.0, None
    for i in range(n + 1):
        f = f_lo * (f_hi / f_lo) ** (i / n)
        v = 10 ** (_l_dbc(f) / 10) * f          # integrate in ln f
        if prev is not None:
            s2 += 0.5 * (v + prev) * math.log(f_hi / f_lo) / n
        prev = v
    return math.sqrt(2 * s2) / (2 * math.pi * f0)


@pytest.mark.handcheck("CLK-05")
def test_hand_clock_tree_levels_and_edges():
    # absolute maximum: U6's high level against each load's rail + allowance, at the worst corner and typical
    adc_typ = (3.0 + 0.3) - U6_HIGH_TYP
    adc_worst = LOADS["adc"][2] - U6_HIGH_MAX
    assert math.isclose(adc_typ, 0.0004, abs_tol=1e-4) and math.isclose(adc_worst, -0.126, abs_tol=1e-3)      # N4: no margin typ, over by 126 mV
    assert LOADS["fpga"][2] - U6_HIGH_MAX > 0.4
    assert 0.05 < LOADS["refin"][2] - U6_HIGH_MAX < 0.1
    # logic levels: U6 high at its minimum rail against VIH 2 V (FPGA LVCMOS33, ADC at VDD 3 V), swing against ADF4158 REFIN 0.4 Vpp
    assert U6_HIGH_MIN - 2.0 > 1.2 and U6_HIGH_MIN / 0.4 > 8
    # edges: 2.2 R C, to 90 % in well under the 12.5 ns half period
    for name, (c, want_ns, _) in LOADS.items():
        tr_ns = 2.2 * (91 + 33) * c * 1e9
        assert math.isclose(tr_ns, want_ns, abs_tol=0.01), name
        assert tr_ns < 0.3 * 12.5
    assert math.isclose(2.2 * (61 + 33) * 9e-12 * 1e9, 1.86, abs_tol=0.01)
    # ADC clock mode pin: 4.7 k and 10 k divide 3.0 V to 0.680 VDD, nearest 2/3 (DCS on); pulse width 45 % of 25 ns against 5 ns min
    assert math.isclose(10.0 / (4.7 + 10.0), 0.6803, abs_tol=1e-4)
    assert math.isclose(0.45 * 25.0, 11.25) and 0.45 * 25.0 - 5.0 == 6.25


@pytest.mark.handcheck("CLK-06")
def test_hand_clock_jitter_against_adc_snr():
    y2 = _hand_jitter_s(1e3, 20e6)
    u6 = 80e-15
    clk = math.hypot(y2, u6)
    assert 150e-15 < y2 < 260e-15
    adc_ap = 0.2e-12
    for f_in, want_clock_only in ((2e6, 111.2), (3e6, 107.7)):
        s_clk = -20 * math.log10(2 * math.pi * f_in * clk)
        assert abs(s_clk - want_clock_only) < 1.0, (f_in, s_clk)
        # all three jitter terms (clock plus the converter's aperture) sit far above the converter's own 71.4 dB, so the clock costs nothing
        s_all = -20 * math.log10(2 * math.pi * f_in * math.hypot(clk, adc_ap))
        assert s_all > 71.4 + 30
        s_tot = -10 * math.log10(10 ** (-71.4 / 10) + 10 ** (-s_clk / 10))
        assert 71.4 - s_tot < 0.01
    assert math.isclose(-20 * math.log10(2 * math.pi * 10e6 * 1e-12), 84.0, abs_tol=0.1)       # 1 ps at 10 MHz


def test_hand_values_agree_with_the_model():
    res = T.analyse()
    rows = {(r["case"], r["id"]): r for r in res["rows"]}
    assert abs(rows[("tree@adc", "level_abs")]["margin_typ"] - 0.0004) < 1e-4 and abs(rows[("tree@adc", "level_abs")]["margin"] + 0.126) < 1e-3
    for k, (_, want_ns, _) in LOADS.items():
        assert abs(res["edges"][k]["tr_max_ns"] - want_ns) < 0.01
    j = res["jitter"]
    assert abs(_hand_jitter_s(1e3, 20e6) / j["y2_s"] - 1) < 0.05, (_hand_jitter_s(1e3, 20e6), j["y2_s"])
    for f_in in (2e6, 3e6):
        s = -20 * math.log10(2 * math.pi * f_in * math.hypot(_hand_jitter_s(1e3, 20e6), 80e-15))
        assert abs(s - j["snr"][f_in]["clock_only"]) < 0.5
